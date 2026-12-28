// The resume endpoint owns the current exercise and lesson state. Controls send
// explicit lesson actions to /turn without changing the ordinary chat draft.
const studySending = new Set();
// An in-memory route never contains lesson text and is never published to the OS.
let studyActivity = null, studyActivitySeen = null, studyActivityRead = 0;
document.addEventListener("visibilitychange", () => {
  if (document.hidden || !studyActivityOwner(studyActivity)) return;
  if ($(".sheet .studyPanel [data-original].primary") && !studySending.has(studyKey(cid)))
    void openStudySession();
  else void studyReadActivity(studyContext());
});
function studySessionEntry() {
  if (!cid || !s?.plan || (!s.exercise?.criteria?.length && !s.lesson_session)) return "";
  return `<button type="button" class="chatMenuRow" onclick="closeSheet();openStudySession()">${icon("book")}<span>小课续练</span>${icon("next", 16)}</button>`;
}
function studyKey(coach) {
  return "studyRequest:" + JSON.stringify([account.name, coach]);
}
function studyContext() {
  const owner = token, name = account?.name, coach = cid, v = view;
  const owned = () => token === owner && account?.name === name;
  return { coach, key: studyKey(coach), path: "coaches/" + encodeURIComponent(coach),
    owned, current: () => owned() && cid === coach && mapViewCurrent(v) };
}
function studyActivityOwner(item) {
  return item && token && account?.name === item.name && token === item.owner && cid === item.coach;
}
function studyActivityChanged(ctx, state, action) {
  if (!ctx.current() || !Number.isInteger(state?.revision)) return;
  if (state.revision < s.revision ||
      (studyActivityOwner(studyActivitySeen) && state.revision < studyActivitySeen.revision)) return;
  ++studyActivityRead;
  studyActivity = null;
  studyActivitySeen = { owner: token, name: account.name, coach: cid, revision: state.revision,
    server_ms: 0, ended: action === "pause" || action === "stop" };
}
function studyActivityMatches(state, live) {
  const lesson = state?.lesson_session, x = state?.exercise;
  return !!(live && !state.pending && state.revision === live.revision &&
    lesson?.status === "active" && x?.id && lesson.exercise === x.id &&
    lesson.node === x.node && lesson.task && lesson.scope &&
    Number.isInteger(lesson.turns) && live.round === lesson.turns + 1);
}
async function studyReadActivity(ctx, reportMissing = false) {
  const serial = ++studyActivityRead, started = performance.now();
  const current = () => ctx.current() && serial === studyActivityRead;
  try {
    const data = await api(ctx.path + "/live-activity");
    if (!current()) return null;
    const seen = studyActivityOwner(studyActivitySeen) ? studyActivitySeen : null;
    if (data?.version !== 1 || !Number.isInteger(data.revision) ||
        !Number.isSafeInteger(data.server_ms) || !["active", "end"].includes(data.state)) {
      studyActivity = null;
      return null;
    }
    if (seen && data.revision < seen.revision) { studyActivity = null; return null; }
    if (data.state === "end") {
      studyActivitySeen = { owner: token, name: account.name, coach: cid,
        revision: data.revision, server_ms: Math.max(data.server_ms, seen?.server_ms || 0), ended: true };
      studyActivity = null;
      return null;
    }
    if (seen && data.revision === seen.revision && (seen.ended || data.server_ms < seen.server_ms)) {
      studyActivity = null;
      return null;
    }
    if (data.action !== "resume" || !/^[a-f0-9]{32}$/.test(data.activity || "") ||
        !Number.isSafeInteger(data.since_ms) || !Number.isSafeInteger(data.expires_ms) ||
        data.since_ms > data.server_ms || data.expires_ms <= data.server_ms ||
        !Number.isInteger(data.round) || data.round < 1) {
      studyActivity = null;
      return null;
    }
    const previous = studyActivityOwner(studyActivity) && studyActivity.activity === data.activity ? studyActivity : null;
    studyActivitySeen = { owner: token, name: account.name, coach: cid,
      revision: data.revision, server_ms: data.server_ms, ended: false };
    studyActivity = { ...data, owner: token, name: account.name, coach: cid,
      route: previous?.route || launchId(), deadline: started + data.expires_ms - data.server_ms };
    return studyActivity;
  } catch (e) {
    if (current()) studyActivity = null;
    if (current() && reportMissing) throw e;
    return null;
  }
}
// Only an explicit local click may follow this route. Reads never resume a paused lesson.
async function openStudyActivity(route) {
  const selected = studyActivity;
  if (!studyActivityOwner(selected) || selected.route !== route || performance.now() >= selected.deadline) {
    toast("活动已结束，请从小课续练查看原题。");
    return;
  }
  const ctx = studyContext(), panel = studyPanel(ctx, "返回当前练习", "<p role=status>正在核对活动…</p>");
  try {
    const live = await studyReadActivity(ctx, true);
    if (!ctx.current() || !panel?.isConnected) return;
    if (!live || live.route !== route || live.activity !== selected.activity) {
      studyUnavailable(ctx, "活动已变化或结束，请重新读取小课。");
      return;
    }
    const state = await api(ctx.path + "/resume");
    if (!ctx.current() || !panel.isConnected) return;
    if (!studyActivityMatches(state, live)) {
      studyDraw(ctx, state, "活动已变化，请重新选择。");
      return;
    }
    await studyOriginal(ctx, state, live, panel);
  } catch (e) {
    if (ctx.current() && panel.isConnected) studyUnavailable(ctx, undefined, e);
  }
}
function studyPending(ctx) {
  try { return JSON.parse(sessionStorage.getItem(ctx.key) || "null"); }
  catch { return null; }
}
function studySync(ctx, state) {
  if (!ctx.current() || !Array.isArray(state?.history) || state.revision < s.revision) return;
  s = { ...state, mail: s.mail, letter: s.letter };
  if (typeof historyEnsure === "function") historyEnsure();
}
function studyPanel(ctx, title, html) {
  if (!ctx.current()) return null;
  closeSheet();
  sheet(title, `<div class="studyPanel">${html}</div>`);
  return $(".sheet .studyPanel");
}
async function openStudySession() {
  if (!cid || !account || !token) return;
  const ctx = studyContext();
  const panel = studyPanel(ctx, "小课续练", "<p>正在读取原题…</p>");
  try {
    const state = await api(ctx.path + "/resume");
    if (!ctx.current() || !panel?.isConnected) return;
    if (studyPending(ctx)) await studyCheck(ctx);
    else studyDraw(ctx, state);
  } catch (e) {
    if (ctx.current() && panel?.isConnected) studyUnavailable(ctx, undefined, e);
  }
}
function studyUnavailable(ctx, message = "暂时无法读取原题。已有练习和作答仍可保留。", error = null) {
  const missing = error && [403, 404].includes(error.status);
  if (missing) message = "这位私教已无法访问，请返回私教列表。";
  const panel = studyPanel(ctx, "小课续练", `<p role="status">${esc(message)}</p>
    ${missing ? '<button type="button" class="lite" data-list>返回私教列表</button>' :
      '<button type="button" class="lite" data-refresh>重新读取</button>'}`);
  if (!panel) return;
  if (missing) panel.querySelector("[data-list]").onclick = () => { closeSheet(); home().catch(() => toast("暂时无法读取私教列表")); };
  else panel.querySelector("[data-refresh]").onclick = openStudySession;
}
function studyDraw(ctx, state, message = "") {
  const x = state.exercise, lesson = state.lesson_session;
  if (window.lessonNotices?.available) window.lessonNotices.event("panel");
  const active = lesson && ["active", "paused"].includes(lesson.status);
  const canStart = !state.pending && Array.isArray(x?.criteria) && x.criteria.length && !active;
  const labels = { pause: "暂停小课", resume: "继续小课", stop: "结束小课" };
  const status = { active: "进行中", paused: "已暂停", complete: "已完成", stopped: "已结束", stale: "已变化" };
  const panel = studyPanel(ctx, "小课续练", `
    ${message ? `<p role="status">${esc(message)}</p>` : ""}
    ${x?.node ? mapLink(ctx.coach, x.node, state.revision, lesson?.scope ||
      (s.exercise?.id === x.id ? s.scopes?.[x.node] : null)) : ""}
    ${lesson ? `<p>小课 · ${esc(status[lesson.status] || "状态待确认")}</p>` : ""}
    ${active ? `<p><b>本次标准</b> ${esc(lesson.standard || "")}</p>
      <p>${esc(lesson.prompt || x?.prompt || "")}</p>
      <div class="lessonCount">已答 ${Number(lesson.turns) || 0} 步${lesson.hint_level ? ` · 提示 ${Number(lesson.hint_level)} 级` : ""}</div>
      <div class="studyActions">${(lesson.actions || []).filter(a => labels[a]).map(a =>
        `<button type="button" class="${a === "resume" ? "primary" : "lite"}" data-action="${a}">${labels[a]}</button>`).join("")}</div>` : ""}
    ${canStart ? `<p>${esc(x.title || "当前原题")}</p><fieldset><legend>本次练习标准</legend>
      ${x.criteria.map((c, i) => `<label><input type="radio" name="studyCriterion" value="${i}" ${i === 0 ? "checked" : ""}> <span>${esc(c)}</span></label>`).join("")}</fieldset>
      <button type="button" class="primary" data-action="start">开始小课</button>` : ""}
    ${lesson?.status === "stale" ? "<p>原题、路线或依据已变化，请重新选择。</p>" : ""}
    ${!active && !canStart && lesson?.status !== "stale" ? "<p>当前没有可用的小课标准。</p>" : ""}
    <div class="studyActions">${x && !state.pending ? `<button type="button" class="lite" data-original>打开原练习</button>` : ""}
    ${lesson?.status === "active" && window.lessonNotices?.available ? `<button type="button" class="lite" data-notice>通知栏续练</button>` : ""}
    ${x?.case_kind === "rhythm" && !state.pending && typeof beatLab === "function" ? `<button type="button" class="lite" data-beat>用节拍器练习</button>` : ""}
    <button type="button" class="lite" data-refresh>重新读取</button></div>`);
  if (!panel) return;
  panel.querySelectorAll("[data-action]").forEach(b => b.onclick = () => {
    const action = b.dataset.action;
    const criterion = action === "start" ? Number(panel.querySelector("[name=studyCriterion]:checked")?.value) : undefined;
    void studyStartRequest(ctx, state, action, criterion);
  });
  panel.querySelector("[data-refresh]").onclick = openStudySession;
  const original = panel.querySelector("[data-original]");
  const notice = panel.querySelector("[data-notice]");
  if (notice) {
    window.lessonNotices.updateButton();
    notice.onclick = () => window.lessonNotices.toggle(ctx, state, notice);
  }
  if (original) original.onclick = () => studyOriginal(ctx, state);
  const beat = panel.querySelector("[data-beat]");
  if (beat) beat.onclick = async () => {
    if (beat.disabled) return;
    beat.disabled = true;
    try { if (await studyOriginal(ctx, state)) beatLab(); }
    finally { if (beat.isConnected) beat.disabled = false; }
  };
  if (lesson?.status === "active" && original) void studyActivityEntry(ctx, state, panel, original);
}
async function studyActivityEntry(ctx, state, panel, button) {
  const live = await studyReadActivity(ctx);
  if (!ctx.current() || !panel.isConnected || !button.isConnected) return;
  if (!live && studyActivityOwner(studyActivitySeen) && studyActivitySeen.ended &&
      studyActivitySeen.revision === state.revision) {
    const note = document.createElement("p");
    note.setAttribute("role", "status");
    note.textContent = "活动动态已结束，仍可打开原练习。";
    button.closest(".studyActions").before(note);
  }
  if (!studyActivityMatches(state, live)) return;
  button.className = "primary";
  button.onclick = () => openStudyActivity(live.route);
}
async function studyOriginal(ctx, state, live = null, panel = $(".sheet .studyPanel")) {
  try {
    const fresh = await api(ctx.path);
    if (!ctx.current() || !panel?.isConnected) return;
    if (!fresh.exercise || fresh.revision !== state.revision || fresh.exercise.id !== state.exercise?.id ||
        fresh.exercise.node !== state.exercise?.node || (live &&
          (!studyActivityMatches(fresh, live) || !studyActivityOwner(studyActivity) ||
            studyActivity.route !== live.route || performance.now() >= live.deadline))) {
      await openStudySession();
      return;
    }
    const previousView = view++;
    mapResumeBranch(previousView);
    s = fresh;
    closeSheet();
    exercise();
    return true;
  } catch (e) { if (ctx.current() && panel?.isConnected) studyUnavailable(ctx, undefined, e); }
}
async function studyStartRequest(ctx, state, action, criterion) {
  if (!ctx.current() || studySending.has(ctx.key) || studyPending(ctx)) return;
  if (action === "start" && !Number.isInteger(criterion)) return;
  studySending.add(ctx.key);
  const panel = $(".sheet .studyPanel");
  panel?.querySelectorAll("button").forEach(b => b.disabled = true);
  try {
    const fresh = await api(ctx.path + "/resume");
    if (!ctx.current() || !panel?.isConnected) return;
    const oldLesson = state.lesson_session, lesson = fresh.lesson_session;
    const allowed = action === "start" ? !["active", "paused"].includes(lesson?.status) &&
      criterion >= 0 && criterion < (fresh.exercise?.criteria?.length || 0) :
      lesson?.actions?.includes(action) && lesson.exercise === fresh.exercise?.id &&
      lesson.node === fresh.exercise?.node && lesson.task === oldLesson?.task && lesson.scope === oldLesson?.scope;
    if (fresh.revision !== state.revision || fresh.exercise?.id !== state.exercise?.id ||
        fresh.exercise?.node !== state.exercise?.node || fresh.pending || !allowed ||
        lesson?.status !== oldLesson?.status) {
      studyDraw(ctx, fresh, "原题或小课状态已变化，请重新选择。");
      return;
    }
    const payload = { command: "talk", revision: fresh.revision, request_id: launchId(), lesson_action: action };
    if (action === "start") payload.lesson_criterion = criterion;
    const pending = { payload, exercise: fresh.exercise?.id, node: fresh.exercise?.node };
    sessionStorage.setItem(ctx.key, JSON.stringify(pending));
    await studySend(ctx, pending, panel);
  } catch (e) { if (ctx.current() && panel?.isConnected) studyUnavailable(ctx, undefined, e); }
  finally {
    studySending.delete(ctx.key);
    if (panel?.isConnected) panel.querySelectorAll("button").forEach(b => b.disabled = false);
  }
}
async function studySend(ctx, pending, panel) {
  try {
    const changed = await api(ctx.path + "/turn", pending.payload);
    studyActivityChanged(ctx, changed, pending.payload.lesson_action);
    studySync(ctx, changed);
    const fresh = await api(ctx.path + "/resume");
    sessionStorage.removeItem(ctx.key);
    if (ctx.current() && panel?.isConnected) studyDraw(ctx, fresh);
  } catch (e) {
    // A failed response can follow a committed request. Check the same ID first.
    if (e.code === "request_conflict" || (e.status === 409 && e.message === "请求编号冲突")) {
      pending.conflict = true;
      if (ctx.owned()) sessionStorage.setItem(ctx.key, JSON.stringify(pending));
      if (ctx.current() && panel?.isConnected) await studyCheck(ctx, true);
    } else if (e.status && e.status < 500 && e.status !== 409) {
      sessionStorage.removeItem(ctx.key);
      if (ctx.current() && panel?.isConnected) {
        try { studyDraw(ctx, await api(ctx.path + "/resume"), e.message); }
        catch { studyUnavailable(ctx); }
      }
    } else if (ctx.current() && panel?.isConnected) await studyCheck(ctx);
  }
}
async function studyCheck(ctx, conflict = false) {
  const pending = studyPending(ctx);
  if (!pending) return openStudySession();
  conflict = conflict || pending.conflict === true;
  const panel = studyPanel(ctx, "检查小课状态", `<p role="status">正在检查这次操作…</p>
    <div class="studyActions"><button type="button" class="lite" data-check>再次检查</button>
    <button type="button" class="lite" data-close>关闭</button></div>`);
  if (!panel) return;
  panel.querySelector("[data-close]").onclick = closeSheet;
  panel.querySelector("[data-check]").onclick = () => studyCheck(ctx, conflict);
  const status = panel.querySelector("[role=status]");
  try {
    const receipt = await api(ctx.path + "/turns/" + encodeURIComponent(pending.payload.request_id));
    if (!ctx.current() || !panel.isConnected) return;
    if (conflict) {
      const fresh = await api(ctx.path + "/resume");
      if (!ctx.current() || !panel.isConnected) return;
      status.textContent = "请求编号冲突，请重新选择。";
      const reset = document.createElement("button");
      reset.type = "button";
      reset.className = "lite";
      reset.textContent = "重新选择";
      panel.querySelector(".studyActions").prepend(reset);
      reset.onclick = () => { sessionStorage.removeItem(ctx.key); studyDraw(ctx, fresh, "请重新选择。"); };
      return;
    }
    if (receipt.status === "completed") {
      const changed = await api(ctx.path);
      studyActivityChanged(ctx, changed, pending.payload.lesson_action);
      studySync(ctx, changed);
      const fresh = await api(ctx.path + "/resume");
      if (!ctx.current() || !panel.isConnected) return;
      sessionStorage.removeItem(ctx.key);
      studyDraw(ctx, fresh, "已核对这次操作。");
    } else if (receipt.status === "absent") {
      const fresh = await api(ctx.path + "/resume");
      if (!ctx.current() || !panel.isConnected) return;
      status.textContent = "尚未执行。";
      const actions = panel.querySelector(".studyActions");
      const valid = fresh.revision === pending.payload.revision && fresh.exercise?.id === pending.exercise &&
        fresh.exercise?.node === pending.node && !fresh.pending;
      if (valid) {
        const retry = document.createElement("button");
        retry.type = "button";
        retry.className = "primary";
        retry.textContent = "重试这次操作";
        actions.prepend(retry);
        retry.onclick = async () => {
          if (studySending.has(ctx.key)) return;
          studySending.add(ctx.key);
          retry.disabled = true;
          try { await studySend(ctx, pending, panel); } finally { studySending.delete(ctx.key); }
        };
      }
      const reset = document.createElement("button");
      reset.type = "button";
      reset.className = "lite";
      reset.textContent = "重新选择";
      actions.append(reset);
      reset.onclick = () => { sessionStorage.removeItem(ctx.key); studyDraw(ctx, fresh, "请重新选择。"); };
    } else status.textContent = receipt.status === "running" ? "正在处理，请稍后检查。" : "结果尚不明确，请稍后检查。";
  } catch { if (panel.isConnected) status.textContent = "暂时无法检查，请稍后重试。"; }
}
