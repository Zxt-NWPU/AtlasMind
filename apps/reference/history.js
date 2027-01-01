/* The full coach history remains available to older screens. Only the chat
   viewport is paged. IDs, never page positions, identify turns. */
let chatHistory = null;
function historyOwner() { return JSON.stringify([account?.name, cid]); }
function historyIndex(id) { return s?.history?.findIndex(r => r.id === id) ?? -1; }
function historyStart(reset = false) {
  if (!cid || !s?.history) return;
  if (reset) chatHistory = null;
  const key = historyOwner();
  if (chatHistory?.key === key) return historyEnsure();
  const rows = s.history;
  chatHistory = { key, ids: new Set(rows.slice(-20).map(r => r.id)),
    before: Math.max(0, rows.length - 20) || null, last: rows.at(-1)?.id,
    started: false, initializing: false, loading: false, legacy: false };
  historyEnsure();
}
function historyEnsure() {
  const h = chatHistory;
  if (!h || h.key !== historyOwner() || !s?.history) return;
  const rows = s.history;
  if (rows.at(-1)?.id !== h.last) {
    const i = rows.findIndex(r => r.id === h.last);
    if (i >= 0) rows.slice(i + 1).forEach(r => (h.returnPage ? h.returnPage.ids : h.ids).add(r.id));
    else {
      h.ids = new Set(rows.slice(-20).map(r => r.id));
      h.before = Math.max(0, rows.length - 20) || null;
    }
    h.last = rows.at(-1)?.id;
  }
  if (!h.started) {
    h.started = true;
    h.resumeRequested = s.revision;
    historyFirstPage(h, cid, token);
  } else if (h.resumeRequested !== s.revision) {
    h.resumeRequested = s.revision;
    historyResume(h, cid, token);
  }
}
function historyCurrent(h, coach, owner) {
  return chatHistory === h && cid === coach && token === owner && h.key === historyOwner();
}
async function historyFirstPage(h, coach, owner) {
  h.initializing = true;
  historyUpdateControl();
  const base = "coaches/" + encodeURIComponent(coach);
  const [resume, page] = await Promise.allSettled([
    api(base + "/resume"), api(base + "/history?limit=20")
  ]);
  if (!historyCurrent(h, coach, owner)) return;
  if (resume.status === "fulfilled") {
    if (!h.resume || resume.value.revision >= h.resume.revision) h.resume = resume.value;
    historyUpdateProjects();
    if (resume.value.revision > s.revision && !busy) await historyRefresh(h, coach, owner);
    if (!historyCurrent(h, coach, owner)) return;
  }
  if (page.status === "fulfilled" && Array.isArray(page.value.items)) {
    const data = page.value;
    if (data.revision > s.revision) await historyRefresh(h, coach, owner);
    if (!historyCurrent(h, coach, owner)) return;
    if (!h.restoredWindow) data.items.forEach(r => { if (historyIndex(r.id) >= 0) h.ids.add(r.id); });
    if (!h.restoredWindow) h.before = data.before ?? null;
  } else {
    h.legacy = true;
  }
  h.ready = true;
  h.initializing = false;
  historyUpdateControl();
}
async function historyResume(h, coach, owner) {
  try {
    const data = await api("coaches/" + encodeURIComponent(coach) + "/resume");
    if (!historyCurrent(h, coach, owner) || data.revision < s.revision) return;
    h.resume = data;
    historyUpdateProjects();
  } catch {}
}
function historyProjectPending() {
  const items = chatHistory?.resume?.project_pending;
  const entries = Array.isArray(items) && chatHistory.key === historyOwner() &&
    typeof projectPendingEntry === "function" && typeof openProjectPending === "function"
    ? items.filter(item => item.coach === cid).map(item => projectPendingEntry(item)).join("") : "";
  return '<div class="historyProjectPending">' + entries + '</div>';
}
function historyUpdateProjects() {
  const el = $(".historyProjectPending");
  if (!el) return;
  const tmp = document.createElement("div");
  tmp.innerHTML = historyProjectPending();
  el.replaceWith(tmp.firstElementChild);
}
function historyVisit(id) {
  if (!historyReveal(id)) return toast("原消息已不可用");
  closeSheet();
  chat();
  const i = historyIndex(id);
  const el = $(".conversation")?.querySelector('.response[data-message-index="' + i + '"]');
  if (el) { (el.closest(".chatMessage") || el).scrollIntoView({ block: "center" }); el.classList.add("litReply"); }
}
// Load the page containing a quoted turn before changing the visible window.
// A failed read leaves the reader and composer exactly where they were.
async function historyLocate(id) {
  const h = chatHistory, coach = cid, owner = token, v = view;
  if (!h || !historyCurrent(h, coach, owner)) return;
  const index = historyIndex(id);
  if (index < 0) return toast("原消息已不可用");
  if (h.ids.has(id)) {
    if (!h.returnPage) h.returnPage = { ids: new Set(h.ids), before: h.before, anchor: historyAnchor() };
    return historyVisit(id);
  }
  if (h.locating) return;
  h.locating = true;
  try {
    if (!h.legacy) {
      const page = await api("coaches/" + encodeURIComponent(coach) + "/history?limit=20&before=" + (index + 1));
      if (!historyCurrent(h, coach, owner) || v !== view) return;
      if (!Array.isArray(page.items) || !page.items.some(r => r.id === id))
        throw new Error("原消息已变化，请刷新后重试");
      if (page.revision > s.revision && !await historyRefresh(h, coach, owner))
        throw new Error("无法核对原消息");
    }
    if (!historyCurrent(h, coach, owner) || v !== view) return;
    historyVisit(id);
  } catch (e) {
    if (historyCurrent(h, coach, owner) && v === view) toast(e.message || "读取原消息失败，请重试");
  } finally { h.locating = false; }
}
function historyRestoreWindow(state) {
  const h = chatHistory;
  if (!h || !Array.isArray(state?.ids)) return;
  // Saved sets may be in reverse page order. Use the server's chronology to
  // merge newer turns without moving a reader away from a quoted message.
  const rows = s.history;
  const known = new Set(rows.map(r => r.id));
  const valid = list => new Set(list.filter(id => known.has(id)));
  const ids = valid(state.ids);
  if (!ids.size) return;
  const saved = state.returnPage;
  const back = Array.isArray(saved?.ids) ? valid(saved.ids) : null;
  if (saved && !back?.size) return;
  const latest = back || ids;
  const last = rows.findLastIndex(row => latest.has(row.id));
  for (let i = last + 1; i < rows.length; ++i) latest.add(rows[i].id);
  h.ids = ids; h.before = state.before; h.restoredWindow = true;
  if (back) h.returnPage = { ...saved, ids: back };
}
function historyReturnWindow() {
  const h = chatHistory, saved = h?.returnPage;
  if (!saved) return;
  h.ids = saved.ids; h.before = saved.before; h.returnPage = null; h.restoredWindow = true;
  chat();
  historyRestoreAnchor(saved.anchor);
}
async function historyRefresh(h, coach, owner) {
  try {
    const fresh = await api("coaches/" + encodeURIComponent(coach));
    if (!historyCurrent(h, coach, owner) || fresh.revision < s.revision) return false;
    s = fresh;
    historyEnsure();
    return true;
  } catch { return false; }
}
function historyVisibleRows() {
  if (!chatHistory || chatHistory.key !== historyOwner()) return (s?.history || []).map((r,i) => ({r,i}));
  return s.history.flatMap((r,i) => chatHistory.ids.has(r.id) ? [{r,i}] : []);
}
function historyReveal(id) {
  const i = historyIndex(id);
  if (i < 0) return false;
  historyStart();
  const h = chatHistory;
  if (!h) return false;
  const first = s.history.findIndex(r => h.ids.has(r.id));
  if (first < 0 || i < first) {
    if (!h.returnPage) h.returnPage = { ids: new Set(h.ids), before: h.before, anchor: historyAnchor() };
    const end = Math.min(s.history.length, i + 1), start = Math.max(0, end - 20);
    h.ids = new Set(s.history.slice(start, end).map(r => r.id));
    h.before = start || null; h.restoredWindow = true;
  } else h.ids.add(id);
  return true;
}
function historyControl() {
  const h = chatHistory;
  return '<div class="historyControl" ' + (!h?.before ? 'hidden' : '') +
    '><button type="button" onclick="historyLoadOlder()">加载更早记录</button><span role="status"></span></div>' +
    (h?.returnPage ? '<div class="historyControl"><button type="button" onclick="historyReturnWindow()">返回刚才位置</button></div>' : '') +
    (historyPending().length ? '<div class="historyPending"><button type="button" onclick="historyOpenPending()">检查未完成请求</button></div>' : '');
}
function historyUpdateControl() {
  const el = $(".historyControl");
  if (el && chatHistory) {
    el.hidden = !chatHistory.before;
    el.querySelector("button").disabled = !!chatHistory.loading || !!chatHistory.initializing;
  }
}
function historyAnchor() {
  const main = $(".conversation");
  if (!main) return null;
  const bounds = main.getBoundingClientRect();
  const row = [...main.querySelectorAll("[data-message-index]")]
    .find(el => (el.closest(".chatMessage") || el).getBoundingClientRect().bottom > bounds.top);
  const id = row && s.history[Number(row.dataset.messageIndex)]?.id;
  const target = row?.closest(".chatMessage") || row;
  return { id, kind: target?.classList.contains("fromLearner") ? "learner" : "coach",
    offset: target ? target.getBoundingClientRect().top - bounds.top : 0, top: main.scrollTop };
}
function historyRestoreAnchor(anchor) {
  const main = $(".conversation");
  if (!main || !anchor) return;
  const i = historyIndex(anchor.id);
  const selector = anchor.kind === "coach" ? "article.response" :
    anchor.kind === "learner" ? ".fromLearner" : "";
  const found = i >= 0 && main.querySelector(selector + '[data-message-index="' + i + '"]');
  const row = found && (found.closest(".chatMessage") || found);
  if (row) main.scrollTop += row.getBoundingClientRect().top -
    main.getBoundingClientRect().top - anchor.offset;
  else main.scrollTop = anchor.top;
}
async function historyLoadOlder() {
  const h = chatHistory, coach = cid, owner = token;
  if (!h?.before || h.loading || h.initializing || !historyCurrent(h, coach, owner)) return;
  h.loading = true;
  historyUpdateControl();
  try {
    let items, before;
    if (h.legacy) {
      const stop = h.before, start = Math.max(0, stop - 20);
      items = s.history.slice(start, stop);
      before = start || null;
    } else {
      const data = await api("coaches/" + encodeURIComponent(coach) + "/history?limit=20&before=" + h.before);
      if (!historyCurrent(h, coach, owner)) return;
      if (!Array.isArray(data.items)) throw new Error("历史记录格式已变化");
      if (data.revision > s.revision && !await historyRefresh(h, coach, owner))
        throw new Error("请重新读取历史");
      items = data.items;
      before = data.before ?? null;
      if (before !== null && before >= h.before) throw new Error("历史游标未前进");
    }
    if (!historyCurrent(h, coach, owner)) return;
    const anchor = historyAnchor();
    items.forEach(r => { if (historyIndex(r.id) >= 0) h.ids.add(r.id); });
    h.before = before;
    if ($(".conversation")) { chat(); historyRestoreAnchor(anchor); }
  } catch (e) {
    if (historyCurrent(h, coach, owner)) toast(e.message || "读取失败，请重试");
  } finally {
    h.loading = false;
    if (historyCurrent(h, coach, owner)) historyUpdateControl();
  }
}

// Persist exact request payloads in this tab's recovery index and IndexedDB.
// No recovery path sends a request without a new explicit user action.
const recoveryMemory = new Map();
let recoveryDB;
function recoveryStore() {
  if (!recoveryDB) recoveryDB = new Promise((resolve, reject) => {
    if (!window.indexedDB) return reject(new Error("IndexedDB unavailable"));
    const req = indexedDB.open("atlas-request-recovery", 1);
    req.onupgradeneeded = () => req.result.createObjectStore("requests");
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
  return recoveryDB;
}
async function recoveryDBOp(op, key, value) {
  const db = await recoveryStore();
  return new Promise((resolve, reject) => {
    const tx = db.transaction("requests", op === "get" ? "readonly" : "readwrite");
    const store = tx.objectStore("requests");
    const req = op === "put" ? store.put(value, key) : store[op](key);
    tx.oncomplete = () => resolve(req.result);
    tx.onerror = tx.onabort = () => reject(tx.error || new Error("保存失败"));
  });
}
function recoveryKey(coach, id) {
  return "recover:" + JSON.stringify([account?.name, coach, id]);
}
function historyPending(coach = cid) {
  if (!account || !coach) return [];
  return [...new Set([...Object.keys(sessionStorage), ...Object.keys(localStorage)])].filter(k => {
    if (!k.startsWith("recover:")) return false;
    try { const [name, c] = JSON.parse(k.slice(8)); return name === account.name && c === coach; }
    catch { return false; }
  });
}
async function recoverySave(coach, payload, context) {
  const session = token;
  const key = recoveryKey(coach, payload.request_id);
  const entry = { key, coach, payload, context, owner: account.name };
  recoveryMemory.set(key, entry);
  sessionStorage.setItem(key, "1");
  try {
    await recoveryDBOp("put", key, entry);
    if (token !== session || account?.name !== entry.owner) {
      recoveryRemove(key);
      throw new Error("账号已变化");
    }
    // The index survives closing the tab. The payload remains in IndexedDB.
    localStorage.setItem(key, "1");
    sessionStorage.removeItem(key);
  }
  catch {
    if (token !== session || account?.name !== entry.owner) throw new Error("账号已变化");
    // Small text-only requests can still survive a reload without IndexedDB.
    try {
      const json = JSON.stringify(entry);
      if (json.length < 300000) sessionStorage.setItem(key, json);
    } catch {}
  }
  return entry;
}
async function recoveryGet(key) {
  if (recoveryMemory.has(key)) return recoveryMemory.get(key);
  try { const entry = await recoveryDBOp("get", key); if (entry) return entry; } catch {}
  try { return JSON.parse(sessionStorage.getItem(key)); } catch { return null; }
}
function recoveryRemove(key) {
  recoveryMemory.delete(key);
  sessionStorage.removeItem(key);
  localStorage.removeItem(key);
  recoveryDBOp("delete", key).catch(() => {});
}
function historyClearRequests() {
  if (!account) return;
  for (const key of new Set([...Object.keys(sessionStorage), ...Object.keys(localStorage)])) {
    if (!key.startsWith("recover:")) continue;
    try { if (JSON.parse(key.slice(8))[0] === account.name) recoveryRemove(key); } catch {}
  }
}
async function recoveryInspect(entry) {
  const base = "coaches/" + encodeURIComponent(entry.coach);
  const [receipt, state] = await Promise.allSettled([
    api(base + "/turns/" + encodeURIComponent(entry.payload.request_id)), api(base)
  ]);
  return { status: receipt.status === "fulfilled" ? receipt.value.status : "unknown",
    state: state.status === "fulfilled" ? state.value : null };
}
async function postRecoverable(coach, suffix, payload, context = {}) {
  const owner = token;
  const entry = await recoverySave(coach, payload, { ...context, suffix });
  if (token !== owner) throw new Error("账号已变化");
  try {
    const result = await api("coaches/" + encodeURIComponent(coach) + "/" + suffix, payload);
    recoveryRemove(entry.key);
    return result;
  } catch (error) {
    if (token !== owner) throw error;
    const check = await recoveryInspect(entry);
    if (token !== owner) throw error;
    // A definite rejection may refer to a different payload with the same ID.
    // A completed receipt alone cannot prove this rejected payload was accepted.
    if (error.status && error.status < 500) {
      recoveryRemove(entry.key);
      error.latest = check.state;
      throw error;
    }
    if (check.status === "completed" && check.state) {
      recoveryRemove(entry.key);
      return check.state;
    }
    error.recovery = { entry, ...check };
    throw error;
  }
}
function historyOpenPending() {
  const key = historyPending()[0];
  if (!key) return;
  recoveryGet(key).then(entry => {
    if (entry && entry.owner === account?.name && entry.coach === cid) {
      if (entry.context.rejected) historyDetachedDraft(entry, s);
      else showRequestRecovery(entry);
    }
    else toast("请求内容不可用，请先核对会话记录");
  });
}
function historyInlinePending() {
  const main = $(".conversation");
  if (!main || main.querySelector(".historyPending")) return;
  const box = document.createElement("div");
  box.className = "historyPending";
  box.innerHTML = '<span>请求尚未执行，可点击发送手动重试。</span> <button type="button">检查未完成请求</button>';
  box.querySelector("button").onclick = historyOpenPending;
  main.append(box);
}
async function historyTryComposerRetry() {
  const key = historyPending()[0], coach = cid, owner = token, v = view;
  if (!key) return;
  busy = true;
  try {
    const entry = await recoveryGet(key);
    const current = () => token === owner && cid === coach && view === v;
    if (!current()) return;
    if (!entry || !entry.context.typing || entry.context.command !== "talk" ||
        entry.payload.text !== $("#text")?.value || (entry.payload.quote_id || null) !== (quoteId || null)) {
      if (entry) await showRequestRecovery(entry);
      else toast("请求内容不可用，请先核对会话记录");
      return;
    }
    const files = await Promise.all(attachment.map(encodeUpload));
    if (!current()) return;
    if (JSON.stringify(files) !== JSON.stringify(entry.payload.files || [])) {
      await showRequestRecovery(entry);
      return;
    }
    const check = await recoveryInspect(entry);
    if (!current()) return;
    if (check.status === "completed" && check.state) {
      recoveryRemove(key); historyApplyRecovered(entry, check.state); return;
    }
    if (check.status !== "absent" || check.state?.revision !== entry.payload.revision) {
      await showRequestRecovery(entry, check); return;
    }
    const result = await postRecoverable(coach, entry.context.suffix, entry.payload, entry.context);
    if (current()) historyApplyRecovered(entry, result);
  } catch (e) {
    if (token !== owner || cid !== coach || view !== v) return;
    if (e.recovery) await showRequestRecovery(e.recovery.entry, e.recovery);
    else historyShowError(e, coach);
  } finally { busy = false; }
}
async function showRequestRecovery(entry, initial = null) {
  if (entry.owner !== account?.name || entry.coach !== cid) return;
  const owner = token, coach = cid, v = view;
  closeSheet();
  sheet("检查请求结果", '<div class="historyRecovery"><p>请求编号已保留，先核对结果。</p>' +
    '<p role="status"></p><div class="historyRecoveryActions"></div></div>');
  const panel = $(".sheet"), status = panel.querySelector("[role=status]");
  const actions = panel.querySelector(".historyRecoveryActions");
  const current = () => panel.isConnected && token === owner && cid === coach && view === v;
  function button(label, fn) {
    const b = document.createElement("button");
    b.type = "button"; b.textContent = label; b.onclick = fn; actions.append(b);
  }
  async function inspect(result = null) {
    actions.replaceChildren();
    status.textContent = "正在核对…";
    const check = result || await recoveryInspect(entry);
    if (!current()) return;
    const labels = { completed: "已完成", running: "正在处理，请稍后检查",
      unknown: "结果尚不明确，请稍后检查", absent: "尚未执行，可手动恢复草稿或重试" };
    status.textContent = labels[check.status] || labels.unknown;
    if (check.status === "completed" && check.state) {
      recoveryRemove(entry.key);
      closeSheet();
      historyApplyRecovered(entry, check.state);
      toast("已恢复原请求结果");
      return;
    }
    if (check.status === "absent" && check.state) {
      button("恢复草稿", () => {
        closeSheet();
        historyApplyRecovered(entry, check.state, true);
      });
      if (check.state.revision === entry.payload.revision) button("手动重试", async () => {
        // Check once more immediately before allowing the same ID to be sent.
        actions.replaceChildren();
        const fresh = await recoveryInspect(entry);
        if (!current()) return;
        if (fresh.status !== "absent" || fresh.state?.revision !== entry.payload.revision)
          return inspect(fresh);
        try {
          const result = await postRecoverable(coach, entry.context.suffix, entry.payload, entry.context);
          if (!current()) return;
          closeSheet(); historyApplyRecovered(entry, result); toast("已完成");
        } catch (e) {
          if (current()) await inspect(e.recovery || await recoveryInspect(entry));
        }
      });
    }
    button("重新检查", () => inspect());
  }
  await inspect(initial);
}
function historyDetachedDraft(entry, fresh) {
  if (cid !== entry.coach || account?.name !== entry.owner) return;
  const ctx = entry.context, task = ctx.exercise || {};
  const answers = entry.payload.responses || ctx.attempt?.responses;
  const answer = Array.isArray(answers) ? answers.map((a, i) =>
    (i + 1) + ". " + (task.items?.[i] ? task.items[i] + "\n" : "") + a).join("\n\n") :
    ctx.input || entry.payload.text || "";
  const files = historyFiles(entry.payload.files || []);
  closeSheet();
  sheet("原题已变化", '<div class="historyRecovery"><p>原作答已保留。当前练习已变化，请核对后自行使用。</p>' +
    (task.title || task.prompt ? '<p><b>' + esc(task.title || "原题") + '</b></p><p>' + esc(task.prompt || "") + '</p>' : "") +
    '<label>原答案<textarea readonly>' + esc(answer) + '</textarea></label>' +
    '<div class="historyRecoveryActions"></div></div>');
  const actions = $(".historyRecoveryActions");
  files.forEach(file => {
    const button = document.createElement("button");
    button.textContent = "保存附件 · " + file.name;
    button.onclick = () => download(file, file.name);
    actions.append(button);
  });
  const restore = document.createElement("button"), keep = document.createElement("button");
  restore.textContent = "转到聊天草稿";
  restore.onclick = () => {
    const existing = sessionStorage.getItem("draft:" + cid) || "";
    sessionStorage.setItem("draft:" + cid, [existing, task.title, task.prompt, answer].filter(Boolean).join("\n\n"));
    attachment = [...attachment, ...files];
    if (fresh.revision >= s.revision) s = fresh;
    recoveryRemove(entry.key);
    chat(ctx.anchor || null);
  };
  keep.textContent = ctx.rejected ? "保留草稿" : "保留待核查";
  keep.onclick = closeSheet;
  actions.append(restore, keep);
}
function historyApplyRecovered(entry, fresh, restore = false) {
  if (cid !== entry.coach || entry.owner !== account?.name) return;
  if (fresh.revision >= s.revision) s = { ...fresh, letter: fresh.letter || s.letter, mail: fresh.mail || s.mail };
  const ctx = entry.context;
  if (restore) {
    if (ctx.input && ctx.typing) sessionStorage.setItem("draft:" + cid, ctx.input);
    if (ctx.exerciseId) {
      const x = s.exercise;
      // A pre-upgrade request has no scope. Match its frozen question before
      // consuming the receipt, including any files the user may want to keep.
      const legacy = ctx.exercise?.id === x?.id && ctx.exercise?.prompt === x?.prompt &&
        JSON.stringify(ctx.exercise?.items) === JSON.stringify(x?.items);
      const restored = practiceAttemptFrom(x, ctx.attempt, legacy);
      if (!restored || ctx.exerciseId !== x.id) return historyDetachedDraft(entry, s);
      attempt = restored;
      if (ctx.input && x.kind !== "scenario") attempt.text = ctx.input;
      if (entry.payload.files) attempt.uploads = historyFiles(entry.payload.files);
      saveAttempt();
      exercise();
      recoveryRemove(entry.key);
      return;
    }
    if (entry.payload.files) attachment = historyFiles(entry.payload.files);
    chat(ctx.anchor || null);
    recoveryRemove(entry.key);
    return;
  }
  if (ctx.typing && sessionStorage.getItem("draft:" + cid) === ctx.input) {
    sessionStorage.removeItem("draft:" + cid);
    if (entry.payload.files) attachment = [];
    quoteId = null;
  }
  if (ctx.typing && ctx.notebookEntry) notebookDraftRemove(ctx.notebookEntry);
  const completed = ctx.exerciseId || ctx.closingExercise;
  if (completed && completed !== s.exercise?.id)
    clearAttemptDraft(completed, entry.coach, entry.owner);
  if ((s.exercise && ((ctx.command === "hint" && s.exercise.id === entry.payload.exercise_id) ||
      (ctx.command === "rehearse" && s.revision === entry.payload.revision + 1))) ||
    (s.exercise?.kind === "dialogue" && (ctx.command === "interview" || ctx.command === "submit")))
    exercise();
  else {
    chat(ctx.anchor || null);
    if (ctx.command === "adjustment" && ctx.source) {
      historyVisit(ctx.source);
      openAdjustments("已恢复原请求结果。", ctx.source);
    }
  }
}
function historyFiles(files) {
  return files.map(f => {
    const raw = atob(f.data), bytes = Uint8Array.from(raw, c => c.charCodeAt(0));
    return new File([bytes], f.name);
  });
}

// Rehearsals have their own practice ID and deliberately have no map scope.
// They cannot be quoted as map evidence, but an unchanged historical task can
// still be rehearsed. Never apply this exception to withdrawn or linked work.
function historyFixedAllowed(row) {
  return !!(row?.id && row.outcome && row.exercise?.rehearsal && row.exercise.kind !== "dialogue" &&
    !row.scope && !row.quote_id && !row.based_on && !row.exercise.based_on &&
    row.reference?.status === "stale" && practiceId(row.exercise));
}
function historyFixedPair(a, b) {
  return historyFixedAllowed(a) && historyFixedAllowed(b) && a.node === b.node &&
    practiceId(a.exercise) === practiceId(b.exercise) &&
    JSON.stringify([a.exercise.kind, a.exercise.prompt, a.exercise.criteria, a.exercise.items || []]) ===
      JSON.stringify([b.exercise.kind, b.exercise.prompt, b.exercise.criteria, b.exercise.items || []]);
}
function historyFixedActions(row) {
  if (!historyFixedAllowed(row) || repeatable(row) || !s.plan || s.pending) return "";
  const id = esc(row.id);
  const compare = s.history.some(r => r.id !== row.id && historyFixedPair(row, r));
  return '<div class="actions rehearsalActions historyFixedActions"><button data-fixed="' + id +
    '" onclick="historyRepeatFixed(this.dataset.fixed)">' + icon("target", 16) + '再练这段</button>' +
    (compare ? '<button data-fixed="' + id + '" onclick="historyCompareFixed(this.dataset.fixed)">' +
      icon("book", 16) + '前后对照</button>' : "") + '</div>';
}
function historyRehearsalMenu() {
  rehearsalMenu();
  const panel = $(".sheet"), list = panel?.querySelector(".rehearsalList");
  const seen = new Set();
  const rows = [...s.history].reverse().filter(r => {
    if (!historyFixedAllowed(r) || repeatable(r) || seen.has(practiceId(r.exercise))) return false;
    seen.add(practiceId(r.exercise));
    return true;
  }).slice(0, 5);
  if (!panel || !rows.length) return;
  const box = list || document.createElement("div");
  box.classList.add("rehearsalList");
  if (!list) { box.innerHTML = "<h3>最近练过</h3>"; panel.append(box); }
  box.insertAdjacentHTML("beforeend", rows.map(r => '<button class="choice" data-fixed="' + esc(r.id) +
    '" onclick="historyRepeatFixed(this.dataset.fixed)">' + icon("book", 18) +
    '<span>' + esc(r.exercise.title) + '</span>' + icon("next", 16) + '</button>').join(""));
}
let historyFixedBusy = false;
async function historyFixedFresh(id) {
  const coach = cid, owner = token, v = view;
  const fresh = await api("coaches/" + encodeURIComponent(coach));
  if (cid !== coach || token !== owner || view !== v || fresh.revision < s.revision) return null;
  const row = fresh.history.find(r => r.id === id);
  if (!historyFixedAllowed(row)) { toast("原练习已变化，请重新查看"); return null; }
  s = { ...fresh, letter: fresh.letter || s.letter, mail: fresh.mail || s.mail };
  return row;
}
async function historyRepeatFixed(id) {
  if (busy || historyFixedBusy) return;
  historyFixedBusy = true;
  try {
    const row = await historyFixedFresh(id);
    if (!row) return;
    if (s.exercise) {
      if (practiceId(s.exercise) === practiceId(row.exercise)) { closeSheet(); exercise(); }
      else toast("请先完成或结束当前练习");
      return;
    }
    closeSheet();
    await act("rehearse", "", null, null, false, { rehearsal: { attempt_id: id } });
  } catch (e) { toast(e.message || "读取失败，请重试"); }
  finally { historyFixedBusy = false; }
}
async function historyCompareFixed(id) {
  if (historyFixedBusy) return;
  historyFixedBusy = true;
  try {
    const row = await historyFixedFresh(id);
    if (!row) return;
    const rows = s.history.filter(r => historyFixedPair(row, r)).reverse();
    if (rows.length < 2) return toast("至少完成两次同题作答才能对照");
    const ids = rows.map(r => r.id), coach = cid, owner = token, v = view;
    const details = await Promise.all(ids.map(k => api(evidencePath(coach, k))));
    if (cid !== coach || token !== owner || view !== v || details.some((r, i) =>
        r.source !== ids[i] || r.status !== "active" || r.changes?.length))
      return toast("原记录已变化，请重新查看");
    const indexes = ids.map(historyIndex);
    if (indexes.some(i => i < 0)) return;
    closeSheet();
    renderComparison(indexes, row.exercise.title, "historyReturnFixed('" + id + "')", true);
    const again = $(".comparisons > button.primary");
    if (again) again.onclick = () => historyRepeatFixed(ids[0]);
  } catch (e) { toast(e.message || "读取失败，请重试"); }
  finally { historyFixedBusy = false; }
}
function historyReturnFixed(id) {
  const index = historyIndex(id);
  chat();
  if (index >= 0) practiceDetail(index);
}

function historyShowError(error, coach) {
  if (error.prerequisites?.length && typeof mapPrerequisiteLink === "function") {
    closeSheet();
    sheet("先修练习", "<p>" + esc(error.message) + "</p>" +
      error.prerequisites.map(key => mapPrerequisiteLink(coach, key, s?.revision)).join(""));
  } else if (error.code === "request_conflict") {
    toast("请求编号冲突，已保留草稿，请重新核对。");
  } else if (error.status === 409) {
    toast("状态已变化，已保留草稿，请重新选择。");
  } else toast(error.message || "连接失败，请稍后重试");
}
