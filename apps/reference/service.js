// The service inbox stays separate from private coach letters and model context.
const Care = (()=>{
  const labels={waiting:"待回复",answered:"已回复",closed:"已解决"};
  const actions={membership:["会员中心",()=>Club.membership()],activity:["七日集章",()=>Club.activity()],
    feedback:["反馈问题",()=>pilotFeedback()]};
  const when=seconds=>new Date(seconds*1000).toLocaleString("zh-CN",{
    month:"numeric",day:"numeric",hour:"2-digit",minute:"2-digit",hour12:false,timeZone:"Asia/Shanghai"
  });
  let sequence=0;
  function badge(n){
    return `<span class="serviceBadge" ${n?"":"hidden"}>${n||""}</span>`;
  }
  function count(n){
    if(!account)return;
    account.service_unread=n;
    const el=$(".profile .serviceBadge");
    if(el) el.outerHTML=badge(n);
  }
  function modal(title,inner){
    closeSheet();
    sheet(title,'<div class="care">'+inner+'</div>');
    return $(".care");
  }
  const button=(name,k)=>`<button type="button" class="careBtn">${icon(k,19)}${name}</button>`;
  function back(root,type,index){
    root.querySelector(".careBtn").onclick=()=>inbox(type,index);
  }
  async function seen(payload,after){
    const owner=token, request=++sequence;
    try{
      const d=await api("service/seen",payload);
      if(token===owner){
        if(request===sequence)count(d.unread);
        after?.();
      }
    }catch(err){if(owner===token)toast(err.message)}
  }
  function news(item,index){
    const entry=actions[item.target];
    const root=modal("站内公告",`${button("返回消息","back")}
      <article><h3>${esc(item.title)}</h3><p>${esc(item.body)}</p><time>${when(item.starts)}</time></article>
      ${entry?`<button class="primary">${entry[0]}</button>`:""}`);
    back(root,"news",index);
    if(entry) root.querySelector(".primary").onclick=()=>{closeSheet();entry[1]()};
    if(item.unread)seen({bulletins:[item.id]});
  }
  function renderTicket(t,index=0){
    const root=modal("反馈详情",`<div class="careTools">${button("反馈记录","back")}<span>${labels[t.status]}</span></div>
      <h3>${esc(t.topic)}</h3>
      <div class="careThread">${t.posts.map(p=>`<article class="${p.staff?"staff":"learner"}">
        <div><b>${p.staff?"AtlasMind":"我"}</b><time>${when(p.at)}</time></div><p>${esc(p.body)}</p>
      </article>`).join("")}</div>
      ${t.status==="answered"?`<form class="accessForm">
        <textarea name="note" rows="2" placeholder="补充情况" aria-label="补充情况" maxlength="500" required></textarea>
        <div class="careTools"><button type="submit" class="careBtn">${icon("plane",18)}继续反馈</button>
        <button type="button" class="primary">${icon("ok",18)}已解决</button></div>
        <output role="alert"></output></form>`:""}`);
    back(root,"tickets",index);
    const history=root.querySelector(".careThread");
    history.scrollTop=history.scrollHeight;
    if(t.unread)seen({tickets:{[t.id]:t.revision}});
    const form=root.querySelector("form");
    if(form){
      form.onsubmit=e=>{
        e.preventDefault();
        submit(form,t,index,{note:form.elements.note.value.trim()});
      };
      const solved=form.querySelector(".primary");
      form.elements.note.oninput=()=>{solved.hidden=!!form.elements.note.value.trim()};
      solved.onclick=()=>submit(form,t,index,{solve:true});
    }
  }
  async function submit(form,t,index,body){
    if(form.dataset.busy)return;
    const owner=token;
    const output=form.querySelector("output");
    if(!body.solve&&!body.note){output.textContent="请输入问题描述";return}
    form.dataset.busy="true";
    const controls=form.querySelectorAll("button,textarea,select");
    controls.forEach(b=>b.disabled=true);
    try{
      const result=await api("service/tickets"+(t?"/"+t.id:""),t?{revision:t.revision,...body}:body);
      if(owner===token&&form.isConnected)renderTicket(result,index);
    }catch(err){output.textContent=err.message}
    finally{delete form.dataset.busy;controls.forEach(b=>b.disabled=false)}
  }
  function feedback(){
    closeSheet();
    sheet("反馈问题",`<form class="accessForm careFeedback">
      <select aria-label="问题类型" name="topic">
        ${["登录与账号","私教回复","学习资料","复验判分","知识地图","界面卡顿","会员与活动","其他"].map(x=>"<option>"+x+"</option>").join("")}
      </select>
      <textarea name="note" aria-label="问题描述" placeholder="哪里出了问题？" required maxlength="500"></textarea>
      <output role="status"></output>
      <div class="careTools">${button("反馈记录","history")}
        <button type="button" aria-label="复制反馈" class="careBtn copyFeedback">${icon("copy",21)}</button>
        <button class="primary">提交反馈</button></div>
    </form>`);
    const form=$(".careFeedback"),request=launchId();
    form.querySelector(".careBtn").onclick=()=>inbox("tickets");
    form.querySelector(".copyFeedback").onclick=async()=>{
      const text=form.elements.note.value.trim();
      if(!text){form.reportValidity();return}
      try {
        await navigator.clipboard.writeText("AtlasMind · "+form.elements.topic.value+"\n"+text);
        form.querySelector("output").textContent="已复制";
      }catch{form.querySelector("output").textContent="请手动复制问题描述"}
    };
    form.onsubmit=e=>{
      e.preventDefault();
      submit(form,null,0,{request,topic:form.elements.topic.value,note:form.elements.note.value.trim()});
    };
  }
  const help=`<div class="careFaq">
    <details><summary>集齐三次练习，去哪领奖？</summary><p>在「我的 → 活动与勋章」里领取。每期可领一枚勋章和一张三天 Plus 体验券。</p></details>
    <details><summary>体验券会覆盖已有会员吗？</summary><p>使用后从当前到期时间顺延三天，首次七天试用资格保留。到期后不会扣款。</p></details>
    <details><summary>怎么找回误删的私教？</summary><p>进入「我的 → 最近删除」，选择要恢复的私教。</p></details>
    <details><summary>忘记密码怎么办？</summary><p>在登录页点「找回账号」，输入昵称和一次性恢复码。恢复码需提前在「账号安全」生成，仅在同一服务上有效。</p></details>
    <details><summary>反馈会提交哪些内容？</summary><p>运营人员能看到问题类型、提交时间和你填写的文字。私教对话和附件不会自动附上。</p></details>
  </div>`;
  async function inbox(type="auto",index=0){
    const owner=token, request=++sequence;
    const root=modal("消息中心",`<div class="careTabs">
      ${[["news","公告"],["tickets","反馈"],["help","帮助"]].map(([id,label])=>
        `<button data-tab="${id}" aria-pressed="${type===id}">${label}</button>`).join("")}</div>
      <div class="careList" aria-live="polite">正在读取…</div>`);
    root.querySelectorAll("[data-tab]").forEach(b=>b.onclick=()=>inbox(b.dataset.tab));
    const list=root.querySelector(".careList");
    const valid=()=>root.isConnected&&token===owner;
    if(type==="help"){
      list.innerHTML=help+button("反馈问题","chat");
      list.querySelector("button").onclick=feedback;
      return;
    }
    try{
      const data=await api("service?page="+index);
      if(!valid())return;
      if(request===sequence)count(data.unread);
      if(type==="auto"){
        type=data.tickets.some(t=>t.unread) ? "tickets":"news";
        root.querySelector('[data-tab="'+type+'"]').setAttribute("aria-pressed","true");
      }
      const rows=data[type], isNews=type==="news";
      if(data.tickets.some(t=>t.unread))root.querySelector('[data-tab=tickets]').classList.add("hasUpdates");
      if(data.news.some(t=>t.unread))root.querySelector('[data-tab=news]').classList.add("hasUpdates");
      const unreads=rows.filter(r=>r.unread);
      const html=rows.map((r,i)=>`<button class="careRow" data-index="${i}">
        <i>${icon(isNews?"bell":"chat",21)}</i>
        <span class="${r.unread?"hasUpdates":""}">${esc(isNews?r.title:r.topic)}</span>
        <span>${isNews?when(r.starts):labels[r.status]}</span>${icon("next",16)}</button>`).join("");
      list.innerHTML=(html||`<div class="careEmpty">${icon(isNews?"bell":"chat",36)}${isNews?"暂无公告":"暂无反馈"}</div>`)+
        `<div class="careTools">${index?button("上一页","back"):""}${data["more_"+type]?button("下一页","next"):""}
        ${unreads.length?button(index||data["more_"+type]?"本页已读":"全部已读","ok"):""}${isNews?"":button("反馈问题","pen")}</div>`;
      list.querySelectorAll(".careRow").forEach(b=>b.onclick=async()=>{
        const item=rows[b.dataset.index];
        if(isNews)return news(item,index);
        try{
          const t=await api("service/tickets/"+item.id);
          if(valid())renderTicket(t,index);
        }catch(err){if(valid())toast(err.message)}
      });
      list.querySelectorAll(".careBtn").forEach(b=>b.onclick=()=>{
        const k=b.querySelector("svg").dataset.glyph;
        if(k==="pen")return feedback();
        if(k==="ok")return seen(isNews?{bulletins:unreads.map(r=>r.id)}:
          {tickets:Object.fromEntries(unreads.map(t=>[t.id,t.revision]))},()=>{if(valid())inbox(type,index)});
        inbox(type,index+(k==="next"?1:-1));
      });
    }catch(err){
      if(valid()){
        list.innerHTML='<p>'+esc(err.message)+'</p>'+button("重试","refresh");
        list.querySelector("button").onclick=()=>inbox(type,index);
      }
    }
  }
  // Switching back from the desk or another app must not replace an open form.
  let checking=false;
  async function checkBadge(){
    if(checking || document.hidden || !token || !$(".profile") || $(".sheet"))return;
    const owner=token, current=view, request=++sequence;
    checking=true;
    try{
      const data=await api("service");
      if(owner===token && view===current && request===sequence && $(".profile"))count(data.unread);
    }catch{/* Keep the last count offline. */}
    finally{checking=false}
  }
  document.addEventListener("visibilitychange",checkBadge);
  window.addEventListener("focus",checkBadge);
  return {inbox,feedback,badge};
})();
function pilotFeedback(){Care.feedback()}
