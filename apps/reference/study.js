// The resume endpoint owns the current exercise and lesson state. Controls send
// explicit lesson actions to /turn without changing the ordinary chat draft.
const studySending = new Set();
function studySessionEntry() {
  if (!cid || !s?.plan || (!s.exercise?.criteria?.length && !s.lesson_session)) return "";
  return `<button type="button" class="chatMenuRow" onclick="closeSheet();openStudySession()">${icon("book")}<span>小课续练</span>${icon("next", 16)}</button>`;
}
function studyKey(coach) {
  return "studyRequest:" + JSON.stringify([account.name, coach]);
}
function studyContext() {
  const owner = token, coach = cid, v = view;
  return { coach, key: studyKey(coach), path: "coaches/" + encodeURIComponent(coach),
    current: () => token === owner && cid === coach && view === v };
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
  } catch {
    if (ctx.current() && panel?.isConnected) studyUnavailable(ctx);
  }
}
function studyUnavailable(ctx) {
  const panel = studyPanel(ctx, "小课续练", `<p>暂时无法读取原题。已有练习和作答仍可保留。</p>
    <button type="button" class="lite" data-refresh>重新读取</button>`);
  if (panel) panel.querySelector("[data-refresh]").onclick = openStudySession;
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
    ${lesson ? `<p>小课 · ${esc(status[lesson.status] || "状态待确认")}</p>` : ""}
    ${active ? `<p><b>本次标准</b> ${esc(lesson.standard || "")}</p>
      <p>${esc(lesson.prompt || x?.prompt || "")}</p>
      <small>已答 ${Number(lesson.turns) || 0} 步${lesson.hint_level ? ` · 提示 ${Number(lesson.hint_level)} 级` : ""}</small>
      <div class="studyActions">${(lesson.actions || []).filter(a => labels[a]).map(a =>
        `<button type="button" class="${a === "resume" ? "primary" : "lite"}" data-action="${a}">${labels[a]}</button>`).join("")}</div>` : ""}
    ${canStart ? `<p>${esc(x.title || "当前原题")}</p><fieldset><legend>选择这次只练的一项标准</legend>
      ${x.criteria.map((c, i) => `<label><input type="radio" name="studyCriterion" value="${i}" ${i === 0 ? "checked" : ""}> <span>${esc(c)}</span></label>`).join("")}</fieldset>
      <button type="button" class="primary" data-action="start">开始小课</button>` : ""}
    ${lesson?.status === "stale" ? "<p>原题、路线或依据已变化，请重新选择。</p>" : ""}
    ${!active && !canStart && lesson?.status !== "stale" ? "<p>当前没有可用的小课标准。</p>" : ""}
    <div class="studyActions">${x && !state.pending ? `<button type="button" class="lite" data-original>打开原练习</button>` : ""}
    ${lesson?.status === "active" && window.lessonNotices?.available ? `<button type="button" class="lite" data-notice>通知栏续练</button>` : ""}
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
}
async function studyOriginal(ctx, state) {
  const panel = $(".sheet .studyPanel");
  try {
    const fresh = await api(ctx.path);
    if (!ctx.current() || !panel?.isConnected) return;
    if (!fresh.exercise || fresh.exercise.id !== state.exercise?.id) {
      await openStudySession();
      return;
    }
    ++view;
    s = fresh;
    closeSheet();
    exercise();
  } catch { if (ctx.current()) toast("暂时无法打开原练习"); }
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
    if (fresh.revision !== state.revision || fresh.exercise?.id !== state.exercise?.id ||
        fresh.pending || fresh.lesson_session?.status !== state.lesson_session?.status) {
      studyDraw(ctx, fresh, "原题或小课状态已变化，请重新选择。");
      return;
    }
    const payload = { command: "talk", revision: fresh.revision, request_id: launchId(), lesson_action: action };
    if (action === "start") payload.lesson_criterion = criterion;
    const pending = { payload, exercise: fresh.exercise?.id, node: fresh.exercise?.node };
    sessionStorage.setItem(ctx.key, JSON.stringify(pending));
    await studySend(ctx, pending, panel);
  } catch { if (ctx.current()) studyUnavailable(ctx); }
  finally {
    studySending.delete(ctx.key);
    if (panel?.isConnected) panel.querySelectorAll("button").forEach(b => b.disabled = false);
  }
}
async function studySend(ctx, pending, panel) {
  try {
    const changed = await api(ctx.path + "/turn", pending.payload);
    studySync(ctx, changed);
    const fresh = await api(ctx.path + "/resume");
    sessionStorage.removeItem(ctx.key);
    if (ctx.current() && panel?.isConnected) studyDraw(ctx, fresh);
  } catch (e) {
    // A failed response can follow a committed request. Check the same ID first.
    if (e.code === "request_conflict") {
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
      sessionStorage.removeItem(ctx.key);
      status.textContent = "请求编号冲突，请关闭后重新选择。";
      return;
    }
    if (receipt.status === "completed") {
      const changed = await api(ctx.path);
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
