let online = true,
  deep = true,
  events = [],
  lastEntry,
  archiveMode = "all",
  selectedDay = null;
function composer() {
  return `<div id="quoted"></div><div id="attached"></div><form class="promptBox chatComposer" onsubmit="event.preventDefault();act('talk')">
 ${ic("plusCircle", "更多工具", "toolsMenu()")}
 <textarea id="text" rows="1" maxlength="8000" oninput="draftText(this)" placeholder="发消息" aria-label="消息"></textarea>
 ${ic("mic", "语音输入", "recordVoice()")}<button type="submit" aria-label="发送" class="ic send">${icon("plane", 22)}</button></form>`;
}
function elapsed(ms) {
  return (ms / 1000).toFixed(1) + " 秒";
}
function trace(r, i) {
  const n = r.sources?.length || 0,
    changes = r.changes || [],
    steps = [...(r.steps || []), ...changes];
  const titles = [];
  if (r.duration_ms != null)
    titles.push((r.deep ? "已思考 " : "用时 ") + elapsed(r.duration_ms));
  if (n || r.searched) titles.push("已找到 " + n + " 份资料");
  if (changes.length)
    titles.push(
      (r.proposal ? "建议调整 " : "已调整 ") + changes.length + " 处",
    );
  if (!titles.length && !steps.length && !r.approach) return "";
  if (
    !steps.length &&
    !r.approach &&
    !r.issued &&
    !r.artifact &&
    !r.created &&
    !n
  )
    return "";
  if (r.created) steps.push("已生成学习路线");
  if (r.issued) steps.push("准备练习「" + r.issued.title + "」");
  if (r.artifact) steps.push("制作「" + r.artifact.title + "」");
  return `<details class="trace historyTrace"><summary>${icon("spark", 16)}<span>${titles.join(" · ") || "查看过程"}</span></summary><section>
 ${steps.map((step) => `<p>${esc(step)}</p>`).join("")}
 ${r.approach ? `<p class="approach">${esc(r.approach)}</p>` : ""}
 ${n ? `<button class="readRefs" onclick="sources(${i})">${icon("book", 16)}浏览全部资料 ${icon("next", 15)}</button>` : ""}
 </section></details>`;
}
function liveProgress(command, request, v, old) {
  const main = $("main");
  const box = document.createElement("details");
  box.className = "wait trace live";
  box.innerHTML = `<summary><i class="tb-dots" aria-hidden="true"><i></i><i></i><i></i></i><span role="status"></span></summary><section></section>`;
  main.append(box);
  let checking = false,
    p = {
      activity:
        command === "submit"
          ? "正在核对作答"
          : command === "talk"
            ? deep
              ? "正在思考"
              : "正在回复"
            : "正在更新",
    };
  const draw = () => {
    box.querySelector("span").textContent =
      p.activity +
      (p.count ? " · " + p.count + " 份资料" : "");
  };
  draw();
  bottom();
  box.ontoggle = () => {
    if (box.open && box.isConnected) bottom();
  };
  const poll = setInterval(async () => {
    if (checking || !box.isConnected || v !== view) return;
    checking = true;
    try {
      const data = await api("coaches/" + old + "/progress/" + request);
      if (!data.activity || !box.isConnected) return;
      p = data;
      draw();
      const follow =
        main.scrollHeight - main.scrollTop - main.clientHeight < 40;
      const lines = [...new Set(p.steps)];
      box.querySelector("section").innerHTML = lines
        .map((x) => `<p>${esc(x)}</p>`)
        .join("");
      if (box.open && follow) bottom();
    } catch {
    } finally {
      checking = false;
    }
  }, 700);
  return () => {
    clearInterval(poll);
    box.remove();
  };
}
function saved(r) {
  return account.bookmarks?.some((b) => b.coach === cid && b.turn === r.id);
}
async function toggleSave(i, button) {
  const id = cid,
    turn = s.history[i].id,
    flag = !saved(s.history[i]),
    owner = account.name;
  button.disabled = true;
  button.setAttribute("aria-busy","true");
  try {
    await api("coaches/" + id + "/bookmark", { turn, saved: flag });
    if (account?.name !== owner) return;
    account.bookmarks = (account.bookmarks || []).filter(
      (b) => b.coach !== id || b.turn !== turn,
    );
    if (flag) account.bookmarks.unshift({ coach: id, turn });
    button.setAttribute("aria-pressed", flag);
    button.setAttribute("title", flag ? "取消收藏" : "收藏");
    const label = button.querySelector("[data-save-label]");
    if (label) label.textContent = flag ? "取消收藏" : "收藏";
  } finally {
    button.disabled = false;
    button.removeAttribute("aria-busy");
  }
}
function dayKey(date) {
  return [date.getFullYear(), date.getMonth() + 1, date.getDate()].join("-");
}
function week() {
  const monday = new Date();
  monday.setDate(monday.getDate() - ((monday.getDay() + 6) % 7));
  return Array.from({ length: 7 }, (_, i) => {
    const d = new Date(monday);
    d.setDate(monday.getDate() + i);
    return {
      date: d,
      count: events.filter(
        (e) => e.at && dayKey(new Date(e.at * 1000)) === dayKey(d),
      ).length,
    };
  });
}
async function dashboard(period = "") {
  const v = ++view;
  $("#notice").hidden = true;
  stopAudio();
  const [data, log] = await Promise.all([api("coaches"), api(period ? "journal?period=" + encodeURIComponent(period) : "journal")]);
  if (v !== view) return false;
  if(!period && archiveMode === "month"){
    archiveMode="all";
    archiveOrigin="growth";
    archiveMonth=null;
  }
  account = data;
  events = log.map((row, index) => ({ ...row, index }));
  cid = null;
  s = null;
  quoteId = null;
  attachment = [];
  attempt = {};
  return true;
}
function counts() {
  return [
    account.coaches.filter((c) => c.goal).length,
    account.coaches.reduce((sum, c) => sum + c.done, 0),
    events.filter((e) => e.work).length,
  ];
}
// DawnUI ui-0403. One segment per planned day, using actual active dates.
// Required Notice: Copyright 2026 清晨方白晓 (Fang Baixiao in the morning)
// PolyForm Noncommercial 1.0.0 · DawnUI-LICENSE.txt
function weekDial(total, target) {
  const days = Math.min(7,Math.max(1,Math.floor(+target)||4));
  return `<svg aria-hidden="true" class="weekDial" viewBox="0 0 50 50">
    ${Array.from({length:days},(_,i)=>`<circle cx="25" cy="25" r="21" pathLength="${days*10}"
      class="${i<total?"met":""}" style="--step:${i}" stroke-dasharray="8.7 ${days*10-8.7}"
      stroke-dashoffset="${-10*i-.65}"/>`).join("")}</svg>`;
}
function activityWeek() {
  const days = week(),
    target = account.profile.weekly || 4,
    total = days.filter((d) => d.count).length;
  return `<section class="week"><div class="goal">${Island.calendar(new Date())}<div><strong>本周学习</strong><h1>${total}<span> / ${target} 天</span></h1></div>${Island.streak()}
 <button onclick="settings('growth')" aria-label="每周目标" class="goalEdit">${weekDial(total,target)}${icon("pen", 18)}</button></div>
 <div class="dates">${days.map(({ date, count }, i) => `<button aria-label="周${"一二三四五六日"[i]}，${count} 次学习" class="${count ? "active" : ""} ${dayKey(date) === dayKey(new Date()) ? "today" : ""}" onclick="openDay(${i})">${"一二三四五六日"[i]}<i>${count ? icon("ok", 18) : date.getDate()}</i></button>`).join("")}</div></section>`;
}
function openDay(i) {
  selectedDay = week()[i].date;
  archive("day");
}
function entryRow(e) {
  const i = e.index,
    coach = account.coaches.find((c) => c.id === e.coach);
  if (!coach) return "";
  return `<button class="entryRow" onclick="openEntry(${i})">${portraitOf(coach, 40)}<span><strong>${esc(e.title)}</strong><small>${esc(coach.name || "创建私教")}${e.at ? " · " + new Date(e.at * 1000).toLocaleDateString("zh-CN", { month: "numeric", day: "numeric" }) : ""}</small></span>${e.outcome ? `<em class="${e.outcome}">${attemptVerdict(e)}</em>` : icon("next", 16)}</button>`;
}
async function growth() {
  if (!(await dashboard())) return;
  const rows = account.coaches
    .map((c, i) =>
      c.goal
        ? `<div><button class="pathRow" onclick="openCoach(${i})"><span class="coachIcon">${portraitOf(c, 47)}</span><span class="pathName"><strong>${esc(c.goal)}</strong><small>${esc(c.challenge || c.current || "路线已完成")}</small><progress value="${c.done}" max="${c.total}"></progress></span><span class="waterProgress" aria-label="已通过 ${c.done} / ${c.total}">${Island.tide(Math.round(100*c.done/Math.max(1,c.total)))}</span></button>${mapCoachLink(c.id, c.name)}</div>`
        : "",
    )
    .join("");
  page(
    `<header class="main"><h1>成长</h1>${ic("calendar", "全部足迹", "archive('all')")}</header><main class="dashboard">${activityWeek()}${Yearbook.shortcut("growth")}${dayPlan()}
 <div class="shortcuts">${[
   ["folder", "作品", events.filter((x) => x.work).length, "work"],
   ["target", "挑战", events.filter((x) => x.outcome).length, "practice"],
   ["save", "收藏", account.bookmarks.length, "saved"],
 ]
   .map(
     ([k, t, n, m]) =>
       `<button onclick="archive('${m}')">${icon(k, 20)}${t} <b>${n}</b></button>`,
   )
   .join("")}</div>
 ${reviewBlock()}${pairSection()}${growthLab()}<div class="readingHeading"><h2>我的路线</h2>${rows ? '<button onclick="openReflection()">' + icon("book",17) + '阶段回看</button>' : ""}</div>${rows || `<button class="pathRow" onclick="${account.coaches.length ? "openCoach(0)" : "newCoach()"}">${icon("compass")}${account.coaches.length ? "继续探索目标" : "创建第一位私教"}${icon("next")}</button>`}
 ${events.length ? `<h2>最近足迹<button onclick="archive('all')">全部 ${icon("next", 14)}</button></h2>${events.slice(0, 4).map(entryRow).join("")}` : ""}</main>`,
    nav(2),
  );
  if ($("#agenda"))
    loadAgenda(Number(localStorage.getItem("daily:" + account.name)) || 10);
}

const archives = {
  all: "全部足迹",
  work: "作品与资料",
  practice: "挑战记录",
  saved: "我的收藏",
  day: "当天足迹",
  month: "当月足迹",
};
let archiveOrigin = "growth";
let archiveSnapshot = null;
let archiveMonth=null;
async function archive(mode, origin = "growth", restore = false, month = null) {
  const period=mode==="month" ? month.year+"-"+String(month.index+1).padStart(2,"0") : "";
  if (!(await dashboard(period))) return;
  archiveMonth=month;
  if (!restore) archiveSnapshot = null;
  archiveMode = mode;
  archiveOrigin = origin;
  const subset = events.filter(
    (e) =>
      mode === "all" || mode === "month" ||
      (mode === "work" && e.work) ||
      (mode === "practice" && e.outcome) ||
      (mode === "saved" && e.saved) ||
      (mode === "day" &&
        e.at &&
        dayKey(new Date(e.at * 1000)) === dayKey(selectedDay)),
  );
  if (mode === "saved") subset.sort((a, b) => b.saved - a.saved);
  const title =
    mode === "day"
      ? selectedDay.toLocaleDateString("zh-CN", {
          month: "long",
          day: "numeric",
        }) + "的足迹"
      : period ? month.year+" 年 "+(month.index+1)+" 月" : archives[mode];
  page(
    head(title, period ? `Yearbook.open('${origin}',${month.year},${month.index})` : origin + "()") +
      `<main class="dashboard archive"><input class="field" type="search" placeholder="搜索记录" aria-label="搜索记录"><section id="results"></section></main>`,
  );
  const input = $(".archive input");
  input.oninput = () => {
    const q = input.value.trim().toLocaleLowerCase();
    $("#results").innerHTML =
      subset
        .filter((x) => (x.title + x.excerpt).toLocaleLowerCase().includes(q))
        .map(entryRow)
        .join("") ||
      `<div class="noRows">${sky()}<h3>${q ? "没有匹配的记录" : "暂无记录"}</h3><button class="lite" onclick="home()">去找私教</button></div>`;
  };
  if (restore && archiveSnapshot) input.value = archiveSnapshot.query;
  input.oninput();
  if (restore && archiveSnapshot) $(".archive").scrollTop = archiveSnapshot.top;
}
function returnArchive() {
  return archive(archiveMode, archiveOrigin, true, archiveMonth);
}
async function openEntry(i) {
  const list = $(".archive");
  if (list) archiveSnapshot = { query: list.querySelector("input").value, top: list.scrollTop };
  else if ($(".dashboard") || $(".profile")) archiveSnapshot = null;
  const item = events[i],
    v = ++view;
  const data = await api("coaches/" + item.coach);
  if (v !== view) return;
  lastEntry = i;
  const sameCoach = cid === item.coach;
  cid = item.coach;
  s = data;
  if (!sameCoach) {
    quoteId = null;
    attempt = {};
    attachment = [];
  }
  const idx = s.history.findIndex((r) => r.id === item.turn);
  if (idx < 0) return returnArchive();
  const row = s.history[idx];
  page(
    head(archives[archiveMode], "returnArchive()") +
      `<main class="chat journalPost">
        ${row.reference && row.reference.status !== "active" ? '<p role="status">依据已变化，原作仅供历史回看。</p>' : ""}
        ${lesson(row, idx)}
        ${Yearbook.entryButton(row,i)}
        ${row.outcome && !row.skill_result && row.reference?.status === "active" && row.reference?.quotable === true ? `<button class="lite" onclick="openEvidence(cid,'${row.id}',()=>openEntry(${i}))">查看作答依据</button>` : ""}
        ${row.project_offer ? `<button class="lite" onclick="openProjectOffer('${row.id}',()=>openEntry(${i}))">查看实战提议</button>` : ""}
        ${row.scope ? mapLink(cid, row.node, null, row.scope) :
          s.route.includes(row.node) ? mapLink(cid, row.node, s.revision, null).replace("在地图中查看", "查看当前节点") : ""}
        <button class="primary" onclick="chat()">回到对话</button></main>`,
  );
}
function settings(origin) {
  sheet(
    "学习偏好",
    `<form class="prefForm" onsubmit="savePrefs(event,'${origin}')">
 <strong>每周学习天数</strong><div class="daysInput">${Array.from({ length: 7 }, (_, i) => `<label><input type="radio" name="weekly" value="${i + 1}" ${(account.profile.weekly || 4) === i + 1 ? "checked" : ""}><span>${i + 1}</span></label>`).join("")}</div>
 <label for="pref">教学方式</label>
 <textarea id="pref" class="answer" name="preference" placeholder="先示范，再让我独立练习" maxlength="100">${esc(account.profile.preference || "")}</textarea>
 <button class="primary">保存</button></form>`,
  );
}
async function savePrefs(e, origin) {
  e.preventDefault();
  const panel = e.target, save = panel.querySelector("button.primary");
  if (save.disabled) return;
  const form = Object.fromEntries(new FormData(panel));
  save.disabled = true;
  save.setAttribute("aria-busy","true");
  try {
    const profile = await api("preferences", {
      preference: form.preference,
      weekly: Number(form.weekly),
    });
    if (!panel.isConnected) return;
    account.profile = profile;
    // Keep the current list and focus. A late dashboard refresh would remove
    // any sheet opened immediately after saving.
    if (origin === "me") {
      const value = $(".profile [data-weekly]");
      if (value) value.textContent = profile.weekly + " 天";
    } else {
      const current = $(".dashboard .week");
      if (current) {
        current.outerHTML = activityWeek();
        panel.closest(".sheet").returnFocus = $(".dashboard .week .goalEdit");
      }
    }
    closeSheet();
  } catch (error) {
    if (panel.isConnected) toast(error.message || "暂时无法保存");
    return;
  } finally {
    save.disabled=false;
    save.removeAttribute("aria-busy");
  }
}
function passedChallenges() {
  return events.filter((e) => e.outcome === "pass" && !e.skill_result && !e.rehearsal);
}
function achievements(origin = "me") {
  const passed = passedChallenges();
  sheet(
    "通过的挑战",
    passed.length ? passed.map(entryRow).join("") : "<p>还没有通过的挑战</p>",
  );
  archiveMode = "practice";
  archiveOrigin = origin;
}
async function me() {
  if (!(await dashboard())) return;
  const [coaches, done, works] = counts();
  const menu = (k, title, sub, action, label="") =>
    `<button class="prefRow ${k==="bell" && account.coaches.some(c=>c.letter?.unread)?"hasMail":""}" onclick="${action}"
      ${label ? `aria-label="${esc(label)}" aria-description="${esc(sub||"")}"` : ""}>
      ${icon(k, 21)}<span>${title}</span>${sub ? `<span class="prefValue"${k === "calendar" ? " data-weekly" : ""}>${esc(sub)}</span>` : ""}${icon("next", 16)}</button>`;
  const activity = account.club;
  const reward = activity?.joined && !activity.claimed && activity.count===3 ? "待领取" : activity?.badges.length;
  page(
    `<main class="profile">${Yearbook.identity()}
 <div class="numbers"><button onclick="home()"><b>${coaches}</b>私教</button><button onclick="growth()"><b>${done}</b>已通过</button><button onclick="archive('work','me')"><b>${works}</b>作品与资料</button></div>
 ${Yearbook.shortcut("me")}${Club.plus()}<div class="personal"><section>${account.service_unread!=null ? menu("plane", "消息中心"+Care.badge(account.service_unread), "", "Care.inbox()", "消息中心") : ""}${account.club ? menu("flag", "活动与勋章", reward || "", "Club.activity()", "活动与勋章") : ""}${menu("bell", "私教来信", account.coaches.filter((c) => c.routine).length || "", "agreements()")}${menu("book", "学习记忆", "", "memoryCoaches()")}${menu("calendar", "每周目标", (account.profile.weekly || 4) + " 天", "settings('me')")}<button class="prefNote prefRow" onclick="settings('me')">${icon("lamp", 21)}<span>学习偏好</span>${icon("next",16)}</button></section>
 <section>${menu("save", "我的收藏", account.bookmarks.length, "archive('saved','me')")}${menu("flag", "通过的挑战", passedChallenges().length, "achievements()")}</section>
 ${milestones()}<section>${menu("heart", "喜欢的教练", account.likes?.length || 0, "discover('喜欢')")}${menu("compass", "我的训练室", "", "lab()")}${menu("trash", "最近删除", "", "showTrash()")}${menu("lock", "账号安全", "", "accountAccess()")}${menu("chat", "反馈问题", "", "pilotFeedback()")}${menu("lock", "隐私说明", "", "privacy()")}${menu("book", "开源许可", "", "componentLicenses()")}${menu("exit", "退出登录", "", "logout()")}</section></div></main>`,
    nav(3),
  );
}
