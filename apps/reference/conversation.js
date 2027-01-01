// Drafts and reading positions belong to an account and coach, not the active page.
const conversationDrafts = new Map();
const conversationSaveTimers = new Map();
function conversationKey(coach = cid) {
  return account && coach ? "compose:" + JSON.stringify([account.name, coach]) : null;
}
function conversationQuoteAllowed(row) {
  return !!(row?.id && typeof row.reply === "string" && row.reply.trim() &&
    (!row.reference || row.reference.quotable === true) &&
    (!row.scope || !row.node || !s?.scopes || row.scope === s.scopes[row.node]) &&
    !row.skill_result && !row.exercise?.rehearsal &&
    !["hint", "undo", "skip", "inherit", "forget"].includes(row.command));
}
function conversationPosition() {
  const main = $(".conversation");
  if (!s?.history || !main || main.dataset.owner !== conversationKey()) return null;
  const end = main.scrollHeight - main.clientHeight - main.scrollTop;
  return end > 80 ? historyAnchor() : null;
}
function conversationCapture(persist = false) {
  const field = $("#text"), main = $(".conversation"), key = conversationKey();
  if (!s?.history || !key || !field || main?.dataset.owner !== key) return;
  const old = conversationDrafts.get(key) || {};
  const state = { ...old, text: field.value, quote: quoteId, excerpt: quoteExcerpt, files: attachment.slice(),
    start: field.selectionStart, end: field.selectionEnd, direction: field.selectionDirection,
    topic: field.dataset.topic, topicScope: s.scopes?.[field.dataset.topic],
    question: field.dataset.question, resourceNode: field.dataset.resourceNode,
    anchor: conversationPosition(), ids: chatHistory ? [...chatHistory.ids] : null,
    before: chatHistory?.before ?? null,
    returnPage: chatHistory?.returnPage ? { ...chatHistory.returnPage, ids: [...chatHistory.returnPage.ids] } : null };
  conversationDrafts.set(key, state);
  // Session storage holds text only. Files use IndexedDB's structured clone.
  try { sessionStorage.setItem(key, JSON.stringify({ ...state, files: undefined })); } catch {}
  if (persist) {
    clearTimeout(conversationSaveTimers.get(key));
    conversationSaveTimers.set(key, setTimeout(() => {
      const latest = conversationDrafts.get(key);
      if (latest) recoveryDBOp("put", key, latest).catch(() => {});
      conversationSaveTimers.delete(key);
    }, 200));
  }
  return state;
}
function conversationFlush() {
  const state = conversationCapture();
  if (!state) return;
  const key = conversationKey();
  clearTimeout(conversationSaveTimers.get(key)); conversationSaveTimers.delete(key);
  recoveryDBOp("put", key, state).catch(() => {});
}
document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "hidden") conversationFlush();
});
window.addEventListener("pagehide", conversationFlush);
async function conversationRestore(coach, owner) {
  const key = conversationKey(coach);
  if (!key) return null;
  let state = conversationDrafts.get(key);
  if (!state) {
    let local;
    try { local = JSON.parse(sessionStorage.getItem(key) || "null"); } catch {}
    try { const saved = await recoveryDBOp("get", key); state = local ? { ...saved, ...local, files: saved?.files || [] } : saved; }
    catch { state = local; }
  }
  if (token !== owner || key !== conversationKey(coach) || !state) return null;
  conversationDrafts.set(key, state);
  return state;
}
function conversationDiscard() {
  const key = conversationKey();
  if (!key) return;
  conversationDrafts.delete(key);
  sessionStorage.removeItem(key);
  recoveryDBOp("delete", key).catch(() => {});
}
function conversationApplyDraft(state) {
  if (!state) return;
  quoteId = state.quote && conversationQuoteAllowed(s.history.find(r => r.id === state.quote)) ? state.quote : null;
  quoteExcerpt = quoteId ? state.excerpt || "" : "";
  attachment = state.files || [];
  if (state.text != null) sessionStorage.setItem("draft:" + cid, state.text);
}
function conversationComplete(coach, input, quote, files) {
  const key = conversationKey(coach), state = conversationDrafts.get(key);
  if (!state || (state.quote || null) !== (quote || null)) return;
  clearTimeout(conversationSaveTimers.get(key)); conversationSaveTimers.delete(key);
  if (state.text === input) { state.text = ""; state.start = state.end = 0; }
  state.quote = null; state.excerpt = "";
  if (files) state.files = [];
  try { sessionStorage.setItem(key, JSON.stringify({ ...state, files: undefined })); } catch {}
  recoveryDBOp("put", key, state).catch(() => {});
}
function conversationClear() {
  for (const [key, timer] of conversationSaveTimers) { clearTimeout(timer); conversationSaveTimers.delete(key); }
  conversationDrafts.clear();
  for (const key of Object.keys(sessionStorage)) {
    if (key.startsWith("compose:")) { sessionStorage.removeItem(key); recoveryDBOp("delete", key).catch(() => {}); }
  }
}
// Notebook answers belong to the message that issued the form. Keep them
// separate from both the chat composer and the active exercise draft.
const notebookDraftMemory = new Map();
let notebookDraftClock = 0;
function notebookDraftKey(owner, coach, turn) {
  return owner && coach && turn ? "lab:v1:" + JSON.stringify([owner, coach, turn]) : null;
}
function notebookDraftRead(key, lab) {
  if (!key) return [];
  const matches = record => record &&
    JSON.stringify(record.fields) === JSON.stringify(lab.fields) &&
    record.kind === lab.kind && Array.isArray(record.values) &&
    record.values.length === lab.fields.length && record.values.every(v => typeof v === "string");
  if (matches(notebookDraftMemory.get(key))) return [...notebookDraftMemory.get(key).values];
  let newest = null;
  for (const store of [sessionStorage, localStorage]) {
    try {
      const record = JSON.parse(store.getItem(key) || "null");
      if (matches(record) && (!newest || (record.savedAt || 0) > (newest.savedAt || 0))) newest = record;
    } catch {}
  }
  return newest ? [...newest.values] : [];
}
function notebookDraftWrite(key, lab, values) {
  if (!key) return;
  const record = { kind: lab.kind, fields: [...lab.fields], values: [...values],
    savedAt: notebookDraftClock = Math.max(Date.now(), notebookDraftClock + 1) };
  const json = JSON.stringify(record);
  try {
    localStorage.setItem(key, json);
    notebookDraftMemory.delete(key);
    try { sessionStorage.removeItem(key); } catch {}
    return;
  } catch {}
  // Avoid restoring an older persistent value after a failed edit or clear.
  try { localStorage.removeItem(key); } catch {}
  const warned = notebookDraftMemory.has(key);
  notebookDraftMemory.set(key, record);
  try {
    sessionStorage.setItem(key, json);
    if (!warned) toast("记录单仅保留在当前页面，退出应用可能丢失");
  } catch { if (!warned) toast("本机无法暂存记录单，当前页面仍可编辑"); }
}
function notebookDraftRemove(key) {
  if (typeof key !== "string" || !key.startsWith("lab:v1:")) return;
  notebookDraftMemory.delete(key);
  for (const store of [sessionStorage, localStorage]) {
    try { store.removeItem(key); } catch {}
  }
}
function notebookDraftClear(owner, coach = null) {
  if (!owner) return;
  const matches = key => {
    const prefix = key.startsWith("lab:v1:") ? "lab:v1:" : key.startsWith("lab:") ? "lab:" : null;
    if (!prefix) return false;
    try {
      const [user, tutor] = JSON.parse(key.slice(prefix.length));
      return user === owner && (!coach || tutor === coach);
    } catch { return false; }
  };
  for (const key of notebookDraftMemory.keys()) if (matches(key)) notebookDraftMemory.delete(key);
  for (const store of [sessionStorage, localStorage]) {
    try { for (const key of Object.keys(store)) if (matches(key)) store.removeItem(key); } catch {}
  }
}
function conversationForget(coach) {
  const key = conversationKey(coach);
  if (!key) return;
  clearTimeout(conversationSaveTimers.get(key)); conversationSaveTimers.delete(key);
  conversationDrafts.delete(key); sessionStorage.removeItem(key);
  for (const prefix of ["draft:", "mapTopic:", "practice:"]) sessionStorage.removeItem(prefix + coach);
  clearPracticeDraftsForOwner(account?.name, coach);
  notebookDraftClear(account?.name, coach);
  recoveryDBOp("delete", key).catch(() => {});
}
function conversationBindViewport(position = null) {
  const main = $(".conversation"), field = $("#text"), key = conversationKey();
  if (!main || !key) return;
  main.dataset.owner = key;
  main.dataset.lastTurn = s.history.at(-1)?.id || "";
  const state = conversationDrafts.get(key);
  if (field && state?.text === field.value) {
    field.setSelectionRange(Math.min(state.start ?? field.value.length, field.value.length),
      Math.min(state.end ?? field.value.length, field.value.length), state.direction || "none");
    if (state.topic && state.topicScope && s.scopes?.[state.topic] === state.topicScope) {
      field.dataset.topic = state.topic;
      if (state.question) field.dataset.question = state.question;
      if (state.resourceNode === state.topic) field.dataset.resourceNode = state.resourceNode;
    }
  }
  if (field) {
    const warning = document.createElement("div");
    warning.className = "historyPending"; warning.setAttribute("role", "status");
    warning.textContent = "消息超过 8000 字，请精简后发送。草稿已保留。";
    warning.hidden = field.value.length <= 8000;
    field.closest("form")?.before(warning);
    const updateWarning = () => { warning.hidden = field.value.length <= 8000; };
    field.addEventListener("paste", event => {
      const text = event.clipboardData?.getData("text/plain");
      if (text == null || field.value.length - (field.selectionEnd - field.selectionStart) + text.length <= field.maxLength) return;
      event.preventDefault();
      field.setRangeText(text, field.selectionStart, field.selectionEnd, "end");
      draftText(field);
      updateWarning();
    });
    field.addEventListener("input", updateWarning);
    field.addEventListener("select", () => conversationCapture(true));
    field.addEventListener("compositionstart", () => { field.dataset.composing = "1"; });
    field.addEventListener("compositionend", () => { delete field.dataset.composing; conversationCapture(true); });
    const files = $("#attached");
    if (files) new MutationObserver(() => conversationCapture(true)).observe(files, { childList: true });
  }
  const jump = $(".conversationNewReply");
  const atEnd = () => main.scrollHeight - main.clientHeight - main.scrollTop <= 80;
  const update = () => { if (jump && atEnd()) jump.hidden = true; };
  if (jump) jump.onclick = () => { bottom(); jump.hidden = true; };
  main.addEventListener("scroll", update, { passive: true });
  let gesture = false;
  const mark = () => { gesture = true; };
  main.addEventListener("wheel", mark, { passive: true });
  main.addEventListener("touchmove", mark, { passive: true });
  main.addEventListener("pointerdown", mark, { passive: true });
  main.addEventListener("keydown", mark);
  main.addEventListener("scroll", () => {
    const h = chatHistory;
    if (!h) return;
    if (main.scrollTop > 100) h.autoArmed = true;
    if (gesture && main.scrollTop < 24 && h.autoArmed !== false && h.before && !h.loading) {
      h.autoArmed = false;
      historyLoadOlder();
    }
  }, { passive: true });
  if (position) {
    historyRestoreAnchor(position);
    // Images can settle after a page is restored. Stop anchoring as soon as the reader moves.
    let frame;
    const settle = () => {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(() => {
        frame = requestAnimationFrame(() => {
          if (!main.isConnected || gesture) return;
          historyRestoreAnchor(position);
        });
      });
    };
    main.addEventListener("load", settle, { capture: true });
    setTimeout(() => main.removeEventListener("load", settle, true), 8000);
  }
}
function conversationPublicStage(value) {
  return /^(正在阅读材料|正在查找资料|正在核对|正在检查|正在回看|已读取 |已查阅「|已检查「|回看了 \d+ 次练习|检索未完成)/.test(value);
}
function conversationLiveProgress(command, request, v, coach) {
  const main = $(".conversation, .livePage, .exercisePage, main");
  if (!main) return () => [];
  const box = document.createElement("details");
  box.className = "wait trace live";
  box.innerHTML = `<summary><i class="tb-dots" aria-hidden="true"><i></i><i></i><i></i></i><span role="status"></span></summary><section></section>`;
  main.append(box);
  const status = box.querySelector("[role=status]"), section = box.querySelector("section");
  status.textContent = command === "submit" ? "正在提交作答" : "正在发送请求";
  let checking = false, stopped = false, stages = [];
  const poll = setInterval(async () => {
    if (checking || stopped || !box.isConnected || v !== view || cid !== coach) return;
    checking = true;
    try {
      const data = await api("coaches/" + encodeURIComponent(coach) + "/progress/" + encodeURIComponent(request));
      if (stopped || !box.isConnected || !data.activity) return;
      status.textContent = conversationPublicStage(data.activity) ? data.activity : "正在处理请求";
      stages = [...new Set(data.steps || [])].filter(conversationPublicStage);
      section.replaceChildren(...stages.map(line => {
        const p = document.createElement("p"); p.textContent = line; return p;
      }));
    } catch {} finally { checking = false; }
  }, 700);
  return () => { stopped = true; clearInterval(poll); box.remove(); return stages.filter(line => !line.startsWith("正在")); };
}
function conversationSources(row) {
  if (!row || (row.reference && row.reference.status !== "active")) return [];
  const groups = [], byUrl = new Map();
  (row?.sources || []).forEach((source, index) => {
    let url;
    try { url = new URL(source.url); } catch { return; }
    const host = url.hostname.toLowerCase();
    if (typeof source.url !== "string" || source.url.length > 2048 ||
        /[\s\\\x00-\x1f\x7f]/.test(source.url) || !/^https:\/\/[^/?#@]+(?:[/?#]|$)/i.test(source.url) ||
        url.protocol !== "https:" || url.username ||
        url.password || url.port || !/^(?:[a-z0-9-]+\.)+[a-z]{2,63}$/i.test(host) ||
        /\.(?:localhost|local|internal)$/.test(host)) return;
    let group = byUrl.get(url.href);
    if (!group) { group = { ...source, url: url.href, indices: [] }; byUrl.set(url.href, group); groups.push(group); }
    group.indices.push(index);
  });
  return groups;
}
function conversationRecentAnswer() {
  return s?.history?.findLast(row => row.outcome && row.exercise &&
    (!row.reference || row.reference.status === "active") &&
    (!row.scope || !row.node || row.scope === s.scopes?.[row.node]) &&
    (row.user || row.responses?.some(Boolean) || row.media || row.materials?.length));
}
function openRecentAnswer() {
  const row = conversationRecentAnswer();
  if (!row) return toast("暂无有效作答");
  closeSheet();
  const index = historyIndex(row.id);
  if (index >= 0) practiceDetail(index);
}
// A single, live shortcut to the real current node. Browsing does not change it.
function lessonBookmark() {
  if (!s.plan || !s.route.length) return "";
  const title = esc(node()?.title || "阶段完成");
  const done = s.done.length, count = s.route.length;
  return `<button class="stage lessonBookmark" type="button" onclick="openCurrentMap()"
    aria-label="知识地图 · ${title}，${done}/${count}">
    <i aria-hidden="true">${icon("map", 20)}</i><span>${title}</span>
    <b>${done} / ${count}</b>${icon("next", 17)}</button>`;
}

function replyContext(r) {
  // Only show work actually performed. Keep timing and older logs in the message menu.
  const count = conversationSources(r).length;
  const readings = r.readings || [];
  const performed = [...new Set([...(r.steps || []), ...(r.changes || [])])]
    .filter(step => /^(已生成学习路线|已调整|已核对|已准备练习|已制作|已读取 |已查阅「|已检查「|回看了 \d+ 次练习|检索未完成)/.test(step) &&
      !readings.some(x => step === x.title + " · " + x.value));
  if (!performed.length && !count && !readings.length && !r.created && !r.issued && !r.artifact) return "";
  const label = readings.length ? "查看复算" : count ? count + " 份资料" : r.changes?.length ? "路线调整" : "本次依据";
  return `<details class="replyContext"><summary>${icon(count ? "book" : "list", 17)}
    ${label}${icon("next", 16)}</summary><div>
    ${readings.map(x => `<section class="readingProof"><b>${esc(x.title)}</b>
      ${x.pair ? `<p>上次 ${esc(x.pair.previous_record)}<strong>${esc(x.pair.previous+x.pair.unit)}</strong></p>` : ""}
      <p>${x.pair ? "本次 " : ""}${esc(x.record)}<strong>${esc(x.value)}</strong></p>
      <p>${esc(x.method)}</p><p>${esc(x.boundary)}</p></section>`).join("")}
    ${performed.map(step=>`<p>${esc(step)}</p>`).join("")}
    ${r.created ? "<p>已生成学习路线</p>" : ""}
    ${r.issued ? `<p>已准备练习「${esc(r.issued.title)}」</p>` : ""}
    ${r.artifact ? `<p>已制作「${esc(r.artifact.title)}」</p>` : ""}
    ${(r.steps || []).some(step => /未查到|检索未完成/.test(step)) ? "<p>部分资料暂未查到，已保留其余结果。</p>" : ""}
    ${count ? `<button type="button" data-ref="${esc(r.id)}" onclick="sources(historyIndex(this.dataset.ref))">查看资料 ${icon("next",17)}</button>` : ""}
  </div></details>`;
}

function practiceNotebook(r) {
  if (r.id !== s.history.at(-1)?.id || !r.lab || s.pending || s.exercise) return "";
  const {kind, title, fields} = r.lab;
  const pictogram = {paper:"bars", pitch:"mic", uke:"music", general:"pen"}[kind];
  if (!pictogram || fields?.length !== 2) return "";
  const entry = notebookDraftKey(account.name, cid, r.id);
  return `<details class="notebook" open data-entry="${esc(entry)}" data-id="${esc(r.id)}">
    <summary>${icon(pictogram, 21)}${esc(title)}${icon("next", 19)}</summary>
    <form>${fields.map((caption, i)=>`<label><span>${esc(caption)}</span>
      <textarea rows="1" required maxlength="900" aria-label="${esc(caption)}" name="part${i}"></textarea></label>`).join("")}
      <button type="submit">${icon("pen",17)}放入消息</button>
    </form></details>`;
}

function bindNotebook() {
  const book = $(".notebook");
  if (!book) return;
  const key = book.dataset.entry;
  const row = s.history.at(-1), owner = account?.name, coach = cid;
  if (!row?.lab || row.id !== book.dataset.id || key !== notebookDraftKey(owner, coach, row.id)) return;
  const lab = row.lab;
  const fields = [...book.querySelectorAll("textarea")];
  const fit = field => {
    field.style.height = "auto";
    field.style.height = Math.min(field.scrollHeight + 2, 125) + "px";
  };
  let values = notebookDraftRead(key, lab);
  // Import the old tab-only draft while its original message is still open.
  const legacy = "lab:" + JSON.stringify([owner, coach, row.id]);
  if (!values.length) {
    try {
      const old = JSON.parse(sessionStorage.getItem(legacy) || "null");
      if (Array.isArray(old) && old.length === fields.length && old.every(v => typeof v === "string")) {
        values = old;
        notebookDraftWrite(key, lab, values);
        sessionStorage.removeItem(legacy);
      }
    } catch {}
  }
  const current = () => book.isConnected && account?.name === owner && cid === coach &&
    s?.history?.at(-1)?.id === row.id;
  fields.forEach((field,i) => {
    field.value = values?.[i] || "";
    fit(field);
    field.oninput = () => {
      fit(field);
      if (current()) notebookDraftWrite(key, lab, fields.map(f=>f.value));
    };
  });
  book.ontoggle = () => { if (book.open) fields.forEach(fit); };
  book.querySelector("form").onsubmit = event => {
    event.preventDefault();
    const row = s.history.at(-1);
    if (busy || !current() || row?.id !== book.dataset.id || !row.lab) return;
    const empty = fields.find(f=>!f.value.trim());
    if (empty) return empty.focus();
    const message = row.lab.fields.map((label,i) => label + "：" + fields[i].value.trim()).join("\n");
    const input = $("#text");
    if (!input) return;
    const next = input.value.includes(message) ? input.value : [input.value,message].filter(Boolean).join("\n");
    if (next.length > input.maxLength) return toast("草稿太长了，请先精简几句");
    input.value=next;
    draftText(input);
    book.open=false;
    input.focus();
    input.setSelectionRange(next.length,next.length);
  };
}

function revealReply(id) {
  if (mapStill()) return;
  const last = [...document.querySelectorAll(".conversation .response")].at(-1);
  if (last?.dataset.messageId !== id) return;
  last.closest(".fromCoach")?.animate(
    [{opacity:.4,transform:"translateY(7px)"},{opacity:1,transform:"none"}],
    {duration:230,easing:"cubic-bezier(.2,.75,.28,1)"}
  );
}
