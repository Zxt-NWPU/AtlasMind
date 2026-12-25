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
  const current = active ? { ...s.letter, ...letter } : letter;
  const legacy = active && letter.replyable === undefined && letter.answerable === undefined;
  const answer = active && (current.answerable === true || (legacy && !current.launch && !!current.question));
  const reply = active && current.replyable === true;
  const launch = active && current.launch && current.launch.letter_id === letter.id;
  const start = launch && current.launch.kind !== "letter" && reply;
  const oldStart = (legacy || reply) && !current.launch && !current.question && current.node &&
    (current.node === s.current || (current.review && s.done.includes(current.node)));
  const main = answer ? "回答这道题" : start || oldStart
    ? (current.launch?.kind === "resume" ? "接着练" : current.warmup ? "开始热身" : current.review ? "开始复习" : "开始练习")
    : reply ? "回复此来信" : "";
  const map = current.node && current.scope
    ? mapLink(cid, current.node, null, current.scope)
    : current.node ? `<button type="button" data-node="${esc(current.node)}" onclick="openLetterMap(this)">查看当前节点</button>` : "";
  return `<article class="letter" data-letter="${esc(letter.id)}"><time>${new Date(letter.at * 1000).toLocaleString("zh-CN", { month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit", timeZone: "Asia/Shanghai" })}</time>${chatMessage(`<div>${esc(letter.text)}</div>
    ${main ? `<button type="button" class="letterMain" data-id="${esc(letter.id)}" onclick="${main === "回复此来信" ? "replyLetter" : "beginLetter"}(this.dataset.id)">${main} ${icon("next", 16)}</button>` : ""}
    ${map || (reply && main !== "回复此来信") || (active && current.quiet) ? `<details class="letterMore"><summary>更多</summary>
      ${reply && main !== "回复此来信" ? `<button type="button" data-id="${esc(letter.id)}" onclick="replyLetter(this.dataset.id)">回复此来信</button>` : ""}
      ${map}${active && current.quiet ? '<button type="button" onclick="editRoutine()">调整来信时间</button>' : ""}</details>` : ""}` )}</article>`;
}
function threadBody() {
  const mail = [...(s.mail || [])];
  if (s.letter && !mail.some(l => l.id === s.letter.id)) mail.push(s.letter);
  const rows = typeof historyVisibleRows === "function" ? historyVisibleRows() :
    s.history.map((r, i) => ({ r, i }));
  let body = s.history.length ? "" : welcomeCoach();
  if (rows.length && rows[0].i > 0) {
    const first = rows[0].r.at;
    if (first) while (mail.length && mail[0].at < first) mail.shift();
  }
  if (typeof historyControl === "function") body += historyControl();
  rows.forEach(({ r, i }) => {
    while (mail.length && mail[0].at <= r.at) body += mailbox(mail.shift());
    body += lesson(r, i, true);
  });
  return body + mail.map(mailbox).join("") + '<span hidden data-thread-end></span>';
}
function letterPosition(fallback = s) {
  const top = $(".chat")?.scrollTop || 0, coach = cid, state = s;
  const files = attachment, draft = attempt, quote = quoteId;
  let returned = false;
  return async () => {
    if (returned) return;
    returned = true;
    const v = view;
    const fresh = await api("coaches/" + coach).catch(() => {
      toast("状态读取失败，请刷新私教");
      return fallback;
    });
    if (view !== v) return;
    cid = coach; s = fresh; attachment = files; quoteId = quote;
    attempt = fresh.exercise?.id === state.exercise?.id ? draft : {};
    view++;
    chat();
    if ($(".chat")) $(".chat").scrollTop = top;
  };
}
async function openMailLaunch(task, back) {
  if (typeof openServerLaunch !== "function") return toast("启动入口尚未就绪，请稍后重试");
  const v = view;
  const result = await openServerLaunch(task, { onBack: back });
  if (result && view !== v) {
    const control = $(".sheet .ic") || $('header [aria-label="返回"]') ||
      $('header [aria-label="返回私教"]');
    if (control) control.addEventListener("click", e => {
      e.preventDefault(); e.stopImmediatePropagation(); back();
    }, { capture: true, once: true });
  }
  return result;
}
async function beginLetter(id) {
  const l = s.letter, row = s.mail?.find(x => x.id === id);
  if (!l || l.id !== id || busy) return;
  const legacy = row?.replyable === undefined && row?.answerable === undefined;
  if (row?.answerable === true || (legacy && l.question)) {
    if (s.exercise) return toast("请先完成当前练习");
    if (l.launch && l.launch.kind !== "letter") return toast("来信已更新，请刷新");
    if (!legacy && l.launch && typeof openServerLaunch === "function")
      return await openMailLaunch({ coach: cid, revision: s.revision, launch: l.launch }, letterPosition());
    if (!l.launch && (l.question || row?.question))
      return act("interview", "", null, null, false, { letter: id });
    return toast("启动入口尚未就绪，请稍后重试");
  }
  if (row?.replyable === true && l.launch && l.launch.kind !== "letter") {
    if (s.exercise && l.launch.kind !== "resume" && l.launch.kind !== "warmup")
      return toast("请先完成当前练习");
    if (typeof openServerLaunch !== "function") return toast("启动入口尚未就绪，请稍后重试");
    return await openMailLaunch({ coach: cid, revision: s.revision, launch: l.launch }, letterPosition());
  }
  if (row?.replyable === true && !l.launch) {
    if (s.exercise) return toast("请先完成当前练习");
    if (l.warmup) return act("talk", `我有${l.minutes}分钟，用「${l.title}」带我做一个短练习。`, l.review ? l.node : null);
    if (l.review && s.done.includes(l.node)) return act("talk", `换个场景，带我复习「${l.title}」。`, l.node);
    if (l.node === s.current) return startLive(false);
  }
  if (legacy && !l.launch && !l.question && !s.exercise) {
    if (l.warmup && l.node === s.current)
      return act("talk", `我有${l.minutes}分钟，用「${l.title}」带我做一个短练习。`);
    if (l.review && s.done.includes(l.node))
      return act("talk", `换个场景，带我复习「${l.title}」。`, l.node);
    if (l.node === s.current) return startLive(false);
  }
  if (row?.replyable === true) return replyLetter(id);
}
async function openLetterMap(button) {
  if (busy) return;
  const coach = cid, key = button.dataset.node, v = view;
  button.disabled = true;
  try {
    const fresh = await api("coaches/" + coach);
    if (!button.isConnected || cid !== coach || view !== v) return;
    if (!fresh.scopes?.[key] || !fresh.plan?.nodes.some(n => n.id === key)) {
      button.nextElementSibling?.classList.contains("mapRecovery") && button.nextElementSibling.remove();
      const recovery = document.createElement("div");
      recovery.className = "mapRecovery";
      recovery.setAttribute("role", "status");
      recovery.innerHTML = `<p>原节点已失效。</p>${fresh.plan?.nodes.length
        ? '<button type="button">查看当前地图</button>' : ""}<button type="button">关闭提示</button>`;
      button.after(recovery);
      const controls = recovery.querySelectorAll("button");
      if (controls.length > 1) controls[0].onclick = () => {
        recovery.remove(); mountMap(fresh, coach, fresh.current || fresh.route.at(-1));
      };
      controls[controls.length - 1].onclick = () => recovery.remove();
      return;
    }
    mountMap(fresh, coach, key);
  } catch { toast("无法读取节点，请重试"); }
  finally { button.disabled = false; }
}
const letterDrafts = new Map();
function replyLetter(id) {
  if (busy || !s.mail?.some(r => r.id === id && r.replyable === true) || s.letter?.id !== id) return;
  const coach = cid, key = coach + "/" + id;
  closeSheet();
  sheet("回复此来信", `<form class="letterReply"><textarea maxlength="8000" aria-label="来信回复" placeholder="写下回复"></textarea>
    <button class="primary">发送回复</button></form>`);
  const form = $(".letterReply"), field = form.querySelector("textarea");
  field.value = letterDrafts.get(key) || "";
  field.oninput = () => letterDrafts.set(key, field.value);
  form.onsubmit = async e => {
    e.preventDefault();
    if (busy || !field.value.trim()) return;
    const text = field.value, v = view;
    busy = true;
    form.querySelector("button").disabled = true;
    try {
      const result = await api("coaches/" + coach + "/turn", {
        command: "talk", text, request_id: crypto.randomUUID().replaceAll("-", ""),
        revision: s.revision, reply_letter_id: id, search: false,
      });
      letterDrafts.delete(key);
      if (cid !== coach || view !== v) return;
      closeSheet();
      const back = letterPosition(result);
      await back();
    } catch (err) {
      if (cid === coach && view === v) {
        if (err.status === 409 || /更新|失效|变化/.test(err.message)) {
          closeSheet();
          await refreshLetterState(coach);
        }
        toast(err.message);
      }
    } finally { busy = false; if (form.isConnected) form.querySelector("button").disabled = false; }
  };
  field.focus();
}
async function refreshLetterState(coach) {
  const v = view;
  try {
    const fresh = await api("coaches/" + coach);
    if (cid !== coach || v !== view) return;
    s = fresh;
    const top = $(".chat")?.scrollTop || 0;
    chat();
    if ($(".chat")) $(".chat").scrollTop = top;
  } catch { toast("状态读取失败，请刷新私教"); }
}
const loadedLetterHistory = new WeakSet();
async function loadLetterHistory() {
  const state = s, coach = cid, v = view, main = $(".chat");
  if (!state || !coach || !main || loadedLetterHistory.has(state)) return;
  loadedLetterHistory.add(state);
  try {
    const rows = await api("coaches/" + coach + "/letters");
    if (s !== state || cid !== coach || view !== v || !main.isConnected) {
      loadedLetterHistory.delete(state);
      return;
    }
    if (!Array.isArray(rows)) throw new Error("来信记录不可用");
    if (!rows.length && !main.querySelector(".letter")) return;
    const end = main.querySelector("[data-thread-end]");
    if (!end) return;
    const top = main.scrollTop, atBottom = main.scrollHeight - top - main.clientHeight < 32;
    const anchor = [...main.querySelectorAll("[data-message-index]")].find(el =>
      el.getBoundingClientRect().bottom >= main.getBoundingClientRect().top);
    const index = anchor?.dataset.messageIndex, offset = anchor?.getBoundingClientRect().top;
    const expanded = new Set([...main.querySelectorAll(".letterMore[open]")]
      .map(el => el.closest(".letter").dataset.letter));
    state.mail = [...rows].sort((a, b) => a.at - b.at);
    const range = document.createRange();
    range.setStart(main, 0);
    range.setEndAfter(end);
    range.deleteContents();
    const fragment = range.createContextualFragment(threadBody());
    range.insertNode(fragment);
    main.querySelectorAll(".letter").forEach(el => {
      if (expanded.has(el.dataset.letter)) el.querySelector(".letterMore")?.setAttribute("open", "");
    });
    if (atBottom) main.scrollTop = main.scrollHeight;
    else {
      const next = index === undefined ? null : main.querySelector(`[data-message-index="${index}"]`);
      main.scrollTop = next ? main.scrollTop + next.getBoundingClientRect().top - offset : top;
    }
  } catch { loadedLetterHistory.delete(state); }
}
async function readLetter() {
  if ($(".chat")) loadLetterHistory();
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
        loadedLetterHistory.delete(s);
        const end = $(".chat [data-thread-end]");
        if (end) end.insertAdjacentHTML("beforebegin", mailbox(s.letter));
        bottom();
        loadLetterHistory();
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
          `<div class="mapReviewRow"><div class="reviewName">${portraitOf(account.coaches.find((c) => c.id === r.coach) || {}, 36)}<strong>${esc(r.focus || r.title)}</strong></div>
            ${r.days <= 0 && r.launch ? `<button class="lite" data-due="${i}">开始复习</button>` : ""}
            ${mapLink(r.coach, r.node, r.revision, r.scope)}</div>`
        );
      })
      .join("") || "<p>这周还没有待复习的内容</p>",
  );
  document.querySelectorAll("[data-due]").forEach(
    (button) =>
      (button.onclick = () => {
        const r = items[Number(button.dataset.due)];
        if (r.days > 0) return;
        if (r.launch) return weekLaunch(r);
        const j = reviewItems().findIndex(v => v.node === r.node &&
          v.c.id === r.coach && v.c.revision === r.revision);
        if (j < 0) return toast("路线有更新，请重新查看");
        startReview(j);
      }),
  );
}
async function weekLaunch(row) {
  if (busy || typeof openServerLaunch !== "function")
    return toast("启动入口尚未就绪，请稍后重试");
  const source = { cid, state: s, attempt, attachment, quote: quoteId };
  const dom = document.createDocumentFragment();
  const scroll = [...app.querySelectorAll("*")].filter(el => el.scrollTop)
    .map(el => [el, el.scrollTop]);
  while (app.firstChild) dom.append(app.firstChild);
  let returned = false;
  const back = async () => {
    if (returned) return;
    returned = true;
    app.replaceChildren(dom);
    cid = source.cid; s = source.state; attempt = source.attempt;
    attachment = source.attachment; quoteId = source.quote; view++;
    for (const [el, top] of scroll) el.scrollTop = top;
    if (cid === row.coach) {
      try {
        const fresh = await api("coaches/" + cid);
        if (cid === source.cid && fresh.revision !== s.revision && $(".chat")) {
          const top = $(".chat").scrollTop;
          s = fresh; chat(); $(".chat").scrollTop = top;
        }
      } catch {}
    }
    await weekPlan();
  };
  try {
    await openMailLaunch({ coach: row.coach, revision: row.revision, launch: row.launch }, back);
    if (!app.firstChild) await back();
  } catch (e) {
    await back();
    toast(e.message || "安排已变化，请重新查看");
  }
}
