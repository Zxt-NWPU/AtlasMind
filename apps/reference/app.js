let token = localStorage.atlasToken,
  account,
  cfg,
  cid,
  s,
  busy = false,
  attachment = [],
  attempt = {},
  view = 0,
  timer;
let conversationOperation = null;
let inboxSearch = { owner: null, open: false, query: "", top: 0, original: 0 };
function releaseConversationOperation() {
  if (conversationOperation && conversationOperation.view !== view) {
    conversationOperation = null;
    busy = false;
  }
}
const labels = {
  choice: "单选",
  multiple: "多选",
  order: "步骤重排",
  diagnose: "找出错处",
  roleplay: "情景对练",
  scenario: "逐题挑战",
  dialogue: "临场对练",
  explain: "教给别人",
  project: "作品挑战",
};
const verdict = {
  pass: "本关通过",
  retry: "再练一次",
  assisted: "借助提示完成",
};
function attemptVerdict(r) {
  if (r.skill_result) {
    const result = r.skill_result.result || r.outcome;
    if (r.skill_result.case === "rhythm")
      return "节拍自述" + (result === "retry" ? "待补充" : "已记录") + "，不代表演奏达标";
    if (result === "assisted" || (result === "pass" && (r.helped || r.skill_result.helped)))
      return "本题借助提示完成";
    if (result === "pass" && r.skill_result.transfer) return "独立复验通过";
    if (result === "pass") return "本题独立答对";
    if (result === "retry") return "本题还需练习";
    return "本次专项结果";
  }
  return (r.rehearsal || r.exercise?.rehearsal) && r.outcome === "pass"
    ? "本次达标"
    : verdict[r.outcome];
}
function rich(text) {
  return text
    .split(/```/)
    .map((part, i) => {
      if (i % 2)
        return (
          "<pre><code>" + esc(part.replace(/^[\w+-]*\n/, "")) + "</code></pre>"
        );
      return esc(part)
        .split(/(`[^`\n]+`)/g)
        .map((line, k) =>
          k % 2
            ? "<code>" + line.slice(1, -1) + "</code>"
            : line
                .replace(/^#{1,4}\s+(.+)$/gm, "<b>$1</b>")
                .replace(/\*\*([^*\n]+)\*\*/g, "<b>$1</b>")
                .replace(/^\s*[-*] +/gm, "• "),
        )
        .join("");
    })
    .join("");
}
function toast(text) {
  clearTimeout(timer);
  $("#notice").textContent = text;
  $("#notice").hidden = false;
  timer = setTimeout(() => ($("#notice").hidden = true), 4000);
}
const apiRequests = new Set();
async function api(path, data, blob = false) {
  const owner = token;
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), data ? 180000 : 20000);
  apiRequests.add(controller);
  try {
    const response = await fetch("/api/" + path, {
      method: data ? "POST" : "GET",
      headers: {
        Authorization: "Bearer " + (token || ""),
        "Content-Type": "application/json",
      },
      body: data ? JSON.stringify(data) : undefined,
      signal: controller.signal,
    });
    if (owner !== token) throw new Error("登录状态已变化");
    if (!response.ok) {
      if (response.status === 401 && token) {
        clearSession(true);
        login();
      }
      let m = await response.json().catch(() => ({}));
      const detail = m.detail;
      const error = new Error(typeof detail === "string" ? detail :
        detail?.message || "连接失败，请稍后重试");
      error.code = detail?.code;
      error.prerequisites = detail?.prerequisites;
      error.file_errors = Array.isArray(detail?.file_errors) ? detail.file_errors : [];
      error.status = response.status;
      throw error;
    }
    const result = await (blob ? response.blob() : response.json());
    if (owner !== token) throw new Error("登录状态已变化");
    if (data) window.lessonNotices?.changed(path);
    return result;
  } catch (error) {
    if (error.name === "AbortError") {
      const interrupted = new Error("连接中断或超时，请核对请求结果后重试。");
      interrupted.code = "request_timeout";
      throw interrupted;
    }
    if (error instanceof TypeError) throw new Error("连接失败，请检查网络");
    throw error;
  } finally {
    clearTimeout(timeout);
    apiRequests.delete(controller);
  }
}
function clearSession(preserveRequests = false) {
  window.AtlasReading?.clear();
  clearTimeout(timer);
  $("#notice").hidden = true;
  mapClearNavigation(true);
  window.lessonNotices?.clear();
  apiRequests.forEach(controller => controller.abort());
  apiRequests.clear();
  if (!preserveRequests && typeof historyClearRequests === "function") historyClearRequests();
  if (!preserveRequests) conversationClear();
  conversationOperation = null;
  for (const key of Object.keys(sessionStorage)) {
    if (key.startsWith(PRACTICE_DRAFT_PREFIX) || key.startsWith("lab:")) continue;
    if (key.startsWith("practice:") || key.startsWith("draft:") || key.startsWith("mapTopic:") ||
      (!preserveRequests && /^(launch:|launchDraft:|launchConflict:|studyRequest:|portfolio:|portfolioStart:)/.test(key)))
      sessionStorage.removeItem(key);
  }
  clearPracticeDraftsForOwner(account?.name);
  notebookDraftClear(account?.name);
  online = deep = true;
  inboxSearch = { owner: null, open: false, query: "", top: 0, original: 0 };
  events = [];
  filterGuide = "全部";
  removed = [];
  if (localStorage.atlasToken === token) delete localStorage.atlasToken;
  if (!preserveRequests) sessionStorage.removeItem("pendingCoach");
  guideSearch = "";
  guideTasks.clear();
  quoteId = null;
  quoteExcerpt = "";
  token = null;
  busy = false;
  account = null;
  cid = null;
  s = null;
  attempt = {};
  attachment = [];

  stopAudio();
  view++;
}
window.onunhandledrejection = (e) => {
  toast(e.reason?.message || "服务未连接");
};
function privacy() {
  sheet(
    "隐私说明",
    `<p>发送的消息由 DeepSeek 处理。${cfg.omni ? "录音、视频和问题的前 500 字会交给阿里云千问分析，观察结果会随消息发送给私教。" : "录音将转写成文字。"}联网开启时，私教可用公开关键词查找资料。笔记只存入你的账户，不随对话发送。${cfg.portrait_model ? "绘制头像时，DeepSeek 根据任务、性格、教法和形象偏好设计角色，魔搭接收绘图描述。" : ""}对话、学习进度与作品保存在你的账户中。提交反馈时，运营人员能查看问题类型、时间和你填写的文字。</p>`,
  );
}
function login(register = false) {
  if (!cfg) return boot();
  page(`<main class="login"><div class="welcome">
  <h1><img src="atlas-mark.svg" alt="" width="40" height="40">AtlasMind</h1>
  <div class="mentorPortraits" aria-hidden="true">
    ${av(7,90)}${av(4,104)}<i class="portraitCrop"><img src="/mentors-3d.png" alt=""></i>${av(5,104)}${av(9,90)}</div></div>
 <form class="stack flex" onsubmit="authenticate(event,${register})">
 <h2>${register ? "创建账号" : "欢迎回来"}</h2>
 <label class="field">${icon("user", 20)}<input name="name" aria-label="昵称" required minlength="2" maxlength="40" autocomplete="username" placeholder="昵称"></label>
 <div class="field">${icon("lock", 20)}<input type="password" name="password" aria-label="密码" required minlength="8" maxlength="128" autocomplete="${register ? "new-password" : "current-password"}" placeholder="${register ? "密码（至少 8 位）" : "密码"}"><button type="button" class="ic reveal" aria-label="显示密码" aria-pressed="false" onclick="atlasMotion.password(this)"><svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z"/><circle cx="12" cy="12" r="3"/><path class="slash" d="M4 4L20 20"/></svg></button></div>
 <button class="primary">${register ? "注册并进入" : "登录"}</button>
 <button type="button" class="on" onclick="login(${!register})">${register ? "已有账号，去登录" : "第一次来，创建账号"}</button></form>
 <div class="loginHelp">${register ? "" : '<button onclick="credentialForm(&quot;reset&quot;)">找回账号</button>'}<button onclick="privacy()">隐私说明</button></div></main>`);
}
async function authenticate(e, reg) {
  e.preventDefault();
  const form = e.target;
  const button = form.querySelector(".primary");
  if (button.disabled) return;
  button.disabled = true;
  button.setAttribute("aria-busy", "true");
  try {
    const r = await api(
      "auth/" + (reg ? "register" : "login"),
      Object.fromEntries(new FormData(form)),
    );
    if (!form.isConnected) return;
    token = localStorage.atlasToken = r.token;
    await boot();
  } catch (error) {
    if (form.isConnected || localStorage.atlasToken === token)
      toast(error.message || "登录失败，请重试");
  } finally {
    button.disabled = false;
    button.removeAttribute("aria-busy");
  }
}
async function home() {
  conversationFlush();
  mapClearNavigation();
  const id = ++view;
  releaseConversationOperation();
  $("#notice").hidden = true;
  stopAudio();
  // The catalog only supplies optional samples. It must never block the inbox.
  const catalog = loadGuides().catch(() => null);
  const data = await api("coaches");
  if (view !== id) return;
  account = data;
  cid = null;
  s = null;
  removed = [];
  attachment = [];
  attempt = {};

  const rows = account.coaches
    .map(
      (p, i) =>
        `<div class="thread ${p.letter?.unread ? "unread" : ""} ${p.pinned ? "fixedThread" : ""}" data-coach-index="${i}" oncontextmenu="event.preventDefault();manageSheet(${i})"><button class="row" onclick="openCoach(${i})">${portraitOf(p, 57)}<span class="txt"><span class="line">${p.pinned ? icon("pin", 15) : ""}<strong>${esc(p.name || "创建中")}</strong><time>${new Date(p.updated * 1000).toLocaleDateString("zh-CN", { month: "numeric", day: "numeric" })}</time></span><span class="msg">${p.letter?.unread ? "未读来信 · " : ""}${account.coaches.filter(c => c.name && c.name === p.name).length > 1 && p.goal ? esc(p.goal) + " · " : ""}${esc(p.last || "继续探索目标")}</span></span></button>${ic("more", "管理私教", "manageSheet(" + i + ")")}</div>`,
    )
    .join("");
  page(
    `<header class="main"><h1>私教</h1>${ic("search", "搜索私教", "findCoach()")}${ic("add", "创建私教", "newCoach()")}</header><main class="inbox">${inboxBody(rows)}</main>`,
    nav(0),
  );
  window.AtlasReading?.present();
  const first=$(".inbox .firstTrial");
  if(first && !first.childElementCount)catalog.then(()=>{
    if(first.isConnected && view===id)first.innerHTML=Yearbook.samples();
  });
  const samples = $(".inbox .guideSamples");
  if (samples && !samples.childElementCount) catalog.then(() => {
    if (samples.isConnected && view === id) samples.innerHTML = inboxSamples();
  });
  if (inboxSearch.owner === account.name) {
    if (inboxSearch.open) findCoach(false);
    $(".inbox").scrollTop = inboxSearch.top;
  }
}
function rememberInboxPosition() {
  const main = $(".inbox");
  if (!main || !account) return;
  if (inboxSearch.owner !== account.name) inboxSearch = { owner: account.name, open: false, query: "", top: 0, original: 0 };
  inboxSearch.top = main.scrollTop;
}
function findCoach(focus = true) {
  const main = $(".inbox");
  if (!main) return;
  if (inboxSearch.owner !== account.name) inboxSearch = { owner: account.name, open: false, query: "", top: 0, original: main.scrollTop };
  if (!$("#query")) {
    // Focusing the new field scrolls the list before the first input event.
    if (!inboxSearch.open) inboxSearch.original = main.scrollTop;
    inboxSearch.open = true;
    main.insertAdjacentHTML("afterbegin", '<label class="guideFind inboxSearch rubber">' + icon("search",18) +
      '<input id="query" type="search" placeholder="姓名或学习目标" aria-label="搜索私教姓名或目标">' +
      '<button type="button" aria-label="关闭搜索" onclick="closeInboxSearch()">' + icon("close",18) + '</button></label>' +
      '<p id="matches" role="status" hidden>没有找到匹配的私教</p>');
  }
  const input = $("#query");
  input.value = inboxSearch.query;
  input.oninput = () => {
    const was = inboxSearch.query.trim();
    inboxSearch.query = input.value;
    filterInbox();
    if (was && !input.value.trim()) main.scrollTop = inboxSearch.original;
  };
  filterInbox();
  if (focus) input.focus();
}
function filterInbox() {
  const q = inboxSearch.query.trim().toLocaleLowerCase();
  let count = 0;
  $(".inbox")?.querySelectorAll(".thread[data-coach-index]").forEach(el => {
    const c = account.coaches[Number(el.dataset.coachIndex)];
    const match = !!c && [c.name, c.goal].some(v => (v || "").toLocaleLowerCase().includes(q));
    el.style.display = match ? "" : "none";
    if (match) count++;
  });
  const extra = $(".inbox .homeExtra"); if (extra) extra.hidden = !!q;
  const empty = $("#matches"); if (empty) empty.hidden = !q || count > 0;
}
function closeInboxSearch() {
  const main = $(".inbox");
  inboxSearch.query = ""; inboxSearch.open = false;
  $(".inboxSearch")?.remove(); $("#matches")?.remove();
  filterInbox(); if (main) main.scrollTop = inboxSearch.original;
}
function pendingCreation() {
  try {
    const prior = JSON.parse(sessionStorage.getItem("pendingCoach"));
    if (prior?.name === account.name && /^[a-f0-9]{32}$/.test(prior.request_id)) return prior;
  } catch {}
  return null;
}
async function confirmOpenedCoach(id, owner) {
  const pending = pendingCreation();
  if (!pending) return;
  try {
    const receipt = await api("coach-creations/" + pending.request_id);
    if (owner === token && receipt.id === id && pendingCreation()?.request_id === pending.request_id)
      sessionStorage.removeItem("pendingCoach");
  } catch {
    // Offline or still pending. The next tap reuses the original request.
  }
}
async function newCoach() {
  if (busy || !token || !account) return;
  const pending = pendingCreation() || {name: account.name, request_id: launchId()};
  const owner = token, ticket = ++view;
  const current = () => owner === token && ticket === view;
  const forget = () => sessionStorage.removeItem("pendingCoach");
  busy = true;
  try {
    // Keep one stable id until this tap has a known outcome. No automatic POST retry.
    try {
      sessionStorage.setItem("pendingCoach", JSON.stringify(pending));
    } catch {
      return toast("存储空间不足，清理后重试");
    }
    let result;
    try {
      result = await api("coaches", {request_id: pending.request_id});
    } catch (error) {
      if (!current()) return;
      if ([409,422].includes(error.status)) {
        forget();
        return toast(error.message);
      }
      try {
        result = await api("coach-creations/" + pending.request_id);
      } catch (check) {
        if (!current()) return;
        if (check.status === 409) {
          forget();
          return toast(check.message);
        }
        return toast("创建结果待确认，再点创建可重试");
      }
    }
    if (!current()) return;
    if (!result?.id) return toast("创建结果待确认，再点创建可重试");
    const opening = view + 1;
    try {
      await enter(result.id, true);
      if (owner === token && cid === result.id) {
        forget();
        return result.id;
      }
    } catch (error) {
      if (owner !== token || opening !== view) return;
      if (error.status === 404) forget();
      toast("未能打开私教，请重试");
    }
  } finally {
    if (token === owner) busy = false;
  }
}
async function openCoach(i) {
  if ($(".inbox") && inboxSearch.open) inboxSearch.top = $(".inbox").scrollTop;
  await enter(account.coaches[i].id);
}
async function enter(id, creating = false) {
  conversationFlush();
  mapClearNavigation();
  const v = ++view, owner = token;
  releaseConversationOperation();
  const data = await api("coaches/" + id);
  if (v !== view || token !== owner) return;
  s = data;
  quoteId = null;
  cid = id;
  attempt = {};
  attachment = [];
  if (typeof historyStart === "function") historyStart(true);
  const draft = await conversationRestore(id, owner);
  if (v !== view || token !== owner || cid !== id) return;
  conversationApplyDraft(draft);
  historyRestoreWindow(draft);
  chat(draft?.anchor);
  if (!creating) confirmOpenedCoach(id, owner);
}
function node(id = s.current) {
  return s.plan?.nodes.find((n) => n.id === id);
}
let quoteId = null, quoteExcerpt = "";
function setQuote(i, excerpt = "") {
  const r = s.history[i];
  const allowed = conversationQuoteAllowed(r);
  quoteId = allowed ? r.id : null;
  quoteExcerpt = allowed ? (excerpt && r.reply.includes(excerpt) ? excerpt : r.reply) : "";
  const bar = $("#quoted");
  if (!bar) return;
  bar.innerHTML = allowed
    ? `<button type="button" data-quote="${esc(r.id)}" onclick="historyLocate(this.dataset.quote)">${esc(quoteExcerpt)}</button>${ic("close", "取消引用", "setQuote()")}`
    : "";
  conversationFlush();
  if (allowed) $("#text")?.focus();
}
async function copyReply(i, kind = "coach", button) {
  const text = kind === "learner" ? s.history[i]?.user : s.history[i]?.reply;
  if (!text) return;
  try {
    await navigator.clipboard.writeText(text);
    Island.copied(button);
    toast("已复制");
  } catch {
    const area = document.createElement("textarea");
    area.value = text;
    document.body.append(area);
    area.select();
    const ok = document.execCommand("copy");
    area.remove();
    if(ok)Island.copied(button);
    toast(ok ? "已复制" : "请长按选择文字");
  }
}
function learningLinks(row) {
  if (!Array.isArray(row.learning_links) || !row.learning_links.length) return "";
  const sources = conversationSources(row), cards = [], seen = new Set();
  for (const link of row.learning_links.slice(0, 2)) {
    if (!Number.isInteger(link?.source)) continue;
    const item = sources.find(source => source.indices.includes(link.source - 1));
    if (!item || !item.title || seen.has(item.url)) continue;
    seen.add(item.url);
    const video = link.kind === "video";
    const host = new URL(item.url).hostname.replace(/^www\./, "");
    cards.push(`<a href="${esc(item.url)}" target="_blank" rel="noopener noreferrer" class="studyLink">
      ${icon(video ? "play" : "book", 24)}
      <span><strong>${esc(item.title)}</strong><span>${video ? "视频" : "阅读"} · ${esc(host)}</span></span>
      ${icon("external", 18)}</a>`);
  }
  return cards.join("");
}
function withRefs(r, i) {
  const html = rich(r.reply);
  if (!r.sources?.length) return html;
  return html
    .split(/(<code>[\s\S]*?<\/code>)/g)
    .map((part, k) =>
      k % 2
        ? part
        : part.replace(/\[(\d{1,2})\]/g, (label, n) =>
            r.sources[n - 1]
              ? `<button class="citation" aria-label="资料 ${n}" onclick="sources(${i},${Number(n) - 1})">${n}</button>`
              : label,
          ),
    )
    .join("") + learningLinks(r);
}
function chatMessage(content, own = false, turn = null) {
  if (!content) return "";
  const name = own ? account?.name || "我" : s.name || "私教";
  const avatar = own
    ? `<span class="senderInitial" aria-hidden="true">${esc(Array.from(name)[0] || "我")}</span>`
    : s.picture || Number.isInteger(s.avatar) ? portraitOf(s, 24) : icon("user", 22);
  return `<div class="chatMessage ${own ? "fromLearner" : "fromCoach"}" role="group" aria-label="${esc(name)}"
    ${own && turn ? `data-message-id="${esc(turn)}" data-message-kind="learner" data-message-index="${historyIndex(turn)}"` : ""}>
    <div class="messageSender"><span class="senderIdentity" aria-hidden="true">${avatar}<span class="senderName">${esc(name)}</span></span>
      ${turn ? chatReplyMenu(turn, own ? "learner" : "coach") : ""}</div>
    <div class="messageBody">${content}</div>
  </div>`;
}
function replyTools(r, i) {
  return `<div class="tools">
    <button aria-label="朗读" onclick="speak(${i},this)">${icon("speaker", 18)}</button>
    <button aria-label="复制" onclick="copyReply(${i},'coach',this)">${icon("copy", 17)}</button>
    ${!s.pending ? `<button aria-label="引用" onclick="closeSheet();if(!$('#text'))chat();setQuote(${i})">${icon("quote", 17)}</button>` : ""}
    <button aria-label="收藏" aria-pressed="${!!saved(r)}" onclick="toggleSave(${i},this)">${icon("save", 17)}</button>
    ${r.sources?.length ? `<button class="refs" onclick="sources(${i})">${r.sources.length} 份资料</button>` : ""}
  </div>`;
}
function chatReplyMenu(turn, kind = "coach") {
  const id = esc(turn);
  return `<div class="replyActions">
    <button type="button" class="messageMore" aria-label="消息操作" aria-haspopup="dialog" data-turn="${id}" data-kind="${kind}" onclick="messageOptions(this.dataset.turn,this.dataset.kind)">${icon("more",19)}</button>
  </div>`;
}
function bindMessageMenus() {
  const conversation = $(".conversation");
  if (!conversation) return;
  let hold, start;
  const cancel = () => clearTimeout(hold);
  conversation.oncontextmenu = (event) => {
    const reply = event.target.closest("[data-message-index]");
    if (!reply || event.target.closest("a,button,input,textarea")) return;
    event.preventDefault();
    cancel();
    messageOptions(reply.dataset.messageId || Number(reply.dataset.messageIndex), reply.dataset.messageKind);
  };
  conversation.onpointerdown = (event) => {
    cancel();
    if (event.pointerType === "mouse" || event.target.closest("a,button,input,textarea")) return;
    const reply = event.target.closest("[data-message-index]");
    if (!reply) return;
    start = { x: event.clientX, y: event.clientY };
    hold = setTimeout(() => {
      if (!reply.isConnected || busy) return;
      messageOptions(reply.dataset.messageId || Number(reply.dataset.messageIndex), reply.dataset.messageKind);
      const menu = $(".sheet");
      // The release can hit either the new backdrop or a menu item underneath
      // the held finger. Consume that touch click before it triggers an action.
      menu?.addEventListener("click", (release) => {
        if (release.pointerType === "touch" && Math.hypot(release.clientX - start.x, release.clientY - start.y) < 12) {
          release.preventDefault();
          release.stopImmediatePropagation();
        }
      }, { capture: true, once: true });
    }, 550);
  };
  conversation.onpointermove = (event) => {
    if (start && Math.hypot(event.clientX - start.x, event.clientY - start.y) > 8) cancel();
  };
  conversation.onpointerup = conversation.onpointercancel = cancel;
  conversation.addEventListener("scroll", cancel, { passive: true });
}
function messageOptions(turn, kind = "coach") {
  if (busy) return;
  const i = typeof turn === "string" ? historyIndex(turn) : turn;
  const r = s.history[i];
  if (!r) return;
  const id = r.id;
  const selection = window.getSelection();
  const selected = selection && $(".conversation")?.contains(selection.anchorNode) ? selection.toString().trim() : "";
  const learner = kind === "learner";
  closeSheet();
  sheet("消息操作", '<div class="chatMenu">' +
    (!learner && r.reply ? '<button class="chatMenuRow messageSpeech" data-msg-action="speak">' + icon("speaker", 18) + '朗读</button>' : "") +
    ((learner ? r.user : r.reply) ? '<button class="chatMenuRow" data-msg-action="copy">' + icon("copy", 18) + '复制</button>' : "") +
    (!learner && !s.pending && conversationQuoteAllowed(r) ? '<button class="chatMenuRow" data-msg-action="quote">' + icon("quote", 18) + '引用</button>' : "") +
    (learner || !r.reply ? "" : '<button class="chatMenuRow" data-msg-action="save" aria-pressed="' + !!saved(r) + '">' +
      icon("save", 18) + '<span data-save-label>' + (saved(r) ? "取消收藏" : "收藏") + '</span></button>' +
      "") +
    (!learner && conversationSources(r).length ? '<button class="chatMenuRow" data-msg-action="sources">' + icon("book", 18) +
      '查看参考资料（' + conversationSources(r).length + '）</button>' : "") +
    (!learner && r.outcome ? '<button class="chatMenuRow" data-msg-action="practice">' + icon("book", 18) + '练习详情</button>' : "") +
    (!learner && !r.skill_result && typeof evidenceMenuItem === "function" ? evidenceMenuItem(i) : "") +
    (!learner && r.command === "hint" && r.question ? '<details class="messageTask"><summary>查看原题</summary><p>' +
      esc(r.question) + '</p></details>' : "") + '</div>');
  const panel = $(".sheet");
  panel.addEventListener("click", event => {
    // Some detail hooks still accept full-history indices. Resolve the turn again
    // if a refresh changed the list while this menu was open.
    if (historyIndex(id) === i) return;
    event.preventDefault();
    event.stopImmediatePropagation();
    if (historyIndex(id) < 0) toast("原消息已变化，请重新查看");
    else messageOptions(id, kind);
  }, { capture: true });
  panel.querySelectorAll("[data-msg-action]").forEach(button => {
    button.onclick = () => {
      const index = historyIndex(id);
      if (index < 0) return toast("原消息已变化，请重新查看");
      const action = button.dataset.msgAction;
      if (action === "speak") return speak(index, button);
      if (action === "save") return toggleSave(index, button);
      closeSheet();
      if (action === "copy") return copyReply(index, kind);
      if (action === "quote") return setQuote(index, selected);
      if (action === "sources") return sources(index);
      if (action === "practice") return practiceDetail(index);
    };
  });
  whenClosed(panel, stopAudio);
}
function lesson(r, i, inChat = false) {
  const quoted = r.quote_id && s.history.find((x) => x.id === r.quote_id);
  const details = inChat ? "" : trace(r, i);
  const outcome = r.skill_result ? attemptVerdict(r) : r.diagnostic && r.outcome === "assisted"
    ? "追问完成，再试原题"
    : r.review && !r.exercise?.rehearsal && r.outcome === "pass"
      ? "复习通过"
      : attemptVerdict(r);
  const materials = (r.materials || (r.media ? [r.media] : []))
    .map(
      (f, j) =>
        `<button class="file original" onclick="original(${i},${j})">${f.size ? fileBadge(f) : icon("paper") + esc(f.name)}${icon("next", 16)}</button>${materialFacts(f)}${inChat ? readingButton(f, i, j) : ""}${f.transcript ? "<div class='mine'>" + esc(f.transcript) + "</div>" : ""}`,
    )
    .join("");
  const question = r.question && !(inChat && r.command === "hint")
    ? `<div class="priorQuestion">${esc(r.question)}</div>`
    : "";
  const task = r.exercise && !r.responses
      ? `<details class="messageTask"><summary>${inChat ? "查看原题" : esc(r.exercise.title)}</summary>${inChat ? `<p><strong>${esc(r.exercise.title)}</strong></p>` : ""}${esc(r.exercise.prompt)}<div class="criteria">${r.exercise.criteria.map(esc).join(" · ")}</div><ol>${r.exercise.items.map((o) => "<li>" + esc(o) + "</li>").join("")}</ol></details>`
      : "";
  const answer = r.responses
    ? (inChat ? `<div class="mine">${r.responses.map((answer, j) => `<p>${j + 1}. ${esc(answer)}</p>`).join("")}</div>` : caseHistory(r))
    : r.user
      ? `<div class="mine">${quoted ? `<blockquote><button type="button" data-quote="${esc(quoted.id)}" onclick="historyLocate(this.dataset.quote)">${esc(quoted.reply)}</button></blockquote>` : ""}${esc(r.user)}</div>`
      : "";
  const feedback = markList(r);
  const header = outcome
    ? `<div class="level">${outcome}</div>`
    : "";
  const reply = inChat
    ? `<article class="response" data-message-index="${i}" data-message-id="${esc(r.id)}">${r.skill_result ? header : ""}<div class="reply" title="长按或右键打开消息操作">${withRefs(r, i)}</div><div class="replyBar">${replyContext(r)}</div>${adjustmentLink(r)}${typeof projectMessageEntry === "function" ? projectMessageEntry(i) : ""}</article>`
    : `<article class="response">${header}${details}<div class="reply">${withRefs(r, i)}</div>
      ${feedback}${strategyView(r, i)}${practiceActions(r, i)}${historyFixedActions(r)}${replyTools(r, i)}</article>`;
  const artifact = reviewEntries(r) + (r.artifact
      ? `<button class="file" onclick="showDoc(${i})">${icon("book")}<span>${esc(r.artifact.title)}</span>${icon("next", 18)}</button>`
      : "");
  return inChat
    ? chatMessage(materials + answer, true, r.id) + chatMessage(reply + artifact, false, r.id)
    : materials + question + task + answer + reply + artifact;
}
function sources(i, focus) {
  const row = s?.history[i];
  const refs = conversationSources(row);
  const returnFocus = document.activeElement;
  if (!refs.length) return toast("资料已不可用");
  closeSheet();
  sheet(
    "参考资料",
    `<div class="refList">${refs
      .map((x) => {
        const desc = (x.summary || "")
          .replace(/[#*_>]/g, "")
          .replace(/\s+/g, " ")
          .slice(0, 140);
        const boundary = sourceBoundary(x);
        return `<a class="${x.indices.includes(focus) ? "highlight" : ""}" href="${esc(x.url)}" target="_blank" rel="noopener noreferrer"><span>${x.indices.map(n => n + 1).join("、")} · ${esc(new URL(x.url).hostname.replace(/^www\./, ""))}</span><strong>${esc(x.title || x.url)}</strong>${boundary ? `<p class="sourceBoundary">${esc(boundary)}</p>` : ""}<p>${esc(desc)}</p></a>`;
      })
      .join("")}</div>`,
  );
  const target = $(".refList .highlight");
  target?.focus({ preventScroll: true });
  target?.scrollIntoView({ block: "nearest" });
  whenClosed($(".sheet"), () => returnFocus?.isConnected && returnFocus.focus({ preventScroll: true }));
}
function chat(restoredPosition = null) {
  const position = restoredPosition || conversationPosition();
  const previousTurn = $(".conversation")?.dataset.lastTurn;
  const newReply = !!position && previousTurn && previousTurn !== s.history.at(-1)?.id;
  if (quoteId && !conversationQuoteAllowed(s.history.find(r => r.id === quoteId))) {
    quoteId = null; quoteExcerpt = "";
  }
  if (typeof historyStart === "function") historyStart();
  closeSheet();
  stopAudio();
  const ex = s.exercise,
    last = s.history.at(-1),
    done = s.done.length;
  const top = s.plan
    ? `<button class="ic practiceRecordsLink" aria-label="练习记录" onclick="practiceRecords()">${icon("history",23)}</button>`
    : "";
  let extra = last ? practiceNotebook(last) : "";
  if (s.pending)
    extra = `<section class="trial"><h3>换成这条路线吗？</h3><p>${esc(s.pending.goal)}</p><ol>${s.pending.nodes.map((n) => "<li>" + esc(n.title) + "</li>").join("")}</ol>${reviewGoal(s.pending)}<div class="actions"><button onclick="act('cancel')">保留原路线</button><button class="primary" onclick="act('confirm')">确认更换</button><button onclick="revisePendingGoal()">修改目标</button></div></section>`;
  else {
    if (ex && last?.resumed === ex.node)
      extra += `<strong class="practiceReturn">${icon("map", 17)} 回到原题 · ${esc(node(ex.node).title)}</strong>`;
    const replay = s.practice_shortcuts?.findIndex(x => x.case === last?.skill_result?.case);
    if (replay >= 0 && !ex && last?.reference?.status === "active")
      extra += `<button class="lite" onclick="startSkill(${replay})">${icon("target", 17)} ${last.skill_result.case === "rhythm" ? "再试一次" : "换一题"}</button>`;
    if (!ex && s.independent_check)
      extra += `<button class="lite" onclick="act('talk','换题独立复验')">${icon("target",17)} 独立复验</button>`;
    if (ex?.kind === "dialogue") extra += continueCard(ex);
    else if (ex)
      extra += `<button class="activePractice" onclick="exercise()"><span><span class="practiceStage">${ex.rehearsal ? "固定练习" : (ex.review ? "复习" : "第 " + (done + 1) + " 关") + " · " + labels[ex.kind]}</span><strong>${esc(ex.title)}</strong></span><b>${ex.rehearsal ? "继续练习" : "进入挑战"}</b>${icon("next", 17)}</button>`;
    else if (
      s.plan &&
      !last?.bridge &&
      (last?.created || last?.changes || last?.command === "confirm")
    )
      extra += routePreview() + reviewGoal(s.plan);
    if (
      s.plan &&
      !s.current &&
      !ex &&
      !s.letter?.unread &&
      done === s.route.length
    )
      extra += nextStage();
  }
  page(
    `<header class="chatTop">${ic("back", "返回私教", "home()")}${s.name ? portraitOf(s, 36) : ""}<b>${esc(s.name || "创建私教")}</b>${top}${ic("more", "私教记忆", "memory()")}</header>${lessonBookmark()}<main class="chat conversation">${threadBody()}${historyProjectPending()}${planOffer(last)}${extra}</main>`,
    (newReply ? '<div class="historyPending conversationNewReply"><button type="button">有新回复 · 查看</button></div>' : '') + (s.pending ? "" : composer()),
  );
  bindMessageMenus();
  bindNotebook();
  if ($("#text")) {
    $("#text").value = sessionStorage.getItem("draft:" + cid) || "";
    const field = $("#text");
    mapDraftTopic(field);
    draftText(field);
    field.onkeydown = (e) => {
      if (
        !e.isComposing &&
        e.keyCode !== 229 &&
        e.key === "Enter" &&
        (e.ctrlKey || e.metaKey)
      ) {
        e.preventDefault();
        act("talk");
      }
    };
    const savedDraft = conversationDrafts.get(conversationKey());
    if (savedDraft?.text === field.value)
      field.setSelectionRange(Math.min(savedDraft.start ?? field.value.length, field.value.length),
        Math.min(savedDraft.end ?? field.value.length, field.value.length), savedDraft.direction || "none");
    if (quoteId) setQuote(s.history.findIndex((r) => r.id === quoteId), quoteExcerpt);
    showFile();
  }
  readLetter();
  if (s.letter?.unread) {
    bottom();
    conversationBindViewport(position);
    return;
  }
  if (!s.history.length) {
    $("main").scrollTop = 0;
    conversationBindViewport(position);
    return;
  }
  if (position) { conversationBindViewport(position); return; }
  bottom();
  const main = $("main"),
    reply = [...main.querySelectorAll(".response")].at(-1)?.closest(".chatMessage");
  if (
    reply &&
    reply.getBoundingClientRect().top < main.getBoundingClientRect().top
  )
    main.scrollTop -=
      main.getBoundingClientRect().top - reply.getBoundingClientRect().top + 12;
  conversationBindViewport();
}
async function revisePendingGoal() {
  const coach = cid, owner = token;
  await act("cancel");
  if (cid === coach && token === owner && !s?.pending) seedDraft("我想把学习目标改为：");
}
function bottom() {
  const el = $("main");
  el.scrollTop = el.scrollHeight;
}
function draftText(el) {
  if (el.dataset.question && !el.value.startsWith(el.dataset.question)) {
    delete el.dataset.topic;
    delete el.dataset.question;
    delete el.dataset.resourceNode;
  }
  const binding = el.dataset.resourceNode || el.dataset.topic;
  if (binding && s?.scopes?.[binding]) {
    sessionStorage.setItem("mapTopic:" + cid, JSON.stringify({ id: binding,
      scope: s.scopes[binding], question: el.dataset.question,
      ...(el.dataset.resourceNode === binding ? { kind: "resource" } : {}) }));
  } else sessionStorage.removeItem("mapTopic:" + cid);
  sessionStorage.setItem("draft:" + cid, el.value);
  conversationCapture(true);
  el.style.height = "auto";
  el.style.height = Math.min(120, el.scrollHeight) + "px";
}
function suggest(i) {
  if (!s.history.at(-1)?.suggestions?.[i]) return;
  if ($("#text").value && !confirm("用这条建议替换当前草稿？")) return;
  $("#text").value = s.history.at(-1).suggestions[i];
  draftText($("#text"));
  $("#text").focus();
}
function quick(i) {
  const prompts = [
    "请针对当前节点直接出一道最适合我实作的挑战。",
    "给我一个按顺序操作的挑战，打乱步骤让我重排。",
    "请扮演真实场景中的对方，发起一轮情境对练。",
    "请制作一份能点击翻开的 HTML 自测卡片文件。",
    "请发起一项能提交实际作品的项目验收。",
    "请出一道让我从多个环节里找出错误的题。",
    "请用逐题挑战模拟真实情境，预先给一组固定问题，围绕当前节点出两到三问。",
  ];
  closeSheet();
  act("talk", prompts[i]);
}
function coachHelp() {
  sheet(
    "想怎么练？",
    `<button class="choice" onclick="helpAt(0)">${icon("spark")}换个例子</button><button class="choice" onclick="helpAt(1)">${icon("growth")}拆成更小的步骤</button><button class="choice" onclick="helpAt(2)">${icon("map")}先补一项基础</button>`,
  );
}
function helpAt(i) {
  closeSheet();
  const requests = [
    "请换一个生活中的例子，别直接告诉我答案。",
    "请检查地图，把这一步拆成更小的练习，保留后面的安排。",
    "请检查先修关系，找出我可能缺的基础并插入一个补练。如果不清楚我卡在哪里，先问我。",
  ];
  act("talk", "我卡在「" + node().title + "」。" + requests[i]);
}
function startSkill(i) {
  const entry = s.practice_shortcuts?.[i];
  if (!entry) return;
  if (s.pending || s.exercise) return toast("请先完成或暂停当前练习");
  closeSheet();
  act("talk", entry.command);
}
function chatPhotoCapture() {
  if (!accepts("photo")) return;
  closeSheet();
  const input = document.createElement("input"), target = basket();
  input.type = "file";
  input.accept = "image/*";
  input.setAttribute("capture", "environment");
  input.onchange = () => attach(input.files, target);
  input.click();
}
function chatAttachmentMenu() {
  const items = [
    ["photo", "照片", "photo"], ["folder", "文件", "docs"],
    ["wave", "音频", "sound"], ["film", "视频", "film"],
  ];
  return `<div class="uploadTools">${items.filter(([, , kind]) => accepts(kind)).map(([symbol, label, kind]) =>
    `<button type="button" onclick="choose('${kind}')">${icon(symbol, 22)}${label}</button>`
  ).join("")}${accepts("photo") ? `<button type="button" onclick="chatPhotoCapture()">${icon("camera", 22)}拍摄</button>` : ""}
    <button type="button" onclick="recordVoice()">${icon("mic", 22)}录音</button>
    ${typeof choosePracticeRecord === "function" ? `<button type="button" onclick="choosePracticeRecord()">${icon("quote",22)}引用练习记录</button>` : ""}</div>`;
}
function toolsMenu() {
  const ex = s.exercise, last = s.history.at(-1);
  const canChallenge = s.current && !ex?.review && ex?.kind !== "dialogue";
  const followUp = !s.letter && !last?.skill_result && last?.outcome && !last.bridge && last.scope &&
    last.scope === s.scopes?.[last.node] && (!ex || last.outcome === "retry");
  const challengeNames = ["挑战这一关", "步骤重排", "情境对练", "翻卡自测", "提交作品", "找错挑战", "逐题挑战"];
  const row = (symbol, label, action) =>
    `<button type="button" class="chatMenuRow" aria-label="${esc(label)}" onclick="${action}">${icon(symbol, 21)}${esc(label)}</button>`;
  const practice = [
    s.current && !ex ? row("chat", "临场对练", "startLive(false)") : "",
    s.plan ? row("target", "反复练习", "historyRehearsalMenu()") : "",
    conversationRecentAnswer() ? row("history", "最近一次有效作答", "openRecentAnswer()") : "",
    typeof studySessionEntry === "function" ? studySessionEntry() : "",
    typeof projectEntry === "function" ? projectEntry() : "",
    canChallenge ? row("flag", "挑战这一关", "quick(0)") : "",
    s.current && !ex?.review ? row("lamp", "我卡住了", "closeSheet();coachHelp()") : "",
  ].join("");
  closeSheet();
  sheet(
    "更多工具",
    `<div class="chatMenu">
      <section aria-label="发送附件">${chatAttachmentMenu()}</section>
      <section aria-label="练习"><div class="chatMenuGrid">${practice}</div>
        <details><summary>${icon("folder",20)}更多练法</summary><div class="chatMenuGrid">
          ${(s.practice_shortcuts || []).map(({case: key}, i) => {
            const item = {defense:["chat","模拟答辩"], points:["target","百分点"], relative:["target","增长率"], rhythm:["clock","节拍诊断"]}[key];
            return item ? row(item[0], item[1], "startSkill(" + i + ")") : "";
          }).join("")}
          ${followUp ? row("chat", last.outcome === "assisted" ? "换个情境独立试" : "围绕这次回答追问", "startLive(true)") : ""}
          ${canChallenge ? challengeNames.slice(1).map((label, i) => row(["list","chat","book","paper","search","flag"][i], label, `quick(${i + 1})`)).join("") : ""}
          ${!ex ? (last?.suggestions || []).map((label, i) => row("chat", label, `closeSheet();suggest(${i})`)).join("") : ""}
          ${workshopLink(s.guide)}${row("clock", "训练室", "closeSheet();lab()")}
        </div></details></section>
      <details><summary>${icon("tune",20)}对话设置</summary>
        <button type="button" class="chatMenuRow chatToggle" aria-label="深度思考" aria-pressed="${deep}" onclick="deep=!deep;this.setAttribute('aria-pressed',deep)">${icon("brain", 18)}深度思考<span><i></i></span></button>
        <button type="button" class="chatMenuRow chatToggle" aria-label="联网" aria-pressed="${online}" onclick="online=!online;this.setAttribute('aria-pressed',online)">${icon("globe", 18)}联网<span><i></i></span></button>
        ${s.previous && !ex?.review && ex?.kind !== "dialogue" ? row("back", "撤销路线调整", "closeSheet();act('undo')") : ""}
      </details>
    </div>`,
  );
}
async function act(
  command,
  text,
  reviewNode = null,
  resourceNode = null,
  extendRoute = false,
  options = {},
) {
  if (busy) return toast("请等待上一轮完成");
  if (historyPending(cid).length) {
    if (command === "talk" && text === undefined) return historyTryComposerRetry();
    return historyOpenPending();
  }
  const submit = command === "submit",
    v = view, owner = token,
    practiceOwner = account?.name, previousExercise = s.exercise?.id,
    old = cid,
    readingPosition = command === "talk" ? conversationPosition() : null;
  const input =
    text ??
    (command === "talk"
      ? $("#text")?.value
      : submit
        ? $("#answer")?.value
        : "") ??
    "";
  if (input.length > 8000) {
    toast("消息超过 8000 字，请精简后发送。草稿已保留。");
    $("#text")?.focus();
    return;
  }
  const pendingFiles =
    submit || (command === "talk" && text === undefined)
      ? basket().slice()
      : [];
  if (command === "talk" && !input.trim() && !pendingFiles.length) return;
  const data = {
    request_id: launchId(),
    revision: s.revision,
    command,
    text: input,
    search: command === "talk" && online ? null : false,
    thinking: deep,
    coach_loop: command === "talk" && deep,
    quote_id: command === "talk" && text === undefined ? quoteId : null,
  };
  if (command === "talk" && text === undefined &&
      ($("#text")?.dataset.topic || $("#text")?.dataset.resourceNode)) {
    const field = $("#text"), key = field.dataset.resourceNode || field.dataset.topic;
    let binding;
    try { binding = JSON.parse(sessionStorage.getItem("mapTopic:" + cid) || "null"); } catch {}
    if (!binding || binding.id !== key || binding.scope !== s.scopes?.[key])
      return toast("节点范围已变化，请重新选择节点后发送。草稿已保留。");
    if (field.dataset.resourceNode === key && binding.kind === "resource") resourceNode = key;
    else data.topic_node = key;
  }
  if (submit)
    Object.assign(data, {
      picks: attempt.picks,
      exercise_id: s.exercise.id,
      helped: $("#helped").checked,
    });
  if (submit && s.exercise.kind === "scenario") {
    if (attempt.responses.some((x) => !x.trim())) return toast("请完成每一问");
    data.responses = attempt.responses;
    data.text = "";
  }
  if (options.letter) data.letter_id = options.letter;
  if (command === "interview" && options.anchor)
    data.anchor_id = options.anchor;
  if (["end_dialogue", "end_review", "hint"].includes(command))
    data.exercise_id = s.exercise.id;
  if (options.hintLevel) data.hint_level = options.hintLevel;
  if (options.rehearsal) data.rehearsal = options.rehearsal;
  if (submit && s.exercise.kind === "dialogue") {
    if (!input.trim() && !pendingFiles.length)
      return toast(s.exercise.case_kind ? "写下回答" : "写下回答，或附上作品");
    if (options.wrap) data.wrap = true;
  }
  if (extendRoute) data.extend_route = true;
  if (reviewNode) data.review_node = reviewNode;
  if (resourceNode) {
    if (!online) return toast("请先打开联网");
    data.resource_node = resourceNode;
    data.search = true;
  }
  busy = true;
  const operation = conversationOperation = { view: v, coach: old };
  const typing = command === "talk" && text === undefined ? $("#text") : null;
  if (typing) {
    conversationCapture(true);
    typing.value = "";
    typing.style.height = "";
  }
  let pending;
  if (!submit && (input || pendingFiles.length) && $(".conversation")) {
    const main = $("main");
    const files = pendingFiles.map(f =>
      `<div class="file pendingFile">${fileBadge(f)}</div>`,
    ).join("");
    const message = files + (input ? `<div class="mine">${esc(input)}</div>` : "");
    main.insertAdjacentHTML("beforeend", chatMessage(message, true));
    pending = main.lastElementChild;
    bottom();
  }
  const frozen = [...app.querySelectorAll("button,input,textarea")].filter(
    (el) =>
      el !== typing && !el.disabled &&
      (!el.closest("header") || el.getAttribute("aria-label") !== "返回私教"),
  );
  frozen.forEach((el) => (el.disabled = true));
  if(typing)Island.fly($(".chatComposer .send"));
  const stopProgress = conversationLiveProgress(command, data.request_id, v, old);
  const recoveryContext = {
    command, input, typing: !!typing, exerciseId: submit ? data.exercise_id : null,
    notebookEntry: typing ? $(".notebook")?.dataset.entry || null : null,
    anchor: readingPosition,
    exercise: submit ? { id: s.exercise?.id, title: s.exercise?.title,
      prompt: s.exercise?.prompt, items: s.exercise?.items } : null,
    closingExercise: ["end_dialogue", "end_review", "skip"].includes(command) ? previousExercise : null,
    attempt: submit ? attemptDraftSnapshot(s.exercise) : null
  };
  try {
    if (pendingFiles.length) {
      data.files = await Promise.all(pendingFiles.map(encodeUpload));
      if (v !== view || cid !== old) return;
    }
    const result = await postRecoverable(old, "turn", data, recoveryContext);
    const completedStages = stopProgress();
    const completedTurn = result.history?.at(-1);
    if (completedTurn && completedStages.length) {
      completedTurn.steps = [...new Set([...(completedTurn.steps || []), ...completedStages])];
    }
    if (token === owner && typing && account) conversationComplete(old, input, data.quote_id, pendingFiles.length > 0);
    if (previousExercise && command !== "hint" && command !== "interview" &&
        previousExercise !== result.exercise?.id)
      clearAttemptDraft(previousExercise, old, practiceOwner);
    if (v !== view || cid !== old) {
      if (typing && sessionStorage.getItem("draft:" + old) === input)
        sessionStorage.removeItem("draft:" + old);
      return;
    }
    if (s.mail || s.letter) {
      result.mail = [...(s.mail || [])];
      if (s.letter && !result.mail.some((l) => l.id === s.letter.id))
        result.mail.push(s.letter);
    }
    s = result;
    if (command === "talk" && text === undefined) {
      if (!typing?.value) {
        quoteId = null; quoteExcerpt = "";
        sessionStorage.removeItem("draft:" + cid);
        sessionStorage.removeItem("mapTopic:" + cid);
      }
      notebookDraftRemove(recoveryContext.notebookEntry);
    }
    if (data.files && !submit) attachment = [];

    if (attempt.id !== s.exercise?.id ||
        (s.exercise && attempt.scope !== practiceAttemptScope(s.exercise))) attempt = {};
    if (s.exercise && ((command === "hint" && s.exercise.id === data.exercise_id) ||
        (command === "rehearse" && s.revision === data.revision + 1))) {
      exercise();
      if (command === "hint") $("#questionHints")?.focus();
    } else if (
      s.exercise?.kind === "dialogue" &&
      (command === "interview" || (command === "talk" && s.exercise.case_kind && s.history.at(-1)?.issued) || (submit && !s.history.at(-1)?.resumed))
    )
      exercise();
    else {
      chat(readingPosition);
      revealReply(result.history.at(-1)?.id);
    }
  } catch (e) {
    if (typing?.isConnected) {
      const newer = typing.value;
      typing.value = newer && newer !== input ? input + "\n" + newer : input;
      draftText(typing);
    }
    if (v === view && old === cid && e.recovery) {
      if (typing && e.status >= 500 && e.recovery.status === "absent" && e.recovery.state) {
        historyInlinePending();
        toast(e.message);
      } else showRequestRecovery(e.recovery.entry, e.recovery);
    } else if (v === view && old === cid && submit && e.latest &&
        e.latest.exercise?.id !== data.exercise_id) {
      const entry = await recoverySave(old, data, { ...recoveryContext, suffix: "turn", rejected: true });
      if (v === view && old === cid) {
        if (e.latest.revision >= s.revision) s = e.latest;
        chat();
        historyDetachedDraft(entry, s);
      }
    } else {
      if (v === view && old === cid && e.latest && e.latest.revision >= s.revision) {
        const same = s.exercise?.id === e.latest.exercise?.id;
        s = e.latest;
        if ($(".conversation")) chat(readingPosition);
        else if (!same && $(".livePage, .exercisePage, .trialPage")) chat(readingPosition);
      }
      historyShowError(e, old);
    }
    if (v === view && old === cid && e.file_errors?.length)
      showFileErrors(e.file_errors, pendingFiles);
  } finally {
    if (conversationOperation === operation) { conversationOperation = null; busy = false; }
    stopProgress();
    frozen.forEach((el) => (el.disabled = false));
    pending?.remove();
  }
}
function exercise() {
  const x = s.exercise;
  if (attempt.id !== x.id || attempt.scope !== practiceAttemptScope(x)) attempt = resumeAttempt(x);
  if (x.kind === "scenario") return caseChallenge(x);
  if (x.kind === "dialogue") {
    livePractice(x);
    $(".livePaper")?.insertAdjacentHTML("afterbegin", practiceMapLink(x.node));
    return;
  }
  const opts = ["choice", "multiple", "diagnose", "order"].includes(x.kind);
  const helped = x.assisted || attempt.helped;
  const progress = x.rehearsal
    ? ""
    : `<div><div class="level">${x.review ? "复习 · " + esc(node(x.node)?.title) : "第 " + (s.done.length + 1) + " 关"}</div><progress value="${s.done.length}" max="${s.route.length}"></progress></div>`;
  const hints = x.rehearsal && !opts
    ? (x.hint ? questionHints(x) : hintButton(1))
    : "";
  page(
    head(x.rehearsal ? "固定练习" : labels[x.kind], "chat()") +
      `<main class="stack${x.rehearsal ? " rehearsalPage" : ""}">${progress}<h2>${esc(x.title)}</h2>${practiceMapLink(x.node)}<div class="reply">${rich(x.prompt)}</div>
 ${opts || !x.criteria.length ? "" : `<details class="moreInfo"><summary>练习标准</summary><ul>${x.criteria.map(c=>"<li>"+esc(c)+"</li>").join("")}</ul></details>`}${hints}
 ${opts ? '<div id="options"></div>' : ""}
 <textarea id="answer" aria-label="${opts ? "补充理由" : "练习作答"}" class="answer" maxlength="8000" placeholder="${opts ? "补充理由（可选）" : "写下回答"}" oninput="attempt.text=this.value;saveAttempt()">${esc(attempt.text)}</textarea>
 <div class="actions answerMedia"><button onclick="choose()">${icon("paper",19)}附上作品</button><button onclick="recordVoice()">${icon("mic",19)}录音作答</button></div><div id="attached"></div>
 <label class="flex"><input id="helped" style="flex:0 0 auto" type="checkbox" onchange="attempt.helped=this.checked;saveAttempt()" ${helped ? "checked" : ""} ${x.assisted ? "disabled" : ""}>我借助了提示</label>
 <button class="primary" onclick="act('submit')">提交给私教</button><button class="quiet" onclick="act('${x.review ? "end_review" : "skip"}')">${x.rehearsal ? "结束练习" : x.review ? "结束复习" : "暂时跳过"}</button></main>`,
  );
  if (opts) drawOptions();
  showFile();
}
function drawOptions() {
  const x = s.exercise;
  const list = $("#options");
  // Only the learner can set the sequence. Enabling drag never fills a blank.
  const sequence = x.kind === "order";
  const many = x.kind === "multiple";
  const quiet = matchMedia("(prefers-reduced-motion: reduce)");
  const rows = x.items.map((item,i) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "choice";
    button.dataset.item = i;
    button.innerHTML = `<i class="badge"></i><span>${esc(item)}</span><i class="pickMark" aria-hidden="true">${icon("ok",18)}</i>`;
    button.onclick = e => {
      if (e.target.closest(".moveGrip")) return;
      const selected = attempt.picks;
      if (selected.includes(i)) selected.splice(selected.indexOf(i),1);
      else if (many || sequence) selected.push(i);
      else attempt.picks = [i];
      saveAttempt();
      render(i);
    };
    if (sequence) button.onkeydown = e => {
      if (!complete() || !["ArrowDown","ArrowUp"].includes(e.key)) return;
      e.preventDefault();
      const from=attempt.picks.indexOf(i);
      move(i,from + (e.key==="ArrowDown"?1:-1));
    };
    return button;
  });
  const complete=()=>sequence && attempt.picks.length===rows.length;
  function move(item,to,positions){
    const picks=attempt.picks,from=picks.indexOf(item);
    if (!complete() || from<0 || from===to || to<0 || to>=rows.length) return;
    picks.splice(from,1);
    picks.splice(to,0,item);
    saveAttempt();
    render(item,positions);
  }
  function render(clicked,positions){
    const before = positions || rows.map(b=>b.getBoundingClientRect().top);
    const ready=complete();
    const focused = document.activeElement;
    const order = ready ? attempt.picks : rows.map((b,i)=>i);
    list.classList.toggle("orderReady", ready);
    order.forEach((i,slot)=>{
      const b=rows[i], n=attempt.picks.indexOf(i);
      if (list.children[slot]!==b) list.insertBefore(b,list.children[slot]||null);
      b.classList.toggle("selected",n>=0);
      b.setAttribute("aria-pressed",String(n>=0));
      b.querySelector(".badge").textContent = sequence ? (n<0?"·":n+1) : String.fromCharCode(i+65);
      const mark=b.querySelector(".pickMark");
      if (ready !== mark.classList.contains("moveGrip")) {
        mark.classList.toggle("moveGrip",ready);
        mark.innerHTML=icon(ready?"grip":"ok",20);
      }
      if (ready) b.setAttribute("aria-keyshortcuts","ArrowUp ArrowDown");
      else b.removeAttribute("aria-keyshortcuts");
    });
    if (rows.includes(focused)) focused.focus({preventScroll:true});
    if (clicked==null || quiet.matches) return;
    rows.forEach((b,i)=>{
      const dy=before[i]-b.getBoundingClientRect().top;
      if (dy) b.animate([{translate:"0 "+dy+"px"},{translate:"0 0"}],
        {duration:390,easing:"cubic-bezier(.22,.8,.25,1)"});
    });
    if (!sequence && attempt.picks.includes(clicked)) {
      rows[clicked].querySelector(".pickMark").animate([
        {transform:"translate(-12px,0) scale(.65)",opacity:0},
        {transform:"translate(-5px,-6px) scale(.85,1.2)",offset:.5,opacity:1},
        {transform:"translateY(2px) scale(1.15,.8)",offset:.8},
        {transform:"none"}
      ],{duration:400,easing:"ease-in-out"});
    }
  }
  render();
  if (sequence) bindOrderGrip(list,move,quiet);
}
function memory() {
  const row = (glyph,title,action,value="") => `<button class="coachPick" onclick="${action}">
    ${icon(glyph,21)}<strong>${title}</strong>${value ? `<span>${esc(value)}</span>` : ""}${icon("next",16)}</button>`;
  sheet("私教记忆", `<div class="coachMenu">
    <button class="portraitRow" onclick="choosePortrait()">${portraitOf(s,48)}<strong>更换头像</strong>${icon("next",16)}</button>
    ${identityPanel()}
    ${s.plan ? row("bell","私教来信","editRoutine()",routineLine(s.routine))+
      row("branches","学习调整","openAdjustments()")+row("book","学习记忆","coachRecall()") : ""}
    ${row("tune","学习偏好","openPreferenceScopes()")}
    ${Object.keys(s.notes || {}).length ? row("pen","我的笔记","notebook()") : ""}
    ${row("refresh","刷新对话","enter(cid)")}
    <div class="coachManage">${manageActions(s)}</div></div>`);
}
async function openPreferenceScopes() {
  const coach = cid, owner = token, v = view;
  if (!coach) return;
  closeSheet(); sheet("学习偏好", '<p role="status">正在读取…</p>');
  const panel = $(".sheet");
  try {
    const [profile, state] = await Promise.all([api("coaches"), api("coaches/" + encodeURIComponent(coach))]);
    if (!panel.isConnected || owner !== token || coach !== cid || v !== view) return;
    account.profile = profile.profile;
    closeSheet();
    sheet("学习偏好", `<section><h3>全局偏好</h3><p>${esc(profile.profile.preference || "尚未填写")}</p>
      <button class="choice" id="editGlobalPref">${icon("pen",18)}编辑全局偏好</button></section>
      <section><h3>${esc(state.name)}的偏好</h3><p>${esc(state.personal || "继承全局偏好")}</p>
      <button class="choice" id="editCoachPref">${icon("chat",18)}用对话调整</button>
      ${state.personal ? '<button class="choice" id="inheritPref">恢复全局偏好</button>' : ""}</section>`);
    $("#editGlobalPref").onclick = () => editGlobalPreference(profile.profile, coach);
    $("#editCoachPref").onclick = () => { closeSheet(); seedDraft("我希望你以后这样带我："); };
    if ($("#inheritPref")) $("#inheritPref").onclick = () => {
      closeSheet(); sheet("恢复全局偏好？", `<p>只清除${esc(state.name)}的专属偏好。全局偏好和学习记录保留。</p>
        <button class="lite" onclick="closeSheet()">取消</button><button class="primary" id="confirmInherit">确认恢复</button>`);
      $("#confirmInherit").onclick = async () => {
        if (cid !== coach || token !== owner || view !== v) return;
        closeSheet(); await act("inherit");
      };
    };
  } catch (error) {
    if (panel.isConnected && owner === token && v === view) {
      closeSheet(); sheet("学习偏好", `<p role="alert">${esc(error.message)}</p><button id="retryPref">重新读取</button>`);
      $("#retryPref").onclick = openPreferenceScopes;
    }
  }
}
function editGlobalPreference(profile, coach) {
  closeSheet(); sheet("全局偏好", `<form id="globalPrefForm">
    <textarea aria-label="全局偏好" maxlength="100" class="answer">${esc(profile.preference || "")}</textarea>
    <p role="alert"></p><button class="primary">保存</button></form>`);
  const form = $("#globalPrefForm"), owner = token, v = view;
  form.onsubmit = async event => {
    event.preventDefault();
    const button = form.querySelector("button"), text = form.querySelector("textarea").value.trim();
    if (button.disabled) return;
    button.disabled = true;
    try {
      const latest = (await api("coaches")).profile;
      if (!form.isConnected || token !== owner || view !== v || cid !== coach) return;
      if ((latest.preference || "") !== (profile.preference || "")) {
        form.querySelector("[role=alert]").textContent = "全局偏好已变化，请重新读取后核对。";
        return;
      }
      const result = await api("preferences", { preference: text, weekly: latest.weekly || 4 });
      if (!form.isConnected || token !== owner || view !== v) return;
      account.profile = result; closeSheet(); await openPreferenceScopes();
    } catch (error) {
      if (form.isConnected) form.querySelector("[role=alert]").textContent = error.message + "。请先重新核对全局偏好。";
    } finally { button.disabled = false; }
  };
}
async function logout() {
  const owner = token;
  clearSession();
  login();
  if (!owner) return;
  // Never leave an authenticated view on screen while waiting for the network.
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 10000);
  try {
    const response = await fetch("/api/logout", {
      method: "POST", headers: {Authorization: "Bearer " + owner},
      signal: controller.signal, keepalive: true,
    });
    if (!response.ok && response.status !== 401) throw new Error();
  } catch {
    if (!token) toast("已退出本机，服务器未确认注销");
  } finally {
    clearTimeout(timeout);
  }
}
window.addEventListener("storage", event => {
  if ((event.key === "atlasToken" || event.key === null) && token && localStorage.atlasToken !== token) {
    clearSession();
    login();
  }
});
async function boot() {
  const owner = token;
  $("#notice").hidden = true;
  page(`<main class="startup" aria-busy="true"><h1>AtlasMind</h1>
    <div role="status" aria-label="正在加载">${icon("refresh",26)}</div></main>`);
  const screen = $(".startup");
  try {
    if (!cfg) cfg = await api("config");
    if (!screen.isConnected || owner !== token) return;
    if (!token) {
      window.lessonNotices?.clear();
      login();
      return;
    }
    await home();
    if (token !== owner || !$(".inbox")) return;
    await mapOpenLocation();
    if (token === owner) window.lessonNotices?.event("boot");
  } catch (error) {
    if (token !== owner) return;
    if (!screen.isConnected) return toast(error.message);
    screen.setAttribute("aria-busy","false");
    screen.innerHTML = `<h1 role="alert">${cfg ? "私教列表加载失败" : "暂时无法连接"}</h1>
      <button class="primary" onclick="boot()">${icon("refresh",19)}重新加载</button>
      ${owner ? '<button class="lite" onclick="logout()">退出登录</button>' : ""}`;
  }
}
boot();

function backInAtlas() {
  if (window.AtlasReading?.back()) return true;
  const field = $("#text");
  if (field && document.activeElement === field && (field.dataset.composing ||
      (window.visualViewport && window.innerHeight - window.visualViewport.height > 100))) {
    field.blur();
    conversationFlush();
    return true;
  }
  const control =
    $(".sheet .ic") ||
    $('header [aria-label="返回"]') ||
    $('header [aria-label="返回私教"]');
  if (control) {
    if (!control.disabled) control.click();
    return true;
  }
  if ($("nav") && !$("nav button:first-child").classList.contains("on")) {
    home();
    return true;
  }
  return false;
}
// Each issued question has a server UUID. A temporary interview suspends its
// parent, so neither its writes nor its completion may overwrite the parent.
const PRACTICE_DRAFT_PREFIX = "practice:v2:";
function practiceDraftKey(id, coach = cid, owner = account?.name) {
  return owner && coach && id ? PRACTICE_DRAFT_PREFIX + JSON.stringify([owner, coach, id]) : null;
}
function practiceAttemptScope(x) {
  return JSON.stringify([x.kind, x.node, x.case_kind, x.path?.length || 0, x.path?.at(-1)?.turn]);
}
function attemptDraftSnapshot(x, value = attempt) {
  const { picks, text, helped, responses, round } = value;
  return {
    id: x.id, scope: practiceAttemptScope(x), picks: [...(picks || [])],
    text: text ?? "", helped: !!helped,
    ...(Array.isArray(responses) ? { responses: [...responses], round } : {}),
  };
}
function readAttemptDraft(store, key) {
  try { return JSON.parse(store.getItem(key)); } catch { return null; }
}
function clearAttemptDraft(id, coach = cid, owner = account?.name) {
  const key = practiceDraftKey(id, coach, owner);
  if (!key) return;
  try { localStorage.removeItem(key); } catch {}
  try {
    sessionStorage.removeItem(key);
    const legacy = "practice:" + coach;
    if (readAttemptDraft(sessionStorage, legacy)?.id === id) sessionStorage.removeItem(legacy);
  } catch {}
}
function clearPracticeDraftsForOwner(owner, coach = null) {
  if (!owner) return;
  for (const store of [localStorage, sessionStorage]) {
    for (const key of Object.keys(store)) {
      if (!key.startsWith(PRACTICE_DRAFT_PREFIX)) continue;
      try {
        const [user, tutor] = JSON.parse(key.slice(PRACTICE_DRAFT_PREFIX.length));
        if (user === owner && (!coach || tutor === coach)) store.removeItem(key);
      } catch {}
    }
  }
}
function practiceAttemptFrom(x, cached, legacy = false) {
  if (!x?.id || cached?.id !== x.id) return null;
  const scope = practiceAttemptScope(x);
  if (cached.scope !== scope && !(legacy && cached.scope === undefined)) return null;
  const items = x.items || [], { picks, text, helped, responses, round } = cached;
  if (typeof text !== "string" || !Array.isArray(picks) ||
      new Set(picks).size !== picks.length ||
      !picks.every(n => Number.isInteger(n) && n >= 0 && n < items.length)) return null;
  const result = { id: x.id, scope, picks: [...picks], text, helped: helped === true };
  if (x.kind === "scenario") {
    if (!Array.isArray(responses) || responses.length !== items.length ||
        !responses.every(answer => typeof answer === "string") ||
        !Number.isInteger(round) || round < 0 || round >= items.length) return null;
    result.responses = [...responses];
    result.round = round;
  }
  return result;
}
function saveAttempt() {
  const x = s?.exercise, key = practiceDraftKey(x?.id);
  if (!key || attempt.id !== x.id || attempt.scope !== practiceAttemptScope(x)) return;
  const json = JSON.stringify(attemptDraftSnapshot(x));
  try {
    localStorage.setItem(key, json);
  } catch {
    // Do not resurrect a previous persistent answer after a failed edit or clear.
    try { localStorage.removeItem(key); } catch {}
    try { sessionStorage.setItem(key, json); }
    catch { toast("当前页面无法暂存答案"); return; }
    if (!attempt.storageWarning) toast("答案仅保留在当前页面，退出应用可能丢失");
    attempt.storageWarning = true;
    return;
  }
  try { sessionStorage.removeItem(key); } catch {}
  delete attempt.storageWarning;
}
function resumeAttempt(x) {
  const empty = { id: x.id, scope: practiceAttemptScope(x), picks: [], text: "", helped: false };
  const key = practiceDraftKey(x.id);
  if (!key) return empty;
  const cached = readAttemptDraft(sessionStorage, key) ?? readAttemptDraft(localStorage, key);
  if (cached) return practiceAttemptFrom(x, cached) || empty;
  // Upgrade the old tab-only draft only for the signed-in coach and exact question.
  const oldKey = "practice:" + cid;
  const legacy = practiceAttemptFrom(x, readAttemptDraft(sessionStorage, oldKey), true);
  if (legacy) {
    attempt = legacy;
    saveAttempt();
    try { sessionStorage.removeItem(oldKey); } catch {}
  }
  return legacy || empty;
}
