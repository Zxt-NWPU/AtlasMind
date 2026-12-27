// The native shell owns consent and expiry. Navigation never submits a turn.
window.lessonNotices = (() => {
  const device = window.AtlasDevice;
  const available = typeof device?.lessonState === "function";
  const valid = x => typeof x === "string" && /^[0-9a-f]{32}$/.test(x);
  let pending, active, openingTask, generation = 0;
  function clear() {
    ++generation;
    pending = active = null;
    if (available) device.clearLesson();
    if (available) updateButton();
  }
  function updateButton() {
    const button = document.querySelector("[data-notice]");
    if (button) button.textContent = active?.coach === cid ? "关闭续练通知" : "通知栏续练";
  }
  function snapshot(live, start) {
    if (live?.version !== 1 || live.state !== "active" || live.action !== "resume" ||
        !valid(live.activity) || !Number.isSafeInteger(live.round) || live.round < 1 ||
        !Number.isSafeInteger(live.revision) || !Number.isSafeInteger(live.expires_ms) ||
        !Number.isSafeInteger(live.server_ms)) return 0;
    const ttl = live.expires_ms - live.server_ms;
    return ttl > 900000 ? 0 : Math.max(0, Math.floor(ttl - (performance.now() - start)));
  }
  async function toggle(ctx, state, button) {
    if (!available || !ctx.current()) return;
    if (ctx.coach === active?.coach) { clear(); updateButton(); return; }
    const ticket = ++generation, start = performance.now();
    button.disabled = true;
    try {
      const live = await api(ctx.path + "/live-activity");
      if (ticket !== generation || !ctx.current() || !button.isConnected) return;
      if (!snapshot(live, start) || live.revision !== state.revision) return toast("请重新读取小课");
      pending = { coach: ctx.coach, activity: live.activity, revision: live.revision, ctx, button };
      device.allowLesson(live.activity);
    } catch { if (ctx.current()) toast("暂时无法开启续练通知"); }
    finally { button.disabled = false; }
  }
  async function sync(target, opening = false) {
    if (!target || !token || !account || !available) return;
    const {coach, activity, revision, ctx} = target;
    if (!valid(coach) || !valid(activity) || !account.coaches.some(c => c.id === coach)) return clear();
    const owner = token, v = view, ticket = ++generation, start = performance.now();
    const current = () => owner === token && generation === ticket && (!ctx || ctx.current());
    const path = "coaches/" + coach;
    try {
      const live = await api(path + "/live-activity");
      if (!current()) return;
      const ttl = snapshot(live, start);
      if (!ttl || live.activity !== activity || live.revision < revision || (ctx && live.revision !== revision)) {
        clear();
        if (opening || ctx) toast("小课已变化，请重新打开");
        return;
      }
      if (!device.showLesson(coach, activity, live.round, live.revision, ttl)) {
        clear();
        if (ctx) toast("请在系统设置中允许续练通知");
        return;
      }
      active = { coach, activity, revision: live.revision };
      updateButton();
      if (!opening || busy || v !== view) return;
      if (mapOrigin || mapReturns.length) return toast("请先返回地图来源，再打开续练通知");
      const [resume, fresh] = await Promise.all([api(path + "/resume"), api(path)]);
      if (!current() || busy || v !== view) return;
      if (!snapshot(live, start) || resume.revision !== live.revision || fresh.revision !== live.revision ||
          !fresh.exercise || fresh.pending || resume.lesson_session?.status !== "active" ||
          fresh.exercise.id !== resume.exercise?.id) {
        clear();
        return toast("小课已变化，请重新打开");
      }
      if (cid !== coach && attachment.length) return toast("请先保存当前附件");
      ++view;
      if (cid !== coach || s?.exercise?.id !== fresh.exercise.id) attempt = {};
      stopAudio();
      closeSheet();
      cid = coach;
      quoteId = null;
      s = fresh;
      if (typeof historyStart === "function") historyStart(true);
      chat();
      exercise();
    } catch {
      if (current()) {
        clear();
        if (opening || ctx) toast("暂时无法连接小课");
      }
    } finally { if (current()) updateButton(); }
  }
  function event(kind, id) {
    if (!available || !token || !account) return;
    if (kind === "approved" || kind === "denied" || kind === "cancel") {
      const choice = pending;
      if (!choice || choice.activity !== id) return;
      pending = null;
      if (kind === "cancel" || !choice.ctx.current() || !choice.button.isConnected) return;
      if (kind === "denied") return toast("未开启续练通知");
      return sync(choice);
    }
    let saved;
    try { saved = JSON.parse(device.lessonState()); } catch { return clear(); }
    if (saved?.activity) {
      if (openingTask) return openingTask;
      if (!saved.open) return sync(saved);
      openingTask = sync(saved, true).finally(() => { openingTask = null; });
      return openingTask;
    }
    active = null;
    updateButton();
  }
  function changed(path) {
    if (active && path.startsWith("coaches/" + active.coach + "/")) return sync(active);
  }
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden && !pending) event("resume");
  });
  return { available, clear, toggle, updateButton, changed, event };
})();
