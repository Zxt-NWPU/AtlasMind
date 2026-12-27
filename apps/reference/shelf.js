// One overview per actual coach, in inbox order. Fetch a full plan only on demand.
async function mapLibrary() {
  if (busy) return;
  const ticket=++view, owner=token;
  $("#notice").hidden=true;
  stopAudio();
  const data=await api("coaches");
  if(view!==ticket || token!==owner)return;
  account=data;
  s=cid=quoteId=null;
  attachment=[];
  attempt={};
  const maps=data.coaches.filter(c=>c.goal && c.total);
  const empty=`<section class="emptyShelf">${sky()}<h2>创建第一张地图</h2>
    <button class="primary" onclick="newCoach()">${icon("add",20)}创建私教</button>
    <button class="lite" onclick="discover()">${icon("compass",20)}教练广场</button></section>`;
  page(`<header class="main"><h1>我的地图</h1>${ic("add","创建私教","newCoach()")}</header>
    <main class="mapShelf">${maps.length?`<label class="mapFind rubber">${icon("search",20)}<input type="search" placeholder="搜索目标、私教或节点" aria-label="查找地图"></label>
    <div class="shelfTabs ribbon">${["全部","在学","已完成"].map((t,i)=>`<button aria-pressed="${!i}">${t}</button>`).join("")}</div>
    <div class="shelfRows"></div>`:empty}</main>`,nav(4));
  if(!maps.length)return;
  const rows=$(".shelfRows"),input=$(".mapFind input"),tabs=$(".shelfTabs");
  let filter=0;
  function render() {
    const q=input.value.trim().toLowerCase();
    rows.innerHTML=maps.map((c,i)=>{
      const finished=c.total===c.done;
      if(filter && (filter===2)!==finished)return "";
      if(![c.goal,c.stage,c.current,c.name].some(x=>x?.toLowerCase().includes(q)))return "";
      const title=c.stage || c.goal, next=c.current || (finished?"已完成":"查看路线");
      return `<button class="shelfCard tone${i%4}" data-index="${i}">
        <span class="shelfBy">${portraitOf(c,36)}${esc(c.name)}<b>${c.done} / ${c.total}</b></span>
        <strong>${esc(title)}</strong>${routeTrace(c.overview)}
        <span class="shelfTarget">${icon(finished?"ok":"target",19)}<span>${esc(next)}</span>${icon("next",18)}</span>
      </button>`;
    }).join("")||`<div class="noShelf">${sticker(6,76)}<h2>${q?"没找到地图":filter===2?"还没有完成的路线":"暂无在学路线"}</h2><button class="lite">查看全部</button></div>`;
    rows.querySelector(".noShelf button")?.addEventListener("click",()=>{
      input.value="";
      tabs.querySelector("button").click();
    });
    rows.querySelectorAll(".shelfCard").forEach(b=>b.onclick=async()=>{
      if(busy || b.disabled || !b.isConnected)return;
      b.disabled=true;
      const coach=maps[Number(b.dataset.index)];
      try {
        const plan=await api("coaches/"+coach.id);
        if(!b.isConnected || owner!==token || account!==data || mapOrigin)return;
        if(!plan.plan || !plan.route?.length)return toast("地图已更新，请刷新");
        mountMap(plan,coach.id,plan.current || plan.route.at(-1));
      }catch{
        if(b.isConnected)toast("暂时无法打开地图，请重试");
      }finally{ b.disabled=false; }
    });
    Island.underline(tabs);
  }
  const buttons=[...tabs.children];
  buttons.forEach((b,i)=>b.onclick=()=>{
    filter=i;
    buttons.forEach(t=>t.setAttribute("aria-pressed",String(t===b)));
    render();
  });
  input.oninput=render;
  render();
}

// ui-0428 step progress and ui-0513 pin. The ordered slice can include skips.
function routeTrace(statuses=[]) {
  if(!statuses.length)return "";
  const points=statuses.map((_,i)=>[statuses.length===1?145:16+258*i/(statuses.length-1),[46,32,48,35,45,30,43][i]]);
  const path=points.map(([x,y],i)=>i?`C${(x+points[i-1][0])/2} ${points[i-1][1]} ${(x+points[i-1][0])/2} ${y} ${x} ${y}`:`M${x} ${y}`).join("");
  return `<svg class="stepPath" viewBox="0 0 290 66" aria-hidden="true">
    <path d="${path}" fill="none" stroke="currentColor" stroke-dasharray="4 6" stroke-width="2.6" stroke-linecap="round"/>
    ${points.map(([x,y],i)=>{
      const code=statuses[i];
      return `<g transform="translate(${x} ${y})"><circle r="7" fill="${code==="done"?"currentColor":"white"}" stroke="currentColor" stroke-width="2"/>
      ${code==="current"?`<circle class="pinPulse" r="10" fill="none" stroke="currentColor"/><g class="dropPin"><path fill="currentColor" stroke="white" stroke-width="1.4" d="M12 31C12 31 2 19 2 11.5a10 10 0 0 1 20 0C22 19 12 31 12 31z"/><circle cx="12" cy="11" r="4" fill="white"/></g>`:code==="done"?'<path d="m-3 0 2 2 4-4" stroke="white" stroke-width="2" fill="none"/>':code==="skipped"?'<path d="M-4 0H4" stroke="currentColor" stroke-width="2"/>':""}</g>`;
    }).join("")}</svg>`;
}
async function componentLicenses() {
  const v=view;
  const sections=await Promise.all(["DawnUI-LICENSE.txt","island-MIT.txt"].map(async path=>{
    const res=await fetch(path);
    if(!res.ok)throw new Error("无法读取许可");
    return esc(await res.text());
  }));
  if(view===v)sheet("开源许可",`<section class="notices"><details open><summary>DawnUI</summary><pre>${sections[0]}</pre></details><details><summary>夏夏的AI灵感</summary><pre>${sections[1]}</pre></details></section>`);
}
