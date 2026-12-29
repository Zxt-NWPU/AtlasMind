// The same illustrated horizon is used in the app and in local PNG exports.
const Yearbook=(()=>{
  const themes={
    dawn:["晴川","#bbdcff","#fff3df","#ffbb57","#a3c5ee","#6a9add","#385ca4","#193465"],
    sunset:["暮光","#f8cebb","#fff0c6","#fff8d0","#f5b596","#ce7f79","#865775","#422f55"],
    night:["星夜","#131e50","#6478c6","#ffe6b1","#6576b0","#425786","#283a6a","#101f46"]
  };
  const symbols={
    letter:["首字",""],
    peak:["雪峰","M4 30 15 11l6 11 4-7 11 15Z M11 18l4 2 3-3"],
    planet:["星球","M28 20a8 8 0 1 1-16 0 8 8 0 1 1 16 0M10 20C-6 35 38 20 34 14q-1-2-5-1"],
    plane:["纸飞机","M4 17 35 6l-9 28-8-11zM18 23 35 6M18 23v9l4-4"],
    beacon:["灯塔","M12 32h16M15 32l2-14h6l2 14M15 18h10v-7H15zM13 11l7-5 7 5M8 14H4m28 0h4"]
  };
  const card=()=>account.learner_card||{display:"",motto:"",theme:"dawn",emblem:"letter",revision:0};
  function scenery(theme){
    const [,sky,haze,sun,distant,range,near,ink]=themes[theme];
    const stars=theme==="night"?Array.from({length:39},(_,i)=>
      `<circle cx="${(87*i+26)%720}" cy="${(47*i+26)%165}" r="${i%3+0.5}" fill="#fff" opacity=".65"/>`).join(""):"";
    const trees=Array.from({length:38},(_,i)=>{
      const x=i*21-8, y=310-80*Math.cos(x/135);
      if(x>150 && x<605)return "";
      return `<path transform="translate(${x} ${y}) scale(${.3+(i*7%11)/16})" d="M0-52 -14-17 -7-21 -19 4 -8 2 -23 25H23L8 2l11 2L7-21l7 4Z" fill="${ink}"/>`;
    }).join("");
    return `<svg xmlns="http://www.w3.org/2000/svg" width="1440" height="680" viewBox="0 0 720 340">
      <defs><linearGradient id="sky" x2="0" y2="1"><stop stop-color="${sky}"/><stop offset=".72" stop-color="${haze}"/></linearGradient></defs>
      <path fill="url(#sky)" d="M0 0h720v340H0z"/>${stars}
      <circle cx="542" cy="117" r="75" fill="${sun}" opacity=".25"/>
      <circle cx="542" cy="117" r="56" fill="${sun}"/>
      <g fill="#fff" opacity=".56"><path d="M340 95q15-9 51-6 15-28 53-4 33 1 40 10Z M557 121q18-7 39-8 28-24 57 0l56 8Z"/></g>
      <path fill="${distant}" d="M0 171 77 134l38 17 61-11 78 42 65-30 60 4 93-46 56 36 38-15 105 45 49-20v184H0Z"/>
      <path fill="${range}" d="M0 156 53 167 122 149 204 191 267 185 309 167 342 172 428 96 479 154 502 149 546 184 608 142 624 145 664 110 720 133v207H0Z"/>
      <path fill="white" opacity=".84" d="M342 172 428 96 479 154 441 133 449 151 422 123 393 145 400 133ZM624 145 664 110 720 133 671 123 680 133 658 123Z"/>
      <path fill="${near}" d="M0 201Q98 159 240 233Q320 247 402 213T533 189T720 154V340H0Z"/>
      <path fill="${ink}" opacity=".55" d="M0 197Q120 179 274 255Q391 296 540 225T720 201V340H0Z"/>
      <path fill="${haze}" d="M437 225Q218 247 399 270T368 340H213Q550 306 367 279T437 225Z"/>
      ${trees}<path fill="${ink}" d="M0 226Q137 238 246 317L268 340H0ZM720 253Q660 293 488 318L452 340H720Z"/>
      <path transform="translate(60 -29)" d="M342 60q9-5 16 4 6-9 15-8M306 77q6-3 11 2 5-6 11-6" fill="none" stroke="${near}" stroke-width="3" stroke-linecap="round"/>
    </svg>`;
  }
  const scene=theme=>`<img alt="" class="horizon" src="data:image/svg+xml;charset=utf-8,${encodeURIComponent(scenery(theme))}">`;
  function mark(d){
    const path=symbols[d.emblem][1];
    const initial=Array.from(d.display||account.name)[0]||"A";
    return `<span class="yMark" style="--emblem:${themes[d.theme][6]}">${path?
      `<svg viewBox="0 0 40 40" fill="none" stroke="white" stroke-width="2.3" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true"><path d="${path}"/></svg>`:esc(initial.toUpperCase())}</span>`;
  }

  function identity(){
    const d=card();
    return `<div class="identity yIdentity">${scene(d.theme)}
      <button aria-label="编辑个人资料" class="yWho" onclick="Yearbook.edit()">
        ${mark(d)}<span class="yCopy"><strong>${esc(d.display||account.name)}</strong>${d.motto?`<span>${esc(d.motto)}</span>`:""}</span>${icon("pen",20)}
      </button></div>`;
  }
  function edit(){
    const owner=token, draft={...card()};
    const options=(key,items)=>Object.entries(items).map(([id,v])=>
      `<button type="button" data-field="${key}" data-value="${id}" aria-label="${v[0]}" aria-pressed="${draft[key]===id}">
       ${key==="theme"?scene(id):mark({...draft,emblem:id})}</button>`).join("");
    sheet("个人资料",`<form class="accessForm yEdit">
      <div class="yOptions">${options("emblem",symbols)}</div>
      <div class="yOptions themes">${options("theme",themes)}</div>
      <label>展示名<input name="display" maxlength="20" placeholder="${esc(account.name)}" value="${esc(draft.display)}"></label>
      <label>个性签名<input name="motto" maxlength="36" placeholder="写一句给自己的话" value="${esc(draft.motto)}"></label>
      <output role="status"></output><button class="primary">保存资料</button>
    </form>`);
    const f=$(".yEdit");
    function paint(){
      draft.display=f.elements.display.value.trim();
      f.querySelectorAll("[data-field]").forEach(b=>{
        const {field,value}=b.dataset;
        b.setAttribute("aria-pressed",draft[field]===value);
        if(field==="emblem")b.innerHTML=mark({...draft,emblem:value});
      });
    }
    f.oninput=paint;
    f.querySelectorAll("[data-field]").forEach(b=>b.onclick=()=>{
      draft[b.dataset.field]=b.dataset.value;paint();
    });
    f.onsubmit=async e=>{
      e.preventDefault();
      const save=f.querySelector(".primary");
      if(save.disabled)return;
      const body={...draft,display:f.elements.display.value.trim(),motto:f.elements.motto.value.trim()};
      f.querySelectorAll("button,input").forEach(el=>el.disabled=true);
      try{
        const result=await api("learner-card",body);
        if(owner!==token||!f.isConnected)return;
        account.learner_card=result;
        closeSheet();
        $(".yIdentity").outerHTML=identity();
        toast("资料已保存");
      }catch(err){f.querySelector("output").textContent=err.message}
      finally{f.querySelectorAll("button,input").forEach(el=>el.disabled=false)}
    };
  }
  function welcome(){
    return `<section class="emptyInbox firstLearn">
      <div class="firstScene">${scene("dawn")}<h2>想学点什么？</h2></div>
      <form class="firstGoal" onsubmit="Yearbook.begin(event)">
        <textarea aria-label="我的学习目标" rows="2" maxlength="400" placeholder="我想学会……"></textarea>
        <button class="primary" aria-label="创建我的第一位私教">${icon("add",20)}自建私教</button>
        <button class="lite" type="button" aria-label="选择已有场景" onclick="discover()">${icon("compass",20)}教练广场</button>
      </form></section>
      <section class="firstTrial">${samples()}</section>`;
  }
  function samples(){
    return guides.length ? `<h2>试练一道</h2><div>${["paper","pitch","uke"].map(guideBy).filter(g=>g?.quiz).map(g=>
      `<button onclick="trialGuide('${g.id}')">${av(g.avatar,58)}<span>${esc(g.topic)}</span></button>`).join("")}</div>` : "";
  }
  async function begin(event){
    event.preventDefault();
    const f=event.currentTarget;
    if(busy)return;
    const goal=f.querySelector("textarea").value.trim(), owner=token;
    const id=await newCoach();
    if(id && id===cid && goal && token===owner && !s?.history.length && $("#text") && !$("#text").value)seedDraft(goal);
  }
  function shortcut(from){
    return `<button class="yShortcut" onclick="Yearbook.open('${from}')">
      <span>${icon("bars",20)}年度报告</span>${scene(card().theme)}${icon("next",18)}</button>`;
  }

  function timeline(report,month) {
    const max=Math.max(...report.months.map(m=>m.days),1);
    return `<section class="yCalendar"><h2>每月学习天数</h2>
      <div class="yMonths">${report.months.map((m,i)=>`<button data-month="${i}" aria-label="${i+1} 月，${m.days} 天" aria-pressed="${month===i}">
        <i><b style="height:${m.days/max*100}%"></b></i><span>${i+1}</span></button>`).join("")}</div>
      <button class="yMonth" aria-live="polite"></button></section>`;
  }
  function renderReport(report,from,initialMonth){
    const d=card(),go=from==="me"?"me()":"growth()";
    const peak=report.months.reduce((best,m,i,all)=>m.days>all[best].days?i:best,0);
    const picker=`<select aria-label="选择年份" class="yYear">${report.years.map(y=>
      `<option value="${y}" ${y===report.year?"selected":""}>${y} 年</option>`).join("")}</select>`;
    page(head("年度报告",go,picker)+`<main class="yReport">
      <div class="yArt ${d.theme}">
        ${scene(d.theme)}
        <div>
          ${report.days?`<p>学习了 <strong>${report.days}</strong> 天</p>`:"<p>这一年还没有足迹</p>"}
        </div>
      </div>
      ${report.days?`
        <section class="yTotals">
         <span><strong>${report.practice}</strong>练习次数</span>
         <span><strong>${report.works}</strong>生成作品</span>
         <span><strong>${report.longest} 天</strong>最长连续</span>
        </section>
        ${timeline(report,peak)}
        <div class="yFacts"><span>${icon("calendar",21)}首次学习</span><b>${report.first.slice(5).replace("-"," 月 ")} 日</b></div>
        <div class="yFacts"><span>${icon("user",21)}一起学习的私教</span><b>${report.coaches} 位</b></div>
        <details class="yMethod"><summary>统计方式</summary>
          <p>按北京时间统计保留的对话、练习和生成作品，每天只计一次学习。练习统计作答次数，含受助练习，不含固定演练、失效或已撤回的作答。作品只计生成的文件。</p>
        </details>`:""}
      <button class="primary yCreate">${report.days?icon("photo",20)+"制作分享卡":"去选一位私教"}</button>
    </main>`);
    const root=$(".yReport");
    $(".yYear").onchange=e=>open(from,Number(e.target.value));
    root.querySelector(".yCreate").onclick=()=>report.days?poster(report):discover();
    if(!report.days)return;
    function select(i){
      const m=report.months[i];
      root.querySelectorAll("[data-month]").forEach(b=>b.setAttribute("aria-pressed",Number(b.dataset.month)===i));
      const link=root.querySelector(".yMonth");
      link.disabled=!m.days;
      link.setAttribute("aria-label",m.days?`查看 ${i+1} 月足迹，学习 ${m.days} 天，练习 ${m.practice} 次，作品 ${m.works} 份`:`${i+1} 月没有足迹`);
      link.onclick=()=>archive("month",from,false,{year:report.year,index:i});
      link.innerHTML=`<b>${i+1} 月</b><span>${m.days} 天</span><span>练习 ${m.practice} 次</span><span>作品 ${m.works} 份</span>${m.days?icon("next",18):""}`;
    }
    root.querySelectorAll("[data-month]").forEach(b=>b.onclick=()=>select(Number(b.dataset.month)));
    select(initialMonth??peak);
  }
  async function open(from,year,initialMonth){
    const owner=token, at=++view;
    const selector=$(".yYear"),original=selector?.querySelector("[selected]")?.value;
    try{
      const report=await api("yearbook"+(year?"?year="+year:""));
      if(owner===token&&at===view)renderReport(report,from,initialMonth);
    }catch(err){
      if(owner===token&&at===view){
        if(selector)selector.value=original;
        toast(err.message);
      }
    }
  }
  function entryButton(row,i){
    if(!row.at || row.share_blocked || row.exercise?.rehearsal || (!row.artifact && !row.outcome) ||
        (row.outcome && row.reference?.status!=="active"))return "";
    return `<button class="yEntry" onclick="Yearbook.entry(${i})">${icon("photo",20)}制作分享卡</button>`;
  }
  function entry(i){
    const item=events[i],row=s?.history.find(r=>r.id===item?.turn);
    if(!row || !entryButton(row,i))return;
    poster(null,row);
  }
  function poster(report,row){
    const d=card(), owner=token;
    const title=row?.artifact?.title||row?.exercise?.title||"";
    const stats=report?`<label><input type="checkbox" name="stats" checked>练习与作品</label>`:"";
    const titleChoice=title?`<label><input type="checkbox" name="title">${row.artifact?"作品名称":"练习题目"}</label>`:"";
    const hasShare=!!(navigator.share && navigator.canShare && window.File);
    sheet("学习分享卡",`<section class="yPoster">
      <img class="yPNG" alt="分享卡预览">
      <div class="yThemes">${Object.entries(themes).map(([key,theme])=>
        `<button data-theme="${key}" aria-pressed="${key===d.theme}">${theme[0]}</button>`).join("")}</div>
      <div class="yToggles">${stats}${titleChoice}${d.display?'<label><input type="checkbox" name="alias">展示名</label>':""}
        ${!report?'<label><input type="checkbox" name="date">日期</label>':""}
      </div>
      <input aria-label="卡片寄语" class="yNote" maxlength="28" placeholder="写一句感想（选填）">
      <div class="yTools"><button class="primary" data-save disabled>${icon("save",20)}保存图片</button>
      ${hasShare?`<button class="primary" data-share disabled>${icon("plane",20)}分享</button>`:""}</div>
      <output role="status"></output></section>`);
    const root=$(".yPoster"),preview=root.querySelector(".yPNG"),save=root.querySelector("[data-save]"),
      share=root.querySelector("[data-share]"), output=root.querySelector("output");
    const field=name=>root.querySelector('[name="'+name+'"]')?.checked;
    const name="AtlasMind-"+(report?report.year:"card")+".png";
    let theme=d.theme,serial=0, file=null;
    async function paint(){
      const id=++serial;
      save.disabled=true;
      if(share)share.disabled=true;
      file=null;
      output.textContent="";
      const live=()=>root.isConnected && owner===token && serial===id;
      try{
        const picture=new Image();
        picture.src="data:image/svg+xml;charset=utf-8,"+encodeURIComponent(scenery(theme));
        await picture.decode();
        if(!live())return;
        const canvas=document.createElement("canvas");
        canvas.width=1080;canvas.height=1440;
        const ctx=canvas.getContext("2d"),ink=themes[theme][7],accent=themes[theme][6];
        ctx.fillStyle=theme==="sunset"?"#fff9f2":"#f8faff";ctx.fillRect(0,0,1080,1440);
        ctx.drawImage(picture,0,report?0:730,1080,510);
        const text=(str,x,y,size,weight=500,color=ink,limit=912)=>{
          ctx.font=weight+" "+size+'px "Segoe UI","Microsoft YaHei",sans-serif';
          ctx.fillStyle=color;
          const chars=Array.from(str);
          if(ctx.measureText(str).width>limit){
            while(chars.length&&ctx.measureText(chars.join("")+"…").width>limit)chars.pop();
            str=chars.join("")+"…";
          }
          ctx.fillText(str,x,y);
        };
        const line=y=>{ctx.fillStyle="#d9deea";ctx.fillRect(84,y,912,2)};
        text(report?report.year+"   /   年度学习报告":row.artifact?"学习作品":"练习足迹",84,report?620:148,44,600,accent);
        if(report){
          text("学习了 "+report.days+" 天",84,774,108,700);
          if(field("stats")){
            [report.practice+" 次",report.works+" 份",report.longest+" 天"].forEach((num,i)=>{
              text(num,84+i*310,945,61,650,ink,290);
              text(["练习","生成作品","最长连续"][i],84+i*310,1012,38,500,accent);
            });
          }else text("最长连续学习 "+report.longest+" 天",84,935,57,500);
        }else{
          const verdict=row.artifact?"生成了一份作品":row.skill_result?.case==="rhythm"?"记录了一次节拍练习":
            row.outcome==="assisted"||(row.outcome==="pass"&&(row.helped||row.skill_result?.helped))?"借助提示完成练习":
            row.outcome==="pass"?"通过了一次练习":"进行了一次练习";
          text(verdict,84,316,81,700);
          if(field("title"))text(title,84,454,55,600,accent);
          if(field("date"))text(new Date(row.at*1000).toLocaleDateString("zh-CN",{timeZone:"Asia/Shanghai"}),84,field("title")?546:454,42);
        }
        const message=root.querySelector(".yNote").value.trim();
        if(message){
          text(message,84,report?1150:659,Math.min(48,Math.floor(900/Array.from(message).length)),500);
        }else if(report && field("stats")){
          const peak=Math.max(1,...report.months.map(m=>m.days));
          text("每月学习天数",84,1164,36,550,accent);
          report.months.forEach((m,i)=>{
            const h=Math.round(105*m.days/peak);
            ctx.fillStyle=h===105?accent:themes[theme][4];
            ctx.fillRect(362+54*i,1190-h,36,Math.max(h,3));
          });
        }
        line(1240);
        text("AtlasMind",84,1358,54,750);
        if(field("alias")){ctx.textAlign="right";text(d.display,996,1358,43,600,accent,565)}
        const blob=await new Promise(resolve=>canvas.toBlob(resolve,"image/png"));
        if(!blob)throw Error();
        if(!live())return;
        const src=URL.createObjectURL(blob);
        preview.src=src;
        try{await preview.decode()}finally{URL.revokeObjectURL(src)}
        if(!live())return;
        file=blob;
        save.disabled=false;
        if(share){
          try{
            const possible=new File([blob],name,{type:blob.type});
            share.hidden=!navigator.canShare({files:[possible]});
            if(!share.hidden){file=possible;share.disabled=false}
          }catch{share.hidden=true}
        }
      }catch(err){if(live())output.textContent="生成失败，请切换样式重试"}
    }
    root.querySelectorAll("[data-theme]").forEach(b=>b.onclick=()=>{
      theme=b.dataset.theme;
      root.querySelectorAll("[data-theme]").forEach(n=>n.setAttribute("aria-pressed",n===b));
      paint();
    });
    root.oninput=paint;
    save.onclick=()=>{
      const current=file;
      if(!current || owner!==token || save.disabled)return;
      if(typeof window.AtlasDevice?.saveReviewNamed!=="function"){
        download(current,name);
        return;
      }
      const reader=new FileReader();
      const active=()=>owner===token && root.isConnected && file===current;
      save.disabled=true;
      reader.onload=()=>{
        if(!active())return;
        try{
          window.AtlasDevice.saveReviewNamed("png",reader.result.split(",")[1],name);
        }catch{output.textContent="无法打开保存窗口，请重试"}
      };
      reader.onerror=()=>{if(active())output.textContent="图片读取失败，请重试"};
      reader.onloadend=()=>{if(active())save.disabled=false};
      reader.readAsDataURL(current);
    };
    if(share)share.onclick=async()=>{
      if(!file||owner!==token)return;
      try{await navigator.share({files:[file]})}
      catch(err){if(err.name!=="AbortError")output.textContent="可先保存图片，再从相册分享"}
    };
    paint();
  }
  return {identity,edit,welcome,samples,begin,shortcut,open,entryButton,entry};
})();
