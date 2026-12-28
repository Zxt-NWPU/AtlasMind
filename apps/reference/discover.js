let guides = [],
  filterGuide = "全部",
  guideSearch = "",
  originGuide = "home()",
  guideScroll = 0;
let catalogRequest;
async function loadGuides() {
  if (guides.length) return;
  const owner = token;
  if (catalogRequest?.owner === owner) return catalogRequest.ready;
  const request = {owner};
  catalogRequest = request;
  request.ready = api("guides").then(rows => {
    if (!Array.isArray(rows) || !rows.length || !rows.every(g =>
      typeof g?.id === "string" && /^[a-zA-Z0-9_-]+$/.test(g.id) &&
      typeof g.topic === "string" && Array.isArray(g.plan?.nodes) && g.plan.nodes.every(n => n?.title)))
      throw new Error("广场暂不可用");
    if (token === owner) guides = rows;
  }).finally(() => {
    if (catalogRequest === request) catalogRequest = null;
  });
  return request.ready;
}
function sticker(i, size = 50) {
  return `<i class="sticker" aria-hidden="true" style="--size:${size}px;--cell:${(i % 3) * 50}% ${Math.floor(i / 3) * 50}%"></i>`;
}
function pilot(title, label, action) {
  return `<section class="pilot"><h2>${title}</h2><button onclick="${action}">${label}${icon("next", 14)}</button></section>`;
}
function guideBy(key) {
  return guides.find((x) => x.id === key);
}
function enrolled(key) {
  return account.coaches.find((c) => c.guide === key);
}
function introRow(item) {
  return `<button class="introRow" onclick="openGuide('${item.id}', 'home')">${av(item.avatar, 53)}<span><b>${esc(item.topic)}</b></span>${icon("next", 16)}</button>`;
}
function blockTitle(text, label, action) {
  return `<h2 class="blockTitle">${text}<button onclick="${action}">${label}${icon("next", 14)}</button></h2>`;
}
function inboxSamples() {
  const sample = guides.filter(g => !enrolled(g.id)).slice(0,2);
  return sample.length ? blockTitle("体验课", "教练广场", "discover()") + sample.map(introRow).join("") : "";
}
function inboxBody(rows) {
  const has = account.coaches.length,
    ready =
      account.coaches.find((c) => c.challenge) ||
      account.coaches.find((c) => c.current);
  const title = ready?.challenge || ready?.current;
  const heading =
    has && ready
      ? `<button class="resumeBox" onclick="enter('${ready.id}')"><span><b>${esc(title)}</b><em>${icon("play",20)}继续练习</em></span>${Island.faces(account.coaches.filter(c=>c.total))}</button>`
      : "";
  if (!has) return `<section class="emptyInbox"><h2>想学点什么？</h2>
    <button class="primary" aria-label="创建我的第一位私教" onclick="newCoach()">${icon("add",20)}自建私教</button>
    <button class="lite" onclick="discover()">${icon("compass",20)}选择已有场景</button></section>`;
  return `${rows}
 <div class="homeExtra">${heading}
 ${toolRail()}
 ${has < 4 ? `<div class="guideSamples">${inboxSamples()}</div>` : ""}
 ${!ready && has ? `<button class="extraCoach" onclick="newCoach()">${icon("add",20)}创建私教</button>` : ""}
 </div>`;
}
function welcomeCoach() {
  if (s.exercise || s.pending) return "";
  if (s.guide && s.plan) {
    return `<h2 class="guideIntro">${esc(s.plan.goal)}</h2>
 ${chatMessage(`<div class="guideQuestion">${esc(s.opening)}</div>`)}
 ${routePreview()}<div class="firstPair"><button class="primary" onclick="nodeLesson('${s.current}')">${icon("play",19)}开始第一练</button>
 ${invite(false)}</div><button class="lite" onclick="seedDraft('我想调整路线，我现在的水平是')" aria-label="按我的情况调整">${icon("tune",18)}调整路线</button>`;
  }
  return `<div class="newIntro"><h2>你想学会什么？</h2>${["想学会弹唱，刚拿到第一把琴", "练习项目答辩，我容易紧张", "学手机摄影，想拍好旅行照"].map((line, i) => `<button onclick="seedDraft('${line}')">${sticker([1, 7, 6][i], 38)}${line}${icon("pen", 15)}</button>`).join("")}</div>`;
}
function reviewGoal(plan) {
  if (!plan?.goal) return "";
  return `<details class="replyContext"><summary>${icon("target",18)}核对学习目标${icon("next",16)}</summary>
    <div><p>${esc(plan.goal)}</p>${(plan.nodes || []).map(n => `<p>${esc(n.title)}${n.lesson?.objective ? " · " + esc(n.lesson.objective) : ""}</p>`).join("")}
    ${!s.pending ? '<button type="button" onclick="seedDraft(\'我想调整学习目标：\')">用原话调整目标</button>' : ""}</div></details>`;
}
function seedDraft(value) {
  const el = $("#text");
  if (!el) return;
  el.value = el.value ? el.value + "\n" + value : value;
  draftText(el);
  el.focus();
}
async function discover(category = "全部", restore = false) {
  const v = ++view;
  $("#notice").hidden = true;
  if (!restore) {
    filterGuide = category;
    guideSearch = "";
    guideScroll = 0;
    guideTasks.clear();
  }
  stopAudio();
  let data;
  try {
    [data] = await Promise.all([api("coaches"), loadGuides()]);
  } catch {
    if (v === view) toast("广场暂不可用，请稍后重试");
    return;
  }
  if (v !== view) return;
  account = data;
  cid = null;
  s = null;
  attachment = [];
  attempt = {};
  quoteId = null;
  page(
    `<header class="main"><h1>教练广场</h1>${ic("add", "创建私教", "newCoach()")}</header>
 <main class="discovery">
 <section class="guideSearchArea" aria-label="筛选教练">
 <label class="guideFind rubber">${icon("search", 18)}<input id="guideQuery" type="search" placeholder="搜索教练或能力" aria-label="搜索广场"></label>
 <details class="guideTasks"><summary aria-label="按能力任务筛选">${icon("tune",22)}</summary><div>
 ${guides.map(g => `<button type="button" data-task="${esc(g.id)}" onclick="chooseGuideTask(this.dataset.task)">${esc(g.topic)}</button>`).join("")}
 </div></details>
 <div class="chosenTopics"></div>
 </section>
 <div class="filters ribbon">${["全部", "表达", "兴趣", "学术", "喜欢"].map((x) => `<button onclick="chooseCategory('${x}')">${x}</button>`).join("")}</div>
 <section class="coachStage" aria-label="选一位教练"></section>
 <button id="spotlight" class="dailyTrial" onclick="dailyTrial()">${icon("flag",19)}今日挑战${icon("next",17)}</button>
 <div class="guideGrid" aria-live="polite"></div></main>`,
    nav(1),
  );
  const q = $("#guideQuery");
  q.value = guideSearch;
  q.oninput = () => {
    guideSearch = q.value;
    renderGuides();
  };
  renderGuides();
  atlasMotion.gallery($(".coachStage"),guides,restore);
  $("main").scrollTop = guideScroll;
}
function chooseCategory(name) {
  filterGuide = name;
  guideTasks.clear();
  renderGuides();
}
const guideTasks = new Set();
function chooseGuideTask(key) {
  const removed = document.activeElement?.closest(".chosenTopics button");
  if (guideTasks.has(key)) guideTasks.delete(key);
  else if (guideBy(key)) guideTasks.add(key);
  filterGuide = "全部";
  renderGuides();
  if (removed) ($(".chosenTopics button") || $(".guideTasks summary")).focus({preventScroll:true});
}
function renderGuides() {
  const grid = $(".guideGrid");
  const before = new Map([...grid.children].map(row=>[row.dataset.guide,row.getBoundingClientRect().top]));
  const q = guideSearch.toLocaleLowerCase().trim();
  $("#spotlight").hidden = !!q || filterGuide !== "全部" || !!guideTasks.size;
  $(".coachStage").hidden=!guides.length || $("#spotlight").hidden;
  const selection=guides.filter(g=>guideTasks.has(g.id));
  $(".chosenTopics").innerHTML=selection.map(g=>
    `<button data-key="${esc(g.id)}" aria-label="移除${esc(g.topic)}" onclick="chooseGuideTask(this.dataset.key)">${esc(g.topic)}${icon("close",18)}</button>`).join("");
  document.querySelectorAll(".guideTasks [data-task]").forEach(b => {
    const selected=String(guideTasks.has(b.dataset.task));
    if (b.getAttribute("aria-pressed")!==selected) b.setAttribute("aria-pressed",selected);
  });
  document
    .querySelectorAll(".filters button")
    .forEach((b) =>
      b.setAttribute("aria-pressed", b.innerText === filterGuide),
    );
  Island.underline($(".filters"));
  grid.innerHTML =
    guides
      .filter(
        (g) =>
          (!guideTasks.size || guideTasks.has(g.id)) &&
          (filterGuide === "全部" ||
            filterGuide === g.category ||
            (filterGuide === "喜欢" && account.likes.includes(g.id))) &&
          [
            g.name,
            g.topic,
            g.plan.goal,
            g.style,
            ...g.plan.nodes.map((n) => n.title),
          ]
            .join(" ")
            .toLocaleLowerCase()
            .includes(q),
      )
      .map(
        (g) =>
          `<article data-guide="${esc(g.id)}" class="guideTile tone${g.avatar}"><button class="tileBody" onclick="openGuide('${g.id}')"><i class="cover">${av(g.avatar, 120)}</i><div class="tileCopy"><b>${esc(g.topic)}</b>${enrolled(g.id) ? `<span role="img" aria-label="已加入">${icon("ok",16)}</span>` : ""}</div></button>${likeButton(g.id)}</article>`,
      )
      .join("") ||
    `<div class="noGuide">${sticker(8, 86)}<h3>${!q && filterGuide==="喜欢" ? "还没收藏教练" : "还没有合适的教练"}</h3><button class="lite" onclick="${q ? "newCoach()" : "chooseCategory('全部')"}">${q ? "创建专属私教" : "浏览全部"}</button></div>`;
  if (!before.size || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  for (const row of grid.children) {
    const from=before.get(row.dataset.guide);
    const dy=from==null ? 12 : Math.max(-70, Math.min(70, from-row.getBoundingClientRect().top));
    if (dy || from==null) row.animate([{translate:"0 "+dy+"px",opacity:from==null?0:.7},{translate:"0 0",opacity:1}],
      {duration:360,easing:"cubic-bezier(.2,.8,.2,1)"});
  }
}
// A search can replace the button while the request is in flight.
const savingLikes = new Map();
function likeButton(key) {
  const liked = account.likes.includes(key);
  const pending = savingLikes.get(key) === view;
  return `<button class="favGuide" data-like="${esc(key)}" onclick="likeGuide(this.dataset.like,this)" ${pending?'disabled aria-busy="true"':''} aria-pressed="${liked}" aria-label="${liked ? "取消喜欢" : "喜欢"}${esc(guideBy(key).name)}">${icon("heart", 18)}</button>`;
}
async function likeGuide(key, b) {
  const v = view, liked = !account.likes.includes(key);
  if (savingLikes.get(key) === v) return;
  savingLikes.set(key,v);
  const current = () => [...app.querySelectorAll(".favGuide")].find(el=>el.dataset.like===key);
  b.disabled = true;
  b.setAttribute("aria-busy","true");
  try {
    await api("guides/" + key + "/like", { liked });
    if (view !== v) return;
    account.likes = account.likes.filter(k => k !== key);
    if (liked) account.likes.push(key);
    const target=current();
    if (!target) return;
    if (!liked && $(".guideGrid") && filterGuide==="喜欢") {
      const row=target.closest(".guideTile");
      const next=row.nextElementSibling || row.previousElementSibling;
      renderGuides();
      const tiles=[...app.querySelectorAll(".guideTile")];
      (tiles.find(el=>el.dataset.guide===next?.dataset.guide)?.querySelector(".favGuide") || $(".noGuide button"))?.focus({preventScroll:true});
      return;
    }
    target.setAttribute("aria-pressed",String(liked));
    target.setAttribute("aria-label",(liked?"取消喜欢":"喜欢")+guideBy(key).name);
    if (liked) Island.heart(target);
  } catch (error) {
    if (view===v) toast(error.message || "未能更新喜欢状态");
  } finally {
    if (savingLikes.get(key)===v) savingLikes.delete(key);
    const target=view===v && current();
    if (target) {
      target.disabled = false;
      target.removeAttribute("aria-busy");
    }
  }
}
function dailyTrial() {
  if (!guides.length) return toast("暂无可用场景");
  const now = new Date(),
    day = Math.floor(
      Date.UTC(now.getFullYear(), now.getMonth(), now.getDate()) / 86400000,
    );
  const item = guides[day % guides.length];
  openGuide(item.id);
  trialGuide(item.id);
}
function openGuide(key, origin = "discover") {
  const g = guideBy(key),
    mine = enrolled(key);
  if (!g) return toast("这个场景暂不可用");
  if ($(".discovery")) guideScroll = $("main").scrollTop;
  originGuide = origin === "home" ? "home()" : "discover(filterGuide,true)";
  page(
    head(g.topic, originGuide, likeButton(key)) +
      `<main class="guidePage tone${g.avatar}">
 <div class="bio">${av(g.avatar, 125)}<div><h1>${g.name}</h1><strong>${esc(g.plan.goal)}</strong></div></div>
 <details class="moreInfo"><summary>教学方式</summary><p>${esc(g.style)}</p></details><button class="trialLine" onclick="trialGuide('${key}')">${sticker(2, 55)}<span><b>试练一道</b></span>${icon("next", 17)}</button>
 <h2>先练这三步</h2>${g.plan.nodes.map((n, i) => `<details class="syllabus"><summary><i>${i + 1}</i>${n.title}<small>${n.lesson.minutes} 分钟</small>${icon("next", 15)}</summary>${lessonSteps(n.lesson)}</details>`).join("")}${workshopLink(key)}</main>
 <footer class="actionFoot"><button class="primary" onclick="joinGuide('${key}')">${mine ? "继续学习" : "加入我的私教"}</button></footer>`,
  );
}
function trialGuide(key) {
  const q = guideBy(key).quiz;
  closeSheet();
  sheet(
    "试练一道",
    `<div class="tryQuiz"><h3>${esc(q.question)}</h3>${q.choices.map((c, j) => `<button class="choice" onclick="resolveTrial('${key}',${j})">${esc(c)}</button>`).join("")}<div id="guideResult" aria-live="polite"></div></div>`,
  );
}
function resolveTrial(key, j) {
  const g = guideBy(key),
    q = g.quiz;
  document.querySelectorAll(".tryQuiz .choice").forEach((b, i) => {
    b.disabled = true;
    b.classList.add(i === q.best ? "correct" : i === j ? "miss" : "other");
  });
  $("#guideResult").innerHTML =
    `<p>${esc(q.feedback)}</p><button class="primary" onclick="joinGuide('${key}',${j})">${enrolled(key) ? "继续学习" : "加入我的私教"}</button>`;
}
async function joinGuide(key, pick) {
  if (busy) return;
  const existing = enrolled(key);
  if (existing) return enter(existing.id);
  busy = true;
  const v = view;
  try {
    const { id } = await api("coaches", { guide: key });
    if (view !== v) return;
    await enter(id);
    if (
      pick !== undefined &&
      cid === id &&
      !s.history.length &&
      !$("#text")?.value
    ) {
      const q = guideBy(key).quiz;
      seedDraft(
        "刚才试练「" +
          q.question +
          "」我选了「" +
          q.choices[pick] +
          "」。请根据我的回答，带我练第一步。",
      );
    }
  } finally {
    busy = false;
  }
}
let portraitPreviewSerial = 0;
function choosePortrait(discard = false) {
  ++portraitPreviewSerial;
  closeSheet();
  sheet(
    "更换头像",
    `${cfg.portrait_model ? portraitDesign() : ""}<div class="portraitGrid">${[4, 5, 6, 7, 8, 9, 10, 11, 0, 1, 2, 3].map((i) => `<button onclick="changePortrait(${i})" aria-label="头像 ${i + 1}" aria-pressed="${!s.picture && s.avatar === i}">${av(i, 53)}</button>`).join("")}</div>`,
  );
  if (cfg.portrait_model && !discard) showPainting(cid, $(".paintStyles"));
}
async function changePortrait(i, ticket = null) {
  if (busy) return;
  const v = view, coach = cid, owner = token;
  busy = true;
  try {
    const result = await api("coaches/" + coach + "/portrait", {
      avatar: i,
      ticket,
      revision: s.revision,
    });
    if (view === v && cid === coach && token === owner) {
      s = result;
      chat();
    }
  } finally {
    busy = false;
  }
}

function portraitOf(item, size) {
  if (!item.picture) return av(item.avatar, size);
  return `<img alt="" class="av generated" style="--s:${size}px" src="${esc(item.picture)}">`;
}
function drawPortrait(style) {
  const panel = $(".paintStyles");
  if (!panel || busy) return;
  showPainting(cid, panel, {
    style,
    idea: $("#artIdea")?.value || "",
    revision: s.revision,
  });
}
async function showPainting(old, panel, request = null) {
  if (!panel?.isConnected || old !== cid) return;
  const serial = ++portraitPreviewSerial, owner = token;
  const current = () => panel.isConnected && old === cid && owner === token && serial === portraitPreviewSerial;
  if (request)
    panel.innerHTML = `<div class="drawing">${portraitOf(s, 68)}正在设计专属形象…</div>
      <button type="button" class="lite" onclick="choosePortrait(true)">取消预览并重新选择</button>`;
  try {
    const result = await api("coaches/" + old + "/portrait-preview", request);
    if (!current()) return;
    if (result.status === "idle") {
      panel.outerHTML = portraitDesign();
      return;
    }
    if (result.status === "painting") {
      if (!panel.querySelector(".paintWait"))
        panel.innerHTML = `<div class="drawing paintWait">${portraitOf(s, 68)}<b>正在绘制头像…</b>
          <button class="lite" onclick="choosePortrait(true)">取消预览并重新选择</button></div>`;
      setTimeout(() => { if (current()) showPainting(old, panel); }, 2400);
      return;
    }
    if (result.status === "failed") throw new Error(result.message);
    panel.innerHTML = `<div class="draftPicture">${portraitOf(result, 146)}<b>${esc(result.caption)}</b><div class="nodeActions"><button class="lite" onclick="choosePortrait(true)">保留原头像</button><button class="primary" id="savePicture">使用新头像</button></div></div>`;
    $("#savePicture").onclick = () => changePortrait(s.avatar, result.ticket);
  } catch (e) {
    if (current())
      panel.innerHTML = `<p>${esc(e.message)}</p><button class="lite" onclick="choosePortrait(true)">返回选择</button>`;
  }
}
