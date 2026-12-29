// No off-site navigation or identifiers. The square has a single first-party slot.
const Club = (() => {
  let submitting = false, detach;
  const read = () => account?.club;
  const plusMark = `<svg class="plusMark" viewBox="0 0 48 48" aria-hidden="true">
    <path fill="#98caff" d="M4 36 18 8Q20 4 23 8L39 38H29L20 20 12 37Z"/>
    <path fill="#3656ce" d="M4 36 18 8Q20 4 23 8L25 12 12 38H6Q3 38 4 36"/>
    <path fill="#557aec" d="M27 33 34 29 39 38H29Z"/>
    <path d="M4 40Q25 36 36 17" fill="none" stroke="white" stroke-width="7"/>
    <path d="M4 40Q25 36 36 17" fill="none" stroke="#6f94fa" stroke-width="3" stroke-linecap="round"/>
    <path fill="#ffb533" d="M37 1Q38 10 47 11Q38 12 37 21Q36 12 27 11Q36 10 37 1"/>
  </svg>`;
  const medal = () => '<img src="star-badge.svg" alt="" width="62" height="70">';
  const plus = () => !read() ? "" : `
    <button class="passport" onclick="Club.membership()">
      ${plusMark}<strong>AtlasMind <b>Plus</b></strong>
      <span>${read().gifts?.some(g=>!g.expired&&!g.redeemed) ? "体验券可用" : read().plus ? "练习周报" : "会员中心"} ${icon("next",18)}</span>
    </button>`;
  function blocks(count) {
    return '<span class="stampSlots" aria-hidden="true">' + [0,1,2].map(i=>
      `<i class="${i<count ? "filled" : ""}">${i<count ? icon("ok",19) : ""}</i>`).join("") + "</span>";
  }
  function event() {
    const c = read();
    if (!c) return "";
    return `<button class="quest" onclick="Club.activity()">
      ${icon("flag",22)}<strong>七日集章</strong>${c.joined ? blocks(c.count) : "<span>参加活动</span>"}${icon("next",17)}</button>`;
  }
  function ad() {
    const a = read()?.ad;
    if (!a) return "";
    return `<aside class="pilotAd" data-campaign="${esc(a.key)}">
      <button class="sponsor">${sticker(a.art,66)}<span><b>${esc(a.title)}</b><span>广告 · ${esc(a.action)}</span></span></button>
      <button class="ic dismissAd" aria-label="隐藏这条广告">${icon("close",20)}</button></aside>`;
  }
  function observe() {
    detach?.();
    const el = $(".pilotAd"), a = read()?.ad, owner = token;
    if (!el || !a) return;
    let pending, timer, visible = false, clicked = false;
    const send = action => api("club", {action, campaign:a.key});
    const seen = () => {
      if (token !== owner || !el.isConnected) return;
      return pending ||= send("impression").catch(()=>{ pending=null; });
    };
    function schedule() {
      clearTimeout(timer);
      if (visible && !document.hidden && !el.hidden && !$(".sheet")) timer=setTimeout(seen,1000);
    }
    const observer = new IntersectionObserver(entries=>{
      visible = entries.at(-1).intersectionRatio >= .5;
      schedule();
    }, {threshold:[.5]});
    observer.observe(el);
    document.addEventListener("visibilitychange",schedule);
    const cleanup = new MutationObserver(()=>{
      if (!el.isConnected) detach?.();
      else schedule();
    });
    cleanup.observe(app,{childList:true});
    detach = () => {
      clearTimeout(timer);
      observer.disconnect();
      cleanup.disconnect();
      document.removeEventListener("visibilitychange",schedule);
      detach=null;
    };
    el.querySelector(".dismissAd").onclick=async()=>{
      if (token !== owner) return;
      el.hidden=true;
      try { await send("dismiss"); if (el.isConnected) { el.remove(); detach?.(); } }
      catch { if(el.isConnected) { el.hidden=false; toast("稍后重试"); } }
    };
    el.querySelector(".sponsor").onclick=()=>{
      if (token !== owner) return;
      if (clicked) return openWorkshop(a.guide);
      clicked=true;
      const record=seen();
      Promise.resolve(record).then(()=>token === owner && send("open")).catch(()=>{});
      openWorkshop(a.guide);
    };
  }
  async function perform(action, gift) {
    if(submitting) return;
    const at=view, owner=token;
    submitting=true;
    try {
      const origin=$(".sheet");
      if(gift) await api("club/gift/"+encodeURIComponent(gift),{});
      else await api("club",{action});
      if(origin && !origin.isConnected) return;
      const refreshed=await api("coaches");
      if (at !== view || owner !== token || (origin && !origin.isConnected)) return;
      account=refreshed;
      closeSheet();
      if ($(".profile")) await me();
      else await discover(filterGuide,true);
      if(token !== owner || view !== at+1 || !($(".profile") || $(".discovery"))) return;
      if(action==="trial" || gift) {
        membership();
        if(gift)toast("已兑换三天 Plus");
      }
      else activity();
    } catch(err){ if(owner===token) toast(err.message); }
    finally {submitting=false;}
  }
  function weeklyReport({days,coaches,works}) {
    const peak=Math.max(1,...days);
    const total=days.reduce((sum,n)=>sum+n,0);
    // Match the UTC+8 day boundaries used by club.statistics.
    const today=new Date(Date.now()+8*3600000).getUTCDay();
    const columns=days.map((n,i)=>{
      const label=i===6 ? "今天" : "日一二三四五六"[(today+i+1)%7];
      return `<div><b>${n || ""}</b><i style="height:${n/peak*80}px"></i><span>${label}</span></div>`;
    }).join("");
    return `<div class="weekMetrics">
        <span><strong>${total}</strong>练习次数</span>
        <span><strong>${coaches}</strong>私教数</span>
        <span><strong>${works}</strong>作品数</span>
      </div>
      <div class="weekPlot" role="img" aria-label="近七天每日练习次数，${days.join("、")}">
        ${total ? "" : '<span class="weekEmpty">近七天暂无练习</span>'}
        ${columns}
      </div>`;
  }
  function gifts(c) {
    const available=c.gifts?.filter(g=>!g.redeemed && !g.expired) || [];
    const past=c.gifts?.filter(g=>g.redeemed || g.expired) || [];
    return available.map(g=>`<button class="giftRow" onclick="Club.activate('${g.id}')">
        ${icon("spark",22)}<span>三天 Plus 体验券</span><b>去使用</b>${icon("next",17)}</button>`).join("")+
      (past.length ? `<details class="giftHistory"><summary>用券记录</summary>${past.map(g=>
        `<p>三天体验券　${g.redeemed ? esc(g.redeemed)+" 已使用" : "已过期"}</p>`).join("")}</details>` : "");
  }
  function activate(id){
    const c=read(),g=c?.gifts.find(item=>item.id===id);
    if(!g)return;
    closeSheet();
    sheet("三天 Plus 体验券",`<div class="clubBody"><div class="careReward">${medal()}<b>七日集章奖励</b></div>
      <p>请在 ${esc(g.expires)}（北京时间）前使用</p>
      <button class="primary" onclick="Club.perform('gift','${g.id}')">${c.plus?"顺延三天":"立即启用三天"}</button></div>`);
  }
  function membership() {
    const c=read();
    if(!c) return;
    const adFree=`<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor"
        stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <path d="M12 2 4 5v6q0 6 8 11 8-5 8-11V5Z M8.5 11.5l2.5 2.5 5-5"/>
      </svg>广场免广告`;
    if(c.plus) {
      sheet("近七天",`<div class="clubBody memberPass">
        ${c.report ? weeklyReport(c.report) : ""}
        <div class="passExpiry"><span>${adFree}</span><span>${esc(c.expiry)} 到期</span></div>
        ${gifts(c)}
        ${c.trial_available ? '<button class="primary" onclick="Club.perform(&quot;trial&quot;)">免费体验七天</button>' : ""}
      </div>`);
      return;
    }
    sheet("AtlasMind Plus",`<div class="clubBody memberPass">
      <div class="memberPerks">
        <div>${icon("bars",22)}个人练习周报</div>
        <div>${adFree}</div>
      </div>
      ${gifts(c)}
      ${c.trial_available ?
        '<button class="primary" onclick="Club.perform(&quot;trial&quot;)">免费体验七天</button>' :
        '<p class="passEnded">体验已结束</p>'}
    </div>`);
  }
  const drills=[
    ["paper","points","练一题读图",6],
    ["pitch","defense","模拟答辩",4],
    ["uke","rhythm","节拍诊断",5],
  ];
  function choices(){
    return '<div class="clubDrills">'+drills.map(([, ,title,avatar],index)=>
      `<button onclick="Club.practice(${index})">${av(avatar,54)}<span>${title}</span></button>`).join("")+"</div>";
  }
  async function practice(index=0) {
    const [guide,kind]=drills[index];
    closeSheet();
    const owner = token, at = view;
    if(!guideBy(guide)) {
      try { await loadGuides(); }
      catch { return toast("暂时无法加载练习"); }
    }
    if(!owner || owner !== token || at !== view || !guideBy(guide) || busy) return;
    try { await joinGuide(guide); }
    catch(err) { if(owner===token)toast(err.message); return; }
    if(owner !== token || !s || s.guide!==guide || s.exercise || s.pending || !$("#text")) return;
    if($("#text").value.trim() || attachment.length || quoteId) return toast("已保留原草稿");
    const i=s.practice_shortcuts?.findIndex(x=>x.case===kind);
    if(i>=0) startSkill(i);
  }
  function activity() {
    const c=read();
    if(!c) return;
    const won=c.joined && c.claimed;
    const action=!c.joined ? "join" : "claim";
    sheet("七日集章",`<div class="clubBody">
      <div class="careReward">${medal()}<strong>${won ? "已获得星径勋章" : "星径勋章与三天 Plus"}</strong></div>
      ${won ? gifts(c) : ""}
      <div class="questRow">${blocks(c.joined ? c.count : 0)}<b>${c.joined ? c.count : 0} / 3</b></div>
      <details><summary>活动规则</summary><p>报名后七天内，任选私教完成三次练习。独立或受助完成都计数。固定演练不计入。截止前领取勋章及三天 Plus 体验券。券自领取起 30 天有效，可在会员中心使用。</p>
      ${c.joined ? "<p>截止时间　"+esc(new Date(c.deadline_at*1000).toLocaleString("zh-CN",{timeZone:"Asia/Shanghai",hour12:false}))+"（北京时间）</p>" : ""}</details>
      ${won ? "" : c.joined && c.count<3 ? choices() :
        `<button class="primary" onclick="Club.perform('${action}')">${action==="join"?"立即参加":"领取勋章"}</button>`}
      ${c.badges.length ? '<h3>我的勋章</h3><div class="badgeList">'+[...c.badges].reverse().map(date=>'<div>'+medal()+'<span>星径 · '+esc(date)+'</span></div>').join("")+'</div>' : ""}
    </div>`);
  }
  return {plus,event,ad,observe,perform,membership,activity,practice,activate};
})();
