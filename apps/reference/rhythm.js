const weekNames = "一二三四五六日";
function routineLine(r) {
  if (!r) return "未开启";
  let days =
    r.days.length === 7
      ? "每天"
      : r.days.join("") === "12345"
        ? "工作日"
        : r.days.join("") === "67"
          ? "周末"
          : "周" + r.days.map((d) => weekNames[d - 1]).join("、");
  return days + " " + r.clock;
}
function agreements() {
  closeSheet();
  const choices = account.coaches
    .map((c, i) =>
      c.goal
        ? `<button class="coachPick" onclick="editRoutine(${i})">${portraitOf(c, 42)}<strong>${esc(c.name)}</strong><span>${routineLine(c.routine)}</span>${icon("next", 16)}</button>`
        : "",
    )
    .join("");
  sheet(
    "私教来信",
    choices ||
      `<button class="choice" onclick="newCoach()">创建私教${icon("next", 16)}</button>`,
  );
}
function editRoutine(index = -1, proposal = false) {
  const coach = index < 0 ? s : account.coaches[index];
  const config = (proposal && coach.history.at(-1)?.routine) ||
    coach.routine || { clock: "20:00", days: [1, 3, 5], minutes: 10 };
  closeSheet();
  sheet(
    "约好练习时间",
    `<form id="setRoutine" class="rhythmForm">
 <div class="whoWrites">${portraitOf(coach, 44)}<strong>${esc(coach.name)}</strong><input type="time" name="clock" aria-label="北京时间" required value="${config.clock}"></div>
 <fieldset><legend>每周</legend><div class="pickDays">${Array.from(weekNames, (d, i) => `<label><input type="checkbox" name="weekday" value="${i + 1}" ${config.days.includes(i + 1) ? "checked" : ""}><span>${d}</span></label>`).join("")}</div></fieldset>
 <fieldset><legend>每次练习</legend><div class="pickDays">${[5, 10, 20, 30].map((n) => `<label><input type="radio" name="minutes" value="${n}" ${n === config.minutes ? "checked" : ""}><span>${n} 分钟</span></label>`).join("")}</div></fieldset>
 <p>按北京时间发到私教会话</p>
 <button class="primary">${coach.routine ? "保存约定" : "确认约定"}</button>
 ${coach.routine ? '<button class="quiet" type="button" id="cancelMail">停止来信</button>' : ""}</form>`,
  );
  const form = $("#setRoutine"),
    old = index < 0 ? cid : coach.id;
  async function save(routine) {
    if (busy) return;
    busy = true;
    try {
      const result = await api("coaches/" + old + "/routine", {
        revision: coach.revision,
        routine,
      });
      if (!form.isConnected) return;
      closeSheet();
      if (index < 0) {
        s = result;
        chat();
      } else await me();
      toast(routine ? routineLine(routine) + " 收到私教来信" : "已停止来信");
    } catch (e) {
      toast(e.message);
    } finally {
      busy = false;
    }
  }
  form.onsubmit = (e) => {
    e.preventDefault();
    const data = new FormData(form);
    const days = data.getAll("weekday").map(Number);
    if (!days.length) return toast("请至少选一天");
    save({
      clock: data.get("clock"),
      days,
      minutes: Number(data.get("minutes")),
    });
  };
  if ($("#cancelMail")) $("#cancelMail").onclick = () => save(null);
}
function memoryCoaches() {
  closeSheet();
  sheet("学习记忆", `<p>选择一位私教查看长期条件和学习记录。</p>
    ${account.coaches.map((c, i) => `<button class="coachPick recallPick" onclick="coachRecall(account.coaches[${i}].id,'me')">${portraitOf(c, 40)}<strong>${esc(c.name || "新私教")}<span>${esc(c.goal || "创建中")}</span></strong>${icon("next", 16)}</button>`).join("") || "<p>还没有私教。</p>"}`);
}
async function coachRecall(id = cid, origin = "chat") {
  if (!id) return;
  closeSheet();
  sheet("学习记忆", "<p>正在读取…</p>");
  const panel = $(".sheet"), v = view;
  try {
    const data = await api("coaches/" + id);
    if (!panel.isConnected || v !== view) return;
    renderRecall(data, id, origin);
  } catch (e) {
    if (!panel.isConnected || v !== view) return;
    closeSheet();
    sheet("学习记忆", `<p>${esc(e.message)}</p><button id="retryRecall">重新读取</button>`);
    $("#retryRecall").onclick = () => coachRecall(id, origin);
  }
}
function renderRecall(data, id, origin) {
  closeSheet();
  const records = Object.values(data.learning || {}).sort((a,b) => (b.last || 0) - (a.last || 0));
  const past = records.map(r => `<section class="memoryEntry"><strong>${esc(r.title)}</strong>
    <button data-source="${esc(r.source || "")}">${r.tries} 次练习 ${icon("next", 14)}</button>
    ${(r.gaps || []).map(g => `<button class="gapLine" data-source="${esc(g.source || "")}">${esc(g.title)} · 待巩固${g.count > 1 ? " × " + g.count : ""}</button>`).join("")}
    ${(r.resolved || []).map(t => `<div class="pastWin">${icon("ok", 16)}${esc(t)}</div>`).join("")}</section>`).join("");
  sheet("学习记忆", `<div class="recallContent"><p><b>${esc(data.name)}</b> · 仅此私教</p>
    ${origin === "me" ? '<button type="button" id="otherRecall">切换私教</button>' : ""}
    <h3>本人填写的长期条件</h3><form id="stay" class="rhythmForm">
    <textarea maxlength="360" aria-label="希望私教记住" placeholder="希望这位私教记住什么？">${esc(data.remember || "")}</textarea>
    <div class="saveRecall">${data.remember ? '<button type="button" id="dropRecall">忘掉这段</button>' : ""}<button class="primary">记住</button></div>
    <div id="recallConfirm" hidden><p>清除 ${esc(data.name)} 的这段长期条件？历史会话、作品和系统学习记录会保留，其他私教不受影响。</p>
    <button type="button" id="cancelRecall">取消</button><button type="button" id="confirmRecall">确认清除</button></div>
    <div id="recallError" role="alert"></div></form><h3>系统生成的学习记录</h3>
    <p>根据验收记录汇总，可回看原作。</p>${past || "<p>还没有可汇总的练习记录。</p>"}</div>`);
  const form = $("#stay"), panel = $(".sheet"), v = view;
  const switcher = $("#otherRecall");
  if (switcher) switcher.onclick = memoryCoaches;
  panel.querySelectorAll("[data-source]").forEach(b => b.onclick = () => recallSource(b.dataset.source, id, origin));
  const confirm = $("#recallConfirm"), drop = $("#dropRecall");
  if (drop) drop.onclick = () => { confirm.hidden = false; drop.disabled = true; };
  $("#cancelRecall").onclick = () => { confirm.hidden = true; if (drop) drop.disabled = false; };
  $("#confirmRecall").onclick = () => save("");
  async function save(remember) {
    if (busy || !panel.isConnected || v !== view) return;
    busy = true;
    form.querySelectorAll("button").forEach(b => b.disabled = true);
    try {
      const result = await api("coaches/" + id + "/remember", { remember, revision: data.revision });
      if (!panel.isConnected || v !== view) return;
      closeSheet();
      if (origin === "chat" && cid === id) {
        s = { ...result, letter: s.letter, mail: s.mail };
        chat();
      } else if (origin === "me") {
        // Keep the profile mounted. A late dashboard redraw would close the
        // next coach picker if the learner reopened it straight after saving.
        const summary = account.coaches.find(c => c.id === id);
        if (summary) summary.revision = result.revision;
      }
      toast(remember ? "已记住" : "已清除");
    } catch (e) {
      if (!panel.isConnected || v !== view) return;
      const error = $("#recallError");
      error.textContent = e.message || "保存失败";
      const reload = document.createElement("button");
      reload.type = "button";
      reload.textContent = "重新读取当前内容";
      reload.onclick = () => coachRecall(id, origin);
      error.append(reload);
      form.querySelectorAll("button").forEach(b => b.disabled = false);
    } finally { busy = false; }
  }
  form.onsubmit = e => {
    e.preventDefault();
    const text = form.querySelector("textarea").value.trim();
    if (text) save(text); else toast("先写下想记住的内容");
  };
}
async function recallSource(id, coach = cid, origin = "chat") {
  if (!id) return toast("这条记录没有可回看的来源");
  if (origin === "me") {
    closeSheet();
    const v = view + 1;
    try {
      await enter(coach);
      if (view !== v || cid !== coach) return;
    } catch (e) { return toast(e.message || "读取失败"); }
  }
  if (cid !== coach || !s) return;
  const i = s.history.findIndex(r => r.id === id);
  if (i < 0) return toast("原记录已不可用，请重新读取");
  closeSheet();
  visitTurn(i);
}
function planOffer(last) {
  if (!last?.routine || s.pending || !s.plan || last.revisionAgreed) return "";
  if (
    s.routine &&
    s.routine.clock === last.routine.clock &&
    s.routine.days.join() === last.routine.days.join() &&
    s.routine.minutes === last.routine.minutes
  )
    return "";
  return `<button class="coachPick" onclick="editRoutine(-1,true)">${icon("clock")}${routineLine(last.routine)} · ${last.routine.minutes} 分钟<strong>确认时间</strong>${icon("next", 16)}</button>`;
}
function mailbox(letter) {
  const active = s.letter?.id === letter.id;
  if (active) letter = s.letter;
  return `<article class="letter"><time>${new Date(letter.at * 1000).toLocaleString("zh-CN", { month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit", timeZone: "Asia/Shanghai" })}</time>${chatMessage(`<div>${esc(letter.text)}</div>${active ? `<button onclick="beginLetter()">${s.letter.question ? "回答这道题" : letter.exercise ? "接着练" : letter.warmup ? "开始热身" : letter.review ? "开始复习" : "开始练习"} ${icon("next", 16)}</button>` : ""}${letter.scope ? mapLink(cid, letter.node, null, letter.scope) : ""}${active && letter.quiet ? `<button onclick="editRoutine()">调整来信时间</button>` : ""}`)}</article>`;
}
function threadBody() {
  const mail = [...(s.mail || [])];
  if (s.letter && !mail.some((l) => l.id === s.letter.id)) mail.push(s.letter);
  let body = s.history.length ? "" : welcomeCoach();
  s.history.forEach((r, i) => {
    while (mail.length && mail[0].at <= r.at) body += mailbox(mail.shift());
    body += lesson(r, i, true);
  });
  return body + mail.map(mailbox).join("");
}
async function beginLetter() {
  const l = s.letter;
  if (!l || busy) return;
  if (s.exercise) return exercise();
  if (l.question)
    return act("interview", "", null, null, false, { letter: l.id });
  if (l.warmup)
    return act(
      "talk",
      `我有${l.minutes}分钟，用「${l.title}」带我做一个短练习。`,
      l.review ? l.node : null,
    );
  if (l.review)
    return act("talk", `换个场景，带我复习「${l.title}」。`, l.node);
  if (l.node === s.current) startLive(false);
}
async function readLetter() {
  const l = s?.letter,
    old = cid;
  if (!l?.unread || document.hidden || !$(".chat") || $(".sheet")) return;
  try {
    await api("coaches/" + old + "/letters/" + l.id + "/read", {});
    l.unread = false;
  } catch {}
}
let checkingMail = false;
async function checkMail() {
  if (!token || busy || document.hidden || checkingMail || !account) return;
  const who = token,
    v = view;
  checkingMail = true;
  try {
    const rows = await api("letters");
    if (token !== who || view !== v || busy || document.hidden) return;
    const incoming = rows.find((r) => r.coach === cid);
    if (incoming && $(".chat") && !$(".sheet")) {
      if (s.letter?.id !== incoming.letter.id) {
        s.letter = incoming.letter;
        $(".chat").insertAdjacentHTML("beforeend", mailbox(s.letter));
        bottom();
      }
      readLetter();
    } else if (
      $(".inbox") &&
      !$(".sheet") &&
      rows.some(
        (r) => !account.coaches.some((c) => c.letter?.id === r.letter.id),
      )
    )
      await home();
    const tab = $("nav button:first-child");
    if (tab) tab.classList.toggle("hasLetter", rows.length > 0 && !$(".inbox"));
  } catch {
  } finally {
    checkingMail = false;
  }
}
setInterval(checkMail, 20000);
document.addEventListener("visibilitychange", () => {
  if (!document.hidden) checkMail();
});
async function weekPlan() {
  const v = view;
  let items;
  try {
    items = await api("reviews");
  } catch {
    if (v === view && token) toast("暂时无法读取复习日程，请点日程重试");
    return;
  }
  if (view !== v) return;
  closeSheet();
  let date = "";
  sheet(
    "复习日程",
    items
      .map((r, i) => {
        const header =
          date !== r.date
            ? `<h3 class="reviewDay">${r.days <= 0 ? "今天" : r.days === 1 ? "明天" : r.date.slice(5).replace("-", "月") + "日"}</h3>`
            : "";
        date = r.date;
        return (
          header +
          `<div class="mapReviewRow"><button class="coachPick" data-due="${i}">${portraitOf(account.coaches.find((c) => c.id === r.coach) || {}, 36)}<strong>${esc(r.focus || r.title)}</strong>${icon("next", 16)}</button>${mapLink(r.coach, r.node, r.revision, r.scope)}</div>`
        );
      })
      .join("") || "<p>这周还没有待复习的内容</p>",
  );
  document.querySelectorAll("[data-due]").forEach(
    (button) =>
      (button.onclick = () => {
        const r = items[Number(button.dataset.due)];
        const j = reviewItems().findIndex(
          (v) =>
            v.node === r.node &&
            v.c.id === r.coach &&
            v.c.revision === r.revision,
        );
        if (j < 0) return toast("路线有更新，请重新查看");
        startReview(j);
      }),
  );
}
