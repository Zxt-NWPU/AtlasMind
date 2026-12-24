// openServerLaunch({coach, revision, launch}, {onBack}) opens the exact server
// selection. onBack returns to the caller's list. Warmup and lesson responses
// are lightweight; practice, review and letter return a coach conversation.
const launchOpening = new Set();
function launchKey(task) {
  return "launch:" + JSON.stringify([account.name, task.coach, task.launch]);
}
function launchId() {
  return crypto.randomUUID().replaceAll("-", "");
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
    sessionStorage.removeItem(key);
    if (!current()) return false;
    if (request.response) {
      sessionStorage.removeItem(launchDraft(task));
      await api("coaches/" + encodeURIComponent(task.coach)).catch(() => null);
      if (!current()) return false;
      launchReturn(options, "已记录这次试做。");
    } else if (result.kind === "warmup") {
      launchWarmup(task, options, key, result, owner, v);
    } else if (result.kind === "lesson" || result.kind === "resume") {
      await launchCoach(task, options, owner, v, result.kind === "resume");
    } else {
      await launchCoach(task, options, owner, v, true, result);
    }
    return true;
  } catch (e) {
    if (e.status === 409 && e.message === "请先读取原请求状态") {
      if (current()) launchRecovery(task, options, key, request, owner, v);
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
function launchReturn(options, message) {
  closeSheet();
  if (options.onBack) Promise.resolve(options.onBack()).catch(() => toast("请刷新安排"));
  else growth();
  if (message) toast(message);
}
async function launchCoach(task, options, owner, v, practice, result = null) {
  const data = result || await api("coaches/" + encodeURIComponent(task.coach));
  if (token !== owner || view !== v) return;
  if (!result && data.revision !== task.revision) {
    launchReturn(options, "安排已变化，请重新选择。");
    return;
  }
  if (!data.plan || !Array.isArray(data.history)) return toast("练习已变化，请刷新安排");
  ++view;
  s = data;
  cid = task.coach;
  quoteId = null;
  attempt = {};
  attachment = [];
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
    if (token === owner && view === v && !$(".sheet")) {
      if (options.onBack && !sessionStorage.getItem(key)) options.onBack();
    }
  });
}
function launchRecovery(task, options, key, request, owner, v) {
  closeSheet();
  sheet("检查练习状态", `<p>连接中断，先检查这次请求的结果。</p>
    <div class="launchRecovery"><button class="primary" data-check>检查结果</button>
    <button class="lite" data-back>返回</button><p role="status"></p></div>`);
  const panel = $(".sheet"), status = panel.querySelector("[role=status]");
  panel.querySelector("[data-back]").onclick = () => launchReturn(options);
  panel.querySelector("[data-check]").onclick = async e => {
    const button = e.currentTarget;
    button.disabled = true;
    try {
      const receipt = await api("coaches/" + encodeURIComponent(task.coach) + "/turns/" + request.request_id);
      if (!panel.isConnected || token !== owner || view !== v) return;
      status.textContent = {completed:"已完成", running:"正在处理，请稍后检查", unknown:"结果尚不明确，请稍后检查", absent:"尚未执行，可以手动重试"}[receipt.status] || "状态未知";
      if (receipt.status === "completed") {
        const fresh = await api("coaches/" + encodeURIComponent(task.coach));
        if (!panel.isConnected || token !== owner || view !== v) return;
        if (!fresh.history?.some(row => row.id === request.request_id)) {
          status.textContent = "记录已变化，请稍后检查。";
          return;
        }
        sessionStorage.removeItem(key);
        if (request.response) sessionStorage.removeItem(launchDraft(task));
        if (request.response) launchReturn(options, "已记录这次试做。");
        else await launchCoach(task, options, owner, v, true, fresh);
      } else if (receipt.status === "absent" && !panel.querySelector("[data-retry]")) {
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
}
