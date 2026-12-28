// openServerLaunch({coach, revision, launch}, {onBack}) opens the exact server
// selection. onBack returns to the caller's list. Warmup and lesson responses
// are lightweight; practice, review and letter return a coach conversation.
const launchOpening = new Set();
function launchKey(task) {
  return "launch:" + JSON.stringify([account.name, task.coach, task.launch]);
}
function launchId() {
  // Older WebViews may have getRandomValues but no randomUUID.
  return Array.from(crypto.getRandomValues(new Uint8Array(16)),
    byte => byte.toString(16).padStart(2, "0")).join("");
}
function launchDraft(task) {
  return "launchDraft:" + JSON.stringify([account.name, task.coach, task.launch.node]);
}
async function openServerLaunch(task, options = {}) {
  if (busy || !task?.coach || !Number.isInteger(task.revision) || !task.launch) return false;
  const key = launchKey(task), owner = token, v = view;
  const opening = JSON.stringify([owner, v]);
  if (launchOpening.has(opening)) return false;
  launchOpening.add(opening);
  try {
    const pending = JSON.parse(sessionStorage.getItem(key) || "null");
    if (pending) {
      launchRecovery(task, options, key, pending, owner, v);
      return false;
    }
    const request = { revision: task.revision, request_id: launchId(), launch: task.launch };
    return await sendServerLaunch(task, options, key, request, owner, v);
  } finally {
    launchOpening.delete(opening);
  }
}
async function sendServerLaunch(task, options, key, request, owner, v) {
  sessionStorage.setItem(key, JSON.stringify(request));
  const current = () => token === owner && view === v;
  try {
    const result = await api("coaches/" + encodeURIComponent(task.coach) + "/launch", request);
    const kind = task.launch.kind;
    const type = result?.response_type || (result?.launch_kind || result?.plan ? "coach" : "action");
    const valid = request.response ? result?.kind === "warmup" && result.record === request.request_id :
      type === "coach" ? ["practice", "review", "letter"].includes(kind) && result?.plan &&
        Array.isArray(result.history) && result.exercise?.node === task.launch.node &&
        (!result.launch_kind || result.launch_kind === kind) :
      type === "action" && result?.kind === kind && (kind === "lesson" ||
        (kind === "resume" && result.exercise) || (kind === "warmup" && typeof result.prompt === "string"));
    if (!valid) throw new Error("练习响应不完整");
    sessionStorage.removeItem(key);
    sessionStorage.removeItem("launchConflict:" + key);
    if (!current()) return false;
    if (request.response) {
      sessionStorage.removeItem(launchDraft(task));
      const refreshed = await api("coaches/" + encodeURIComponent(task.coach)).catch(() => null);
      if (!current()) return false;
      launchReturn(options, refreshed ? "已记录这次试做。" : "已记录，暂时无法刷新记录，请稍后查看。");
    } else {
      if (type === "coach") await launchCoach(task, options, owner, v, true, result);
      else if (type === "action" && result.kind === "warmup")
        launchWarmup(task, options, key, result, owner, v);
      else if (type === "action" && result.kind === "lesson")
        launchLesson(task, options, result);
      else if (type === "action" && result.kind === "resume" && result.exercise)
        await launchCoach(task, options, owner, v, true, null, result.exercise);
    }
    return true;
  } catch (e) {
    if (e.status === 409 && e.code === "launch_stale") {
      sessionStorage.removeItem(key);
      if (current()) {
        await api("coaches/" + encodeURIComponent(task.coach)).catch(() => null);
        if (current()) launchReturn(options, "安排已变化，草稿已保留，请重新选择。");
      }
    } else if (e.status === 409) {
      if (e.code === "request_conflict") sessionStorage.setItem("launchConflict:" + key, "1");
      if (current()) launchRecovery(task, options, key, request, owner, v, e.code, e.prerequisites, e.message);
    } else if (e.status && e.status < 500) {
      sessionStorage.removeItem(key);
      if (current() && e.status === 409) {
        await api("coaches/" + encodeURIComponent(task.coach)).catch(() => null);
        if (current()) launchReturn(options, "安排已变化，请重新选择。 ");
      } else if (current()) toast(e.message);
    } else if (current()) launchRecovery(task, options, key, request, owner, v);
    return false;
  }
}
function launchLesson(task, options, result) {
  closeSheet();
  const lesson = result.lesson;
  sheet("练法 · " + result.minutes + " 分钟", lesson && Array.isArray(lesson.steps) && Array.isArray(lesson.criteria) ? lessonSteps(lesson) :
    "<p>这一步暂无详细练法。</p>");
  const back = $(".sheet .ic");
  if (back && options.onBack) back.onclick = () => launchReturn(options);
}
function launchReturn(options, message) {
  const panel = $(".sheet");
  if (panel) panel.dataset.returning = "1";
  closeSheet();
  if (options.onBack) Promise.resolve(options.onBack()).catch(() => toast("请刷新安排"));
  else growth();
  if (message) toast(message);
}
async function launchCoach(task, options, owner, v, practice, result = null, exerciseView = null) {
  const data = result || await api("coaches/" + encodeURIComponent(task.coach));
  if (token !== owner || view !== v) return;
  if (!result && data.revision !== task.revision) {
    launchReturn(options, "安排已变化，请重新选择。");
    return;
  }
  if (!data.plan || !Array.isArray(data.history) ||
      (practice && data.exercise && data.exercise.node !== task.launch.node)) {
    launchReturn(options, "练习已变化，请刷新安排。");
    return;
  }
  if (exerciseView && data.exercise?.id !== exerciseView.id) {
    launchReturn(options, "原题已变化，请重新选择。");
    return;
  }
  ++view;
  if (cid !== task.coach) {
    quoteId = null;
    attempt = {};
    attachment = [];
  }
  s = exerciseView ? { ...data, exercise: exerciseView } : data;
  cid = task.coach;
  chat();
  const back = $('header [aria-label="返回私教"]');
  if (back && options.onBack) back.onclick = () => launchReturn(options);
  if (practice && s.exercise) {
    exercise();
    const back = $('header [aria-label="返回"]');
    if (back && options.onBack) back.onclick = () => launchReturn(options);
  } else if (!practice && node(task.launch.node)) {
    nodeLesson(task.launch.node);
    const back = $(".sheet .ic");
    if (back && options.onBack) back.onclick = () => launchReturn(options);
  }
}
function launchWarmup(task, options, key, result, owner, v) {
  closeSheet();
  sheet("短热身 · " + result.minutes + " 分钟", `<form class="launchWarmup">
    <p>${esc(result.prompt || "")}</p><label>试做记录<textarea maxlength="1000" required></textarea></label>
    <div><button type="button" class="lite" data-back>返回安排</button><button class="primary">记录试做</button></div></form>`);
  const panel = $(".sheet"), form = panel.querySelector("form"), field = form.querySelector("textarea");
  const draft = launchDraft(task);
  field.value = sessionStorage.getItem(draft) || "";
  field.oninput = () => sessionStorage.setItem(draft, field.value);
  form.querySelector("[data-back]").onclick = () => launchReturn(options);
  form.onsubmit = async e => {
    e.preventDefault();
    if (!field.value.trim() || form.dataset.sending || token !== owner || view !== v) return;
    form.dataset.sending = "1";
    const button = form.querySelector("button.primary");
    button.disabled = true;
    const request = { revision: result.revision, request_id: launchId(), launch: task.launch, response: field.value };
    await sendServerLaunch(task, options, key, request, owner, v);
    delete form.dataset.sending;
    button.disabled = false;
  };
  whenClosed(panel, () => {
    if (!panel.dataset.returning && token === owner && view === v && !$(".sheet")) {
      if (options.onBack && !sessionStorage.getItem(key)) options.onBack();
    }
  });
}
function launchRecovery(task, options, key, request, owner, v, code = "", prerequisites = [], message = "") {
  if (sessionStorage.getItem("launchConflict:" + key)) code = "request_conflict";
  closeSheet();
  sheet("检查练习状态", `<p>连接中断，先检查这次请求的结果。</p>
    <div class="launchRecovery"><button class="primary" data-check>检查结果</button>
    <button class="lite" data-back>返回</button><p role="status"></p></div>`);
  const panel = $(".sheet"), status = panel.querySelector("[role=status]");
  panel.querySelector("[data-back]").onclick = () => launchReturn(options);
  const button = panel.querySelector("[data-check]");
  const check = async () => {
    if (button.disabled) return;
    button.disabled = true;
    panel.querySelector("[data-retry]")?.remove();
    try {
      const receipt = await api("coaches/" + encodeURIComponent(task.coach) + "/turns/" + request.request_id);
      if (!panel.isConnected || token !== owner || view !== v) return;
      status.textContent = {completed:"已完成", running:"正在处理，请稍后检查", unknown:"结果尚不明确，请稍后检查", absent:"尚未执行，可以手动重试"}[receipt.status] || "状态未知";
      if (code === "request_conflict") {
        sessionStorage.removeItem(key);
        sessionStorage.removeItem("launchConflict:" + key);
        status.textContent = "请求编号冲突，请返回刷新后重新选择。";
        return;
      }
      if (receipt.status === "completed") {
        const fresh = await api("coaches/" + encodeURIComponent(task.coach));
        if (!panel.isConnected || token !== owner || view !== v) return;
        sessionStorage.removeItem(key);
        if (request.response) sessionStorage.removeItem(launchDraft(task));
        if (request.response) launchReturn(options, "已记录这次试做。");
        else if (["practice", "review", "letter"].includes(task.launch.kind) && fresh.exercise?.node === task.launch.node)
          await launchCoach(task, options, owner, v, true, fresh);
        else launchReturn(options, "操作已完成，请重新查看当前安排。");
      } else if (receipt.status === "absent" && !panel.querySelector("[data-retry]")) {
        const fresh = await api("coaches/" + encodeURIComponent(task.coach));
        if (!panel.isConnected || token !== owner || view !== v) return;
        if (code === "prerequisites_required") {
          sessionStorage.removeItem(key);
          status.textContent = message || "请先完成必要练习。";
          if (typeof mapPrerequisiteLink === "function")
            status.insertAdjacentHTML("beforeend", (prerequisites || []).filter(k => fresh.scopes?.[k])
              .map(k => mapPrerequisiteLink(task.coach, k, fresh.revision)).join(""));
          return;
        }
        if (fresh.revision !== request.revision) {
          sessionStorage.removeItem(key);
          status.textContent = "安排已变化，请返回后重新选择。";
          return;
        }
        const retry = document.createElement("button");
        retry.textContent = "重试这次请求";
        retry.dataset.retry = "1";
        status.append(retry);
        retry.onclick = async () => {
          retry.disabled = true;
          await sendServerLaunch(task, options, key, request, owner, v);
        };
      }
    } catch { status.textContent = "暂时无法检查，请稍后重试。"; }
    finally { button.disabled = false; }
  };
  button.onclick = check;
  void check();
}
