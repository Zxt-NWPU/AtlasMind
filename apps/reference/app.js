let token = localStorage.atlasToken,
  account,
  cfg,
  cid,
  s,
  busy = false,
  search = false,
  attachment = null,
  attempt = {},
  view = 0,
  timer;
const labels = {
  choice: "单选",
  multiple: "多选",
  order: "步骤重排",
  diagnose: "找出错处",
  roleplay: "情景对练",
  explain: "教给别人",
  project: "作品挑战",
};
const verdict = {
  pass: "本关通过",
  retry: "再练一次",
  assisted: "借助提示完成",
};
const rich = (x) => esc(x).replace(/\*\*([^*]+)\*\*/g, "<b>$1</b>");
function toast(text) {
  clearTimeout(timer);
  $("#notice").textContent = text;
  $("#notice").hidden = false;
  timer = setTimeout(() => ($("#notice").hidden = true), 4000);
}
async function api(path, data, blob = false) {
  const response = await fetch("/api/" + path, {
    method: data ? "POST" : "GET",
    headers: {
      Authorization: "Bearer " + (token || ""),
      "Content-Type": "application/json",
    },
    body: data ? JSON.stringify(data) : undefined,
  });
  if (!response.ok) {
    if (response.status === 401 && token) {
      clearSession();
      login();
    }
    let m = await response.json().catch(() => ({}));
    throw new Error(
      typeof m.detail === "string" ? m.detail : "连接失败，请稍后重试",
    );
  }
  return blob ? response.blob() : response.json();
}
function clearSession() {
  delete localStorage.atlasToken;
  token = null;
  account = null;
  cid = null;
  s = null;
  attempt = {};
  attachment = null;
  search = false;
  stopAudio();
  view++;
}
window.onunhandledrejection = (e) => {
  toast(e.reason?.message || "服务未连接");
};
function login(register = false) {
  page(`<main class="login"><div><h1>AtlasMind</h1><h2>${register ? "创建账号" : "欢迎回来"}</h2></div>
 <form class="stack flex" style="flex-direction:column;padding:0;align-items:stretch" onsubmit="authenticate(event,${register})">
 <label class="field"><small>昵称</small><input name="name" required minlength="2" maxlength="40" autocomplete="username" placeholder="至少 2 个字"></label>
 <label class="field"><small>密码</small><input type="password" name="password" required minlength="8" maxlength="128" autocomplete="${register ? "new-password" : "current-password"}" placeholder="至少 8 位"></label>
 <button class="primary">${register ? "注册并进入" : "登录"}</button></form>
 <button class="on" onclick="login(${!register})">${register ? "已有账号，去登录" : "第一次来，创建账号"}</button>
 <small>消息和选中的材料会发给 DeepSeek 处理。</small></main><div class="bottomArt" style="flex:0 0 auto">${sky(false)}</div>`);
}
async function authenticate(e, reg) {
  e.preventDefault();
  const r = await api(
    "auth/" + (reg ? "register" : "login"),
    Object.fromEntries(new FormData(e.target)),
  );
  token = localStorage.atlasToken = r.token;
  await home();
}
async function refresh() {
  account = await api("coaches");
}
async function home() {
  const id = ++view;
  stopAudio();
  await refresh();
  if (view !== id) return;
  cid = null;
  attachment = null;
  attempt = {};
  search = false;
  const rows = account.coaches
    .map(
      (p, i) =>
        `<button class="row" onclick="openCoach(${i})">${av(p.avatar, 57)}<span class="txt"><span class="line"><strong>${esc(p.name || "创建中")}</strong><small>${esc(p.goal || "探索目标")}</small><time>${new Date(p.updated * 1000).toLocaleDateString("zh-CN", { month: "numeric", day: "numeric" })}</time></span><span class="msg">${esc(p.last)}</span></span></button>`,
    )
    .join("");
  page(
    `<header class="main"><h1>私教</h1>${ic("add", "创建私教", "newCoach()")}</header><main>${rows || '<div class="entry stack"><h2>你想学会做什么？</h2><button class="primary" onclick="newCoach()">创建我的第一位私教</button></div>'}<div class="bottomArt">${sky(false)}</div></main>`,
    nav(0),
  );
}
async function newCoach() {
  if (busy) return;
  busy = true;
  try {
    const id = ++view;
    const c = await api("coaches", {});
    if (view === id) await enter(c.id);
  } finally {
    busy = false;
  }
}
async function openCoach(i) {
  await enter(account.coaches[i].id);
}
async function enter(id) {
  const v = ++view;
  const data = await api("coaches/" + id);
  if (v !== view) return;
  s = data;
  cid = id;
  attempt = {};
  attachment = null;
  search = false;
  chat();
}
function node(id = s.current) {
  return s.plan?.nodes.find((n) => n.id === id);
}
function lesson(r, i) {
  const sources = (r.sources || [])
    .map(
      (x, k) =>
        `<a href="${esc(x.url)}" rel="noopener noreferrer" target="_blank">[${k + 1}] ${esc(x.title)}</a>`,
    )
    .join("");
  return (
    (r.media
      ? `<button class="file" onclick="original(${i})">${icon("paper")}<span>${esc(r.media.name)}${r.media.transcript ? "<br>" + esc(r.media.transcript) : ""}</span></button>`
      : "") +
    (r.exercise
      ? `<details><summary>${esc(r.exercise.title)}</summary>${esc(r.exercise.prompt)}<div class="criteria">${r.exercise.criteria.map(esc).join(" · ")}</div><ol>${r.exercise.items.map((o) => "<li>" + esc(o) + "</li>").join("")}</ol></details>`
      : "") +
    (r.user ? `<div class="mine">${esc(r.user)}</div>` : "") +
    `<div>${r.outcome ? '<div class="level">' + verdict[r.outcome] + "</div>" : ""}<div class="reply">${rich(r.reply)}</div>
 <div class="tools"><button onclick="speak(${i},this)">朗读</button>${sources ? `<button onclick="sources(${i})">${r.sources.length} 份资料</button>` : ""}</div></div>` +
    (r.artifact
      ? `<button class="file" onclick="showDoc(${i})">${icon("book")}<span>${esc(r.artifact.title)}<small> .${r.artifact.kind}</small></span>${icon("next", 18)}</button>`
      : "")
  );
}
function sources(i) {
  const refs = s.history[i].sources;
  sheet(
    "参考资料",
    `<div class="linklist">${refs.map((x, k) => `<a href="${esc(x.url)}" target="_blank" rel="noopener noreferrer">[${k + 1}] ${esc(x.title)}</a><small>${esc(x.summary.slice(0, 130))}</small>`).join("")}</div>`,
  );
}
function chat() {
  closeSheet();
  stopAudio();
  const ex = s.exercise,
    last = s.history.at(-1),
    done = s.done.length;
  const top = s.plan
    ? `<button class="stage" onclick="mapView()">${icon("map", 17)}<span>${esc(node()?.title || "阶段完成")}</span>${done} / ${s.route.length}${icon("next", 16)}</button>`
    : "";
  let extra = "";
  if (s.pending)
    extra = `<section class="trial"><h3>换成这条路线吗？</h3><p>${esc(s.pending.goal)}</p><ol>${s.pending.nodes.map((n) => "<li>" + esc(n.title) + "</li>").join("")}</ol><div class="actions"><button onclick="act('cancel')">保留原路线</button><button class="primary" onclick="act('confirm')">确认更换</button></div></section>`;
  else {
    if (ex)
      extra += `<section class="trial"><div class="level">第 ${done + 1} 关 · ${labels[ex.kind]}</div><h3>${esc(ex.title)}</h3><p>${rich(ex.prompt)}</p><button class="primary" onclick="exercise()">进入挑战</button></section>`;
    else if (s.plan)
      extra += `<button class="card" onclick="mapView()"><div class="top"><small>学习路线</small><h3>${esc(s.plan.stage)}</h3></div>${sky(true)}<div class="link"><span>查看知识地图</span>${icon("next", 16)}</div></button>`;
    extra +=
      '<div class="actions">' +
      (s.previous ? "<button onclick=\"act('undo')\">撤销调整</button>" : "") +
      (s.current && !ex
        ? '<button onclick="quick(0)">挑战这一关</button>'
        : "") +
      (ex ? [] : last?.suggestions || [])
        .map((x, i) => `<button onclick="suggest(${i})">${esc(x)}</button>`)
        .join("") +
      "</div>";
  }
  page(
    `<header>${ic("back", "返回私教", "home()")}${s.name ? av(s.avatar, 36) : ""}<b>${esc(s.name || "创建私教")}</b>${ic("more", "私教记忆", "memory()")}</header>${top}<main class="chat">${s.history.map(lesson).join("") || '<div class="entry stack">' + sky(false) + "<h2>你希望自己能独立做成什么事？</h2><p>还没想好也可以，从最近一次卡住的地方说起。</p></div>"}${extra}</main>`,
    s.pending
      ? ""
      : `<div id="attached"></div><form class="flex composer" onsubmit="event.preventDefault();act('talk')">${ic("add", "更多工具", "toolsMenu()")}<div class="bar"><textarea id="text" rows="1" maxlength="8000" oninput="draftText(this)" placeholder="想说点什么…" aria-label="消息"></textarea><button aria-label="发送" class="ic">${icon("send", 21)}</button></div></form>`,
  );
  if ($("#text")) {
    $("#text").value = sessionStorage.getItem("draft:" + cid) || "";
    showFile();
  }
  bottom();
  const main = $("main"),
    reply = [...main.querySelectorAll(".reply")].at(-1);
  if (
    reply &&
    reply.getBoundingClientRect().top < main.getBoundingClientRect().top
  )
    main.scrollTop -=
      main.getBoundingClientRect().top - reply.getBoundingClientRect().top + 12;
}
function bottom() {
  const el = $("main");
  el.scrollTop = el.scrollHeight;
}
function draftText(el) {
  sessionStorage.setItem("draft:" + cid, el.value);
  el.style.height = "auto";
  el.style.height = Math.min(120, el.scrollHeight) + "px";
}
function suggest(i) {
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
  ];
  closeSheet();
  act("talk", prompts[i]);
}
function toolsMenu() {
  sheet(
    "一起练习",
    `<div class="actions">${s.current ? ["挑战这一关", "步骤重排", "情境对练", "翻卡自测", "提交作品", "找错挑战"].map((k, i) => `<button onclick="quick(${i})">${k}</button>`).join("") : ""}</div>
 <p><button class="choice" onclick="choose()">${icon("paper")}选择图片、录音或文档</button><button class="choice" onclick="recordVoice()">录一段语音</button><button class="choice" onclick="search=!search;closeSheet();showFile()">${search ? "关闭本次指定搜索" : "下一条消息联网查资料"}</button></p>`,
  );
}
async function act(command, text) {
  if (busy) return toast("请等待上一轮完成");
  const submit = command === "submit",
    v = view,
    old = cid;
  const input =
    text ??
    (command === "talk"
      ? $("#text")?.value
      : submit
        ? $("#answer")?.value
        : "") ??
    "";
  if (command === "talk" && !input.trim() && !attachment) return;
  const data = {
    request_id: crypto.randomUUID().replaceAll("-", ""),
    revision: s.revision,
    command,
    text: input,
    search: command === "talk" && search,
  };
  if (submit)
    Object.assign(data, {
      picks: attempt.picks,
      exercise_id: s.exercise.id,
      helped: $("#helped").checked,
    });
  if ((command === "talk" || submit) && attachment) data.file = attachment;
  busy = true;
  if (input && !submit) {
    $("main").insertAdjacentHTML(
      "beforeend",
      '<div class="mine pending">' + esc(input) + "</div>",
    );
    bottom();
  }
  const frozen = [...app.querySelectorAll("button,input,textarea")].filter(
    (el) =>
      !el.closest("header") || el.getAttribute("aria-label") !== "返回私教",
  );
  frozen.forEach((el) => (el.disabled = true));
  app.insertAdjacentHTML(
    "beforeend",
    '<div class="wait" role="status">' +
      (search
        ? "正在检索资料…"
        : submit
          ? "正在对照验收要求…"
          : "私教正在思考…") +
      "</div>",
  );
  try {
    const result = await api("coaches/" + old + "/turn", data);
    if (v !== view && cid !== old) return;
    s = result;
    if (command === "talk" && text === undefined)
      sessionStorage.removeItem("draft:" + cid);
    if (data.file) attachment = null;
    search = false;
    attempt = {};
    chat();
  } catch (e) {
    toast(e.message);
  } finally {
    busy = false;
    frozen.forEach((el) => (el.disabled = false));
    $(".pending")?.remove();
    if (v !== view && token && !cid && $("nav")) await home();
    $(".wait")?.remove();
  }
}
function exercise() {
  const x = s.exercise;
  if (attempt.id !== x.id)
    attempt = { id: x.id, picks: [], text: "", helped: false };
  const opts = ["choice", "multiple", "diagnose", "order"].includes(x.kind);
  page(
    head(labels[x.kind], "chat()") +
      `<main class="stack"><div><div class="level">第 ${s.done.length + 1} 关</div><progress value="${s.done.length}" max="${s.route.length}"></progress></div><h2>${esc(x.title)}</h2><div class="reply">${rich(x.prompt)}</div>${opts ? "" : '<div class="criteria">' + x.criteria.map(esc).join(" · ") + "</div>"}
 ${opts ? (x.kind === "order" ? "<small>依次点选排列，再点一次可移出</small>" : "") + '<div id="options"></div>' : ""}
 <textarea id="answer" class="answer" maxlength="8000" placeholder="${opts ? "补充理由（可选）" : "说说你的回答，或附上作品"}" oninput="attempt.text=this.value">${esc(attempt.text)}</textarea>
 <div class="actions"><button onclick="choose()">附上作品</button><button onclick="recordVoice()">录音作答</button></div><div id="attached"></div>
 <label class="flex"><input id="helped" style="flex:0 0 auto" type="checkbox" onchange="attempt.helped=this.checked" ${attempt.helped ? "checked" : ""}>我借助了提示</label>
 <button class="primary" onclick="act('submit')">提交给私教</button><button class="quiet" onclick="act('skip')">暂时跳过</button></main>`,
  );
  if (opts) drawOptions();
  showFile();
}
function drawOptions() {
  const x = s.exercise;
  $("#options").innerHTML = x.items
    .map((item, i) => {
      const n = attempt.picks.indexOf(i);
      return `<button class="choice ${n >= 0 ? "selected" : ""}" onclick="pick(${i})"><i class="badge">${x.kind === "order" ? (n < 0 ? "·" : n + 1) : String.fromCharCode(i + 65)}</i><span>${esc(item)}</span>${n >= 0 ? icon("ok", 18) : ""}</button>`;
    })
    .join("");
}
function pick(i) {
  const a = attempt.picks;
  if (a.includes(i)) a.splice(a.indexOf(i), 1);
  else if (["multiple", "order"].includes(s.exercise.kind)) a.push(i);
  else attempt.picks = [i];
  drawOptions();
}
function memory() {
  sheet(
    "私教记忆",
    `<p>${esc(s.personal || account.profile.preference || "还在了解你的偏好")}</p>${s.personal ? '<button class="lite" onclick="act(\'inherit\')">恢复全局偏好</button>' : ""}<button class="choice" onclick="enter(cid)">重新读取会话</button>`,
  );
}
async function growth() {
  await refresh();
  page(
    '<header class="main"><h1>成长</h1></header><main class="stack">' +
      (account.coaches
        .map(
          (r, i) =>
            `<button class="choice" onclick="portfolio(${i})">${av(r.avatar, 44)}<span>${esc(r.goal || "探索中")}<small>${r.done} / ${r.total} 关</small></span>${icon("next")}</button>`,
        )
        .join("") || "<p>创建私教后，作品会留在这里。</p>") +
      "</main>",
    nav(1),
  );
}
async function portfolio(i) {
  const id = account.coaches[i].id,
    data = await api("coaches/" + id);
  cid = id;
  s = data;
  page(
    head("我的作品", "growth()") +
      '<main class="chat">' +
      (s.history
        .map((r, i) =>
          r.artifact || r.exercise || r.media ? lesson(r, i) : "",
        )
        .join("") || "<p>还没有提交过作品。</p>") +
      '<button class="primary" onclick="chat()">回到对话</button></main>',
  );
}
async function me() {
  await refresh();
  const p = account.profile;
  page(
    '<header class="main"><h1>我的</h1></header><main class="stack"><h2>' +
      esc(account.name) +
      "</h2><h3>全局学习偏好</h3><p>" +
      esc(p.preference || "从对话中逐步了解") +
      "</p><h3>练习记录</h3>" +
      ((p.evidence || [])
        .slice()
        .reverse()
        .map(
          (x) =>
            '<div class="hint">' +
            esc(x.skill) +
            '<small style="display:block">' +
            esc(x.goal) +
            "</small></div>",
        )
        .join("") || "<small>通过挑战后在这里回看。</small>") +
      '<button class="lite" onclick="logout()">退出登录</button></main>',
    nav(2),
  );
}
async function logout() {
  await api("logout", {});
  clearSession();
  sessionStorage.clear();
  login();
}
async function boot() {
  cfg = await api("config");
  if (token) await home();
  else login();
}
boot();

function backInAtlas() {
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
