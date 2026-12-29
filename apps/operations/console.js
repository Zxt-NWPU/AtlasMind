const $ = s=>document.querySelector(s);
const esc = s=>String(s).replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;").replaceAll('"',"&quot;");
const when = t=>new Date(t*1000).toLocaleString("zh-CN",{timeZone:"Asia/Shanghai",hour12:false});
if(location.hash) {
  sessionStorage.setItem("console",location.hash.slice(1));
  history.replaceState(null,"","/");
}
const labels={all:"所有学员",plus:"Plus 会员",basic:"普通学员",waiting:"待回复",answered:"已回复",closed:"已解决"};
let state, selected, noticeTimer, generation=0, opening=0;
function notify(text) {
  $("output").textContent=text;
  clearTimeout(noticeTimer);
  noticeTimer=setTimeout(()=>$("output").textContent="",4000);
}
async function api(path, data) {
  const r=await fetch("/api/"+path,{method:data?"POST":"GET",headers:{
    Authorization:"Bearer "+sessionStorage.getItem("console"),"Content-Type":"application/json"
  },body:data?JSON.stringify(data):undefined});
  const result=await r.json();
  if(!r.ok) throw Error(typeof result.detail==="string"?result.detail:"请检查输入内容");
  return result;
}
function confirmChange(html,action) {
  const dialog=$("dialog");
  $("#preview").innerHTML=html;
  dialog.returnValue="";
  dialog.onclose=()=>{if(dialog.returnValue==="ok") action()};
  dialog.showModal();
}
async function save(button,path,data,confirmation,after) {
  if(button.disabled)return;
  button.disabled=true;
  try {
    const result=await api(path,data);
    after?.(result);
    notify(confirmation);
    await refresh();
  }catch(err){notify(err.message)}
  finally{button.disabled=false}
}
function tab(id){
  document.querySelectorAll("article").forEach(a=>a.hidden=a.id!==id);
  document.querySelectorAll("nav button").forEach(b=>b.setAttribute("aria-pressed",b.dataset.tab===id));
}
document.querySelectorAll("nav button").forEach(b=>b.onclick=()=>tab(b.dataset.tab));
function threads(){
  if(!state)return;
  const filter=$("#filter").value;
  $("#threads").innerHTML=state.tickets.filter(t=>filter==="all"||filter===t.status).map(t=>
    `<button class="row" data-thread="${t.id}" aria-pressed="${t.id===selected}">${esc(t.topic)} · ${labels[t.status]}<span>${when(t.updated)}</span></button>`).join("")||"暂无反馈";
  document.querySelectorAll("[data-thread]").forEach(b=>b.onclick=async()=>{
    const seq=++opening;
    try {
      const t=await api("tickets/"+b.dataset.thread);
      if(seq!==opening)return;
      selected=t.id;
      thread(t);
      threads();
    }catch(err){notify(err.message)}
  });
}
function thread(t){
  $("#reply").dataset.revision=t.revision;
  $("#reply").innerHTML=`<h2>${esc(t.topic)} · ${labels[t.status]}</h2>`+
    t.posts.map(p=>`<div class="row"><b>${p.staff?"运营回复":"学员"}</b><span>${when(p.at)}</span><p class="post">${esc(p.body)}</p></div>`).join("")+
    (t.status==="closed"?"":`<form><textarea name="note" placeholder="回复学员" required maxlength="500"></textarea><button class="main">发送回复</button></form>`);
  const form=$("#reply form");
  if(form)form.onsubmit=e=>{
    e.preventDefault();
    const data={note:form.elements.note.value,revision:t.revision};
    save(form.querySelector("button"),"tickets/"+t.id,data,"回复已发送",next=>{
      if(form.isConnected)thread(next);
    });
  };
}
async function refresh(){
  const seq=++generation;
  try {
    const d=await api("summary");
    if(seq!==generation)return;
    state=d;
    const k=d.totals;
    $("#stats").innerHTML=[["学员",k.accounts],["活动参与中",k.joined],["累计勋章",k.badges],["当前会员",k.active],["用券 / 发券",k.redeemed+" / "+k.issued],["待回复",k.waiting]]
      .map(([name,n])=>`<div><strong>${n}</strong>${name}</div>`).join("");
    $("#newsList").innerHTML=d.news.map(n=>{
      const status=n.withdrawn?"已撤回":n.starts>d.now?"待发布":n.ends<=d.now?"已结束":"展示中";
      return `<div class="row"><b>${esc(n.title)}</b><span>${status}</span>
        <details><summary>${labels[n.audience]} · ${n.reads} 人已读</summary>
        <p>${esc(n.body)}</p>${when(n.starts)} — ${when(n.ends)}</details>
        ${!n.withdrawn&&n.ends>d.now?`<button data-withdraw="${n.id}">撤回</button>`:""}</div>`;
    }).join("")||"暂无公告";
    document.querySelectorAll("[data-withdraw]").forEach(b=>b.onclick=()=>
      confirmChange("<h2>撤回这条公告？</h2><p>"+esc(b.closest(".row").querySelector("b").textContent)+"</p>",
        ()=>save(b,"news/"+b.dataset.withdraw+"/withdraw",{},"已撤回")));
    threads();
    const live=d.tickets.find(t=>t.id===selected);
    if(live && Number($("#reply").dataset.revision)!==live.revision && !$("#reply textarea")?.value){
      const next=await api("tickets/"+live.id);
      if(seq===generation && selected===live.id && !$("#reply textarea")?.value)thread(next);
    }
    if(seq!==generation)return;
    $("#placement select").innerHTML='<option value="off">关闭投放</option>'+Object.entries(d.ads)
      .map(([k,a])=>`<option value="${k}">${esc(a.title)}</option>`).join("");
    $("#placement select").value=d.current;
    $("#adList").innerHTML=Object.values(d.ads).map(a=>`<div class="row"><b>${esc(a.title)}</b><span>曝光 ${a.impression}　打开 ${a.open}　隐藏 ${a.dismiss}</span></div>`).join("");
  }catch(err){notify(err.message)}
}
$("#publish").onsubmit=e=>{
  e.preventDefault();
  const form=e.currentTarget;
  const data=Object.fromEntries(new FormData(form));
  data.delay=Number(data.delay);data.days=Number(data.days);
  confirmChange(`<h2>${esc(data.title)}</h2><p>${esc(data.body)}</p><p>${labels[data.audience]} · ${data.delay?data.delay+" 小时后":"立即发布"} · ${data.days} 天</p>`,
    ()=>save(form.querySelector("button"),"news",data,"已保存公告",()=>form.reset()));
};
$("#placement").onsubmit=e=>{
  e.preventDefault();
  save($("#placement button"),"placement",{key:$("#placement select").value},"投放已更新");
};
$("#filter").onchange=threads;
$("#reload").onclick=refresh;
tab("news");
refresh();
