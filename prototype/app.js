const $ = (s) => document.querySelector(s),
  app = $("#app");
const paths = {
  add: "M12 5v14M5 12h14",
  search: "M17 17l4 4 M18.5 10.5a8 8 0 1 1-16 0 8 8 0 1 1 16 0",
  back: "M15 4l-8 8 8 8",
  next: "M9 6l6 6-6 6",
  close: "M6 6l12 12M6 18L18 6",
  chat: "M21.5 11.6c0 5.2-4.4 9-9.6 9-1.5 0-3-.25-4.3-.9l-5 1.1 1.3-4.5A8.4 8.4 0 0 1 2.4 11.6c0-5 4.3-9 9.6-9s9.5 4 9.5 9ZM8 11.5h.1M12 11.5h.1M16 11.5h.1",
  growth: "M12 21V11M12 16Q1 17 2.5 7Q12 7 12 16M12 12Q11 2 22 3Q22 13 12 12",
  user: "M17 7a5 5 0 1 0-10 0 5 5 0 0 0 10 0ZM3.5 21a8.5 7 0 0 1 17 0Z",
  map: "M2 5l6-2 8 3 6-2v15l-6 2-8-3-6 2zM8 3v15M16 6v15",
  send: "M12 20V4m-7 7 7-7 7 7",
  paper: "M7 17l9-9a2 2 0 0 0-3-3L4 14a5 5 0 0 0 7 7L21 11",
  ok: "M4 13l5 5L20 6",
  book: "M12 6Q6 2 2 5v14q4-3 10 1 6-4 10-1V5q-4-3-10 1v14",
  more: "M5 12h.2M12 12h.2M19 12h.2",
};
const icon = (k, z = 24) =>
  '<svg width="' +
  z +
  '" height="' +
  z +
  '" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="' +
  (k == "more" ? 3.2 : 1.85) +
  '" stroke-linecap="round" stroke-linejoin="round"><path d="' +
  paths[k] +
  '"/></svg>';
const ic = (k, label, act) =>
  '<button type="button" class="ic" aria-label="' +
  label +
  '" onclick="' +
  act +
  '">' +
  icon(k) +
  "</button>";
const status =
  '<div class="status">9:41<svg viewBox="0 0 74 15" fill="currentColor"><path d="M1 13V10h2v3zm4 0V8h2v5zm4 0V5h2v8zm4 0V2h2v11zM20 5Q29-3 38 5L29 14z"/><rect x="45" y="1.7" width="25" height="11.6" rx="3.5" stroke="currentColor" fill="none"/><rect x="47" y="3.5" width="20" height="8" rx="2"/><path d="M72 5v5q3-2.5 0-5"/></svg></div>';
const foot = (s = "") =>
  '<div class="foot">' + s + '<div class="homebar"></div></div>';
const av = (i, s = 56, c = "") =>
  '<i class="av ' +
  c +
  '" style="--s:' +
  s +
  "px;--pos:" +
  (i % 2) * 100 +
  "% " +
  (i > 1 ? 100 : 0) +
  '%"></i>';
const esc = (s) =>
  String(s)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
const page = (body, nav = "") => (app.innerHTML = status + body + foot(nav));
const head = (t, go = "home()", end = "") =>
  "<header>" + ic("back", "返回", go) + "<b>" + t + "</b>" + end + "</header>";
const nav = (i) =>
  "<nav>" +
  ["私教", "成长", "我的"]
    .map(
      (x, j) =>
        '<button class="' +
        (i == j ? "on" : "") +
        '" onclick="' +
        ["home()", "growth()", "me()"][j] +
        '">' +
        icon(["chat", "growth", "user"][j]) +
        x +
        "</button>",
    )
    .join("") +
  "</nav>";
function sheet(title, html) {
  app.insertAdjacentHTML(
    "beforeend",
    '<div class="sheet" onclick="if(event.target===this)closeSheet()"><section class="panel" role="dialog" aria-label="' +
      title +
      '">' +
      ic("close", "关闭", "closeSheet()") +
      "<h2>" +
      title +
      "</h2>" +
      html +
      "</section></div>",
  );
}
function closeSheet() {
  $(".sheet")?.remove();
}

function sky(full) {
  return `<svg class="land" viewBox="0 0 360 ${full ? 114 : 137}" aria-hidden="true">
<defs><linearGradient id="fog" x2="0" y2="1"><stop stop-color="#dcefff"/><stop offset="1" stop-color="#f3faff"/></linearGradient><linearGradient id="hill" x2="0" y2="1"><stop stop-color="#a5d3ff"/><stop offset="1" stop-color="#e3f3ff"/></linearGradient></defs>
<path fill="url(#fog)" d="M0 76Q48 45 114 76T240 66Q320 30 360 42V145H0Z"/>
<path fill="#cee6ff" d="M0 96Q64 88 132 71T278 85L360 61V143H0Z"/><path fill="url(#hill)" d="M0 72Q84 80 179 104Q217 118 293 85L360 57V142H0Z"/>
<path fill="#eef8ff" d="M0 121Q80 83 169 110T360 88V140H0Z"/>
<path fill="white" opacity=".95" d="M29 54q0-7 11-7 3-14 17-8 7-3 11 7 10 0 10 8ZM278 42q2-9 13-8 10-20 23-2 12-2 13 10Z"/>
${full ? '<path d="M-10 106C20 56 68 114 101 79S166 45 190 66S244 73 266 38L340 8" fill="none" stroke="#72aff9" stroke-width="2.2" stroke-dasharray="4 5"/><path d="M-10 106C20 56 68 114 101 79S166 45 190 66" fill="none" stroke="#438aff" stroke-width="3"/><g fill="#337bfa" stroke="white" stroke-width="3"><circle cx="41" cy="85" r="7"/><circle cx="101" cy="79" r="7"/><circle cx="190" cy="66" r="8"/><circle cx="266" cy="38" r="6" fill="#badcff"/></g>' : '<path d="M53 89C117 85 182 48 153 41C119 34 147 102 232 33" stroke="#91bbf0" stroke-width="1.8" stroke-dasharray="4 5" fill="none"/>'}
<g transform="translate(${full ? "167 12" : "212 7"}) rotate(-5)"><path d="M0 14L51 1 34 37 23 26 15 32 14 22Z" fill="#3783fb"/><path d="M0 14L51 1 14 22Z" fill="#8bc2ff"/><path d="M14 22L51 1 20 25 15 32Z" fill="#1e59ce"/><path d="M20 25L51 1 34 37Z" fill="#4d9bff"/></g></svg>`;
}
const people = [
  {
    a: 2,
    n: "小夏",
    skill: "吉他弹唱",
    t: "09:41",
    new: true,
    last: "副歌换和弦时，你的右手停了一拍。",
    goal: "独立弹唱一首喜欢的歌",
    stage: "让副歌的节奏连起来",
    nodes: ["听出四拍", "按稳和弦", "换和弦不停拍", "哼唱旋律", "完整弹唱"],
    me: "单独弹没问题，一开口唱就乱了。",
    intro: "听了你昨晚的录音，主歌已经能跟上节拍了。",
    feedback: "副歌换和弦时，你的右手停了一拍。",
    tip: "试试用左手轻轻盖住琴弦，右手照常扫弦。先跟着节拍哼副歌，等能跟上了，再加回和弦。",
    action: "试试节奏练习",
    q: "换和弦时，左手还没按稳，怎么练能优先保住节奏？",
    opts: ["右手保持匀速，左手先做简化动作", "先停下右手，等左手按好再弹"],
    why: "保持稳定的右手动作，把左手的难度降下来。",
    task: "换一段没练过的副歌，录下连续八小节。听听换和弦前后，节拍有没有断。",
    history: "第一次弹唱录音",
  },
  {
    a: 1,
    n: "林川",
    skill: "论文精读",
    t: "08:26",
    new: true,
    last: "昨天那张图，能支持作者的结论吗？",
    goal: "独立精读论文并做组会汇报",
    stage: "用图表检验论文结论",
    nodes: ["找研究问题", "读懂坐标轴", "比较实验组", "找对照条件", "回应质疑"],
    me: "图里的柱子更高，能说明新方法更好吗？",
    intro: "你昨天找到了作者的主张。我们再看看数据。",
    feedback: "昨天那张图，能支持作者的结论吗？",
    tip: "先看纵轴，分数越高一定越好吗？再找一找两组用了哪些相同的条件。",
    action: "试试读图",
    q: "图上纵轴是平均误差，哪组表现更好？",
    opts: ["数值更高的一组", "数值更低的一组"],
    correct: 1,
    why: "平均误差越小，结果越接近参考值。",
    task: "换一张图，独立写出结论与限制各一句。",
    history: "第一份论文笔记",
  },
  {
    a: 0,
    n: "阿晴",
    skill: "手机摄影",
    t: "昨天",
    last: "等傍晚光线柔一点，再拍一次窗边。",
    goal: "独立拍出一组校园故事",
    stage: "让人物从背景里突出",
    nodes: ["选定主体", "控制曝光", "寻找侧光", "整理背景", "拍摄组照"],
    me: "逆光拍的时候脸总是黑的。",
    intro: "你上次选的窗边很适合拍人像。",
    feedback: "等傍晚光线柔一点，再拍一次窗边。",
    tip: "让人物侧对窗户，点一下屏幕上的脸，再慢慢调亮。",
    action: "试试用光",
    q: "想让人脸曝光合适，先点哪里测光？",
    opts: ["窗外的天空", "人物的脸"],
    correct: 1,
    why: "先让相机知道你关心的人脸在哪里。",
    task: "换个窗户，拍两张不同光位的照片并说明选择。",
    history: "窗边逆光人像",
  },
  {
    a: 3,
    n: "小北",
    skill: "英语表达",
    t: "周一",
    last: "这次不用看稿，讲讲你的周末吧。",
    goal: "自然地用英语聊日常生活",
    stage: "脱稿讲述一件小事",
    nodes: ["说出时间", "描述动作", "连接事件", "补充感受", "即兴讲述"],
    me: "我总是得把话全写下来才敢讲。",
    intro: "上次你只看关键词也说完了前两句。",
    feedback: "这次不用看稿，讲讲你的周末吧。",
    tip: "先说去了哪里，接着说做了什么，最后讲一件让你印象深刻的事。",
    action: "练一句",
    q: "描述上周末已经发生的事，哪句更自然？",
    opts: ["I visited a friend.", "I visit a friend tomorrow."],
    why: "visited 把动作放在了过去。",
    task: "只看三个关键词，讲一件昨天发生的小事。",
    history: "第一次英语自述",
  },
];
let current = 0,
  C = () => people[current],
  draft = {};
function home(search = false) {
  first = false;
  page(
    '<header class="main"><h1>私教</h1>' +
      ic("search", "搜索私教", "home(true)") +
      ic("add", "创建私教", "start()") +
      "</header><main>" +
      (search
        ? '<div class="pad"><div class="field"><input aria-label="搜索" oninput="filter(this.value)" placeholder="搜索名字或能力">' +
          ic("close", "取消搜索", "home()") +
          "</div></div>"
        : "") +
      "<div>" +
      people
        .map(
          (p, i) =>
            `<button class="row" onclick="chat(${i})">${av(p.a, 57, p.new ? "unread" : "")}<span class="txt"><span class="line"><strong>${p.n}</strong><small>${p.skill}</small><time>${p.t}</time></span><span class="msg">${p.last}</span></span></button>`,
        )
        .join("") +
      '</div><div id="none" class="note hide">没有找到这位私教</div><div class="bottomArt">' +
      sky(false) +
      "</div></main>",
    nav(0),
  );
  if (search) $("input").focus();
}
function filter(s) {
  let n = 0;
  document.querySelectorAll(".row").forEach((r, i) => {
    let show = (people[i].n + people[i].skill).includes(s);
    r.classList.toggle("hide", !show);
    if (show) n++;
  });
  $("#none").classList.toggle("hide", !!n);
}
function chat(i = current) {
  current = i;
  const p = C();
  p.new = false;
  page(
    "<header>" +
      ic("back", "返回私教", "home()") +
      av(p.a, 36) +
      "<b>" +
      p.n +
      "</b>" +
      ic("map", "知识地图", "map()") +
      ic("more", "私教设置", "settings()") +
      '</header><main class="chat"><div class="stamp">今天　' +
      (p.t.includes(":") ? p.t : "09:10") +
      '</div><div class="reply">' +
      p.intro +
      '</div><div class="mine">' +
      p.me +
      '</div><div class="reply">' +
      p.feedback +
      '<div style="height:8px"></div>' +
      p.tip +
      '</div><button class="card" onclick="map()"><div class="top"><small>' +
      p.skill +
      " · " +
      (p.custom ? "初版地图" : "本周重点") +
      "</small><h3>" +
      p.stage +
      "</h3></div>" +
      sky(true) +
      '<div class="link">' +
      icon("map", 18) +
      "<span>查看知识地图</span>" +
      icon("next", 17) +
      '</div></button><div class="actions"><button onclick="practice()">' +
      p.action +
      '</button><button onclick="change()">调整路线</button></div>' +
      (p.extra || "") +
      (p.previous
        ? '<button class="lite" onclick="undoStage()">撤销本次调整</button>'
        : "") +
      "</main>",
    '<form class="flex composer" onsubmit="send(event)">' +
      ic("add", "更多学习操作", "extras()") +
      '<div class="bar"><input maxlength="160" placeholder="发消息给' +
      p.n +
      '" aria-label="消息"><button aria-label="发送" class="ic">' +
      icon("send", 21) +
      "</button></div></form>",
  );
  if (p.extra) $("main").scrollTop = 9999;
}
function extras() {
  sheet(
    "一起练习",
    '<button class="choice" onclick="practice()">' +
      icon("book") +
      C().action +
      '</button><button class="choice" onclick="map()">' +
      icon("map") +
      '知识地图</button><button class="choice" onclick="change()">' +
      icon("growth") +
      "调整阶段目标</button>",
  );
}
let globalStyle = "先看示范，再自己试";
function profile() {
  sheet(
    "学习画像",
    '<p>大家都记得的偏好</p><div class="hint">' +
      globalStyle +
      "</div><p>最近练过的能力</p>" +
      people
        .map(
          (p) =>
            '<div class="flex" style="gap:10px;margin-bottom:10px">' +
            av(p.a, 28) +
            "<span>" +
            p.skill +
            "</span></div>",
        )
        .join(""),
  );
}
function send(e) {
  e.preventDefault();
  let s = $(".bar input").value.trim();
  if (!s) return;
  const p = C();
  const add = (reply) => {
    p.last = reply;
    p.extra =
      (p.extra || "") +
      '<div class="mine">' +
      esc(s) +
      "</div><div>" +
      reply +
      "</div>";
    chat();
  };
  if (/少提示|自己试|不要提示|别告诉我|不要直接|先示范|做个示范/.test(s)) {
    const preference = /示范/.test(s) ? "先看示范，再自己试" : "先让我自己试";
    if (/所有私教|每位私教|都这样/.test(s)) {
      globalStyle = preference;
      delete p.style;
      return add("记住了，我会把「" + preference + "」告诉其他私教。");
    }
    p.style = preference;
    return add(
      preference === "先让我自己试"
        ? "好，我先不提示。你试完再叫我。"
        : "好，以后我先示范一遍。",
    );
  }
  if (s.includes("分钟") || s.includes("没时间")) {
    if (!p.previous) p.previous = p.stage;
    p.stage = "今天只练「" + p.nodes[activeStep(p)] + "」";
    return add(
      "好，今天先练「" + p.nodes[activeStep(p)] + "」，其他的留到下次。",
    );
  }
  p.extra =
    (p.extra || "") +
    '<div class="mine">' +
    esc(s) +
    '</div><div class="reply">想换个练法，还是换个阶段目标？</div><div class="actions"><button onclick="practice()">换个练法</button><button onclick="change()">换阶段目标</button></div>';
  p.last = "想换个练法，还是换个阶段目标？";
  chat();
}
function change() {
  sheet(
    "调整路线",
    "<p>长期目标仍是「" +
      C().goal +
      '」。</p><label class="field"><input id="stage" maxlength="25" aria-label="阶段目标" value="' +
      C().stage +
      '"></label><p>只调整接下来的练习，之前的作品会保留。</p><button class="primary" onclick="confirmStage()">确认调整</button>',
  );
}
function confirmStage() {
  const p = C(),
    s = $("#stage").value.trim();
  if (!s) return;
  if (esc(s) === p.stage) return closeSheet();
  p.previous = p.stage;
  p.stage = esc(s);
  p.last = "接下来先练「" + p.stage + "」。";
  p.extra = (p.extra || "") + "<p>接下来，我们先练「" + p.stage + "」。</p>";
  chat();
}
function undoStage() {
  let p = C();
  p.stage = p.previous;
  delete p.previous;
  p.last = "已经恢复到「" + p.stage + "」。";
  p.extra += "<p>" + p.last + "</p>";
  chat();
}
function settings() {
  let p = C();
  sheet(
    p.n + " · " + p.skill,
    "<p>" +
      p.goal +
      "</p><p>教学风格　" +
      (p.style || globalStyle) +
      '</p><button class="choice" onclick="renameCoach()">换名字或头像</button><button class="choice" onclick="remind()"><span>约定练习提醒</span>' +
      (p.remind || "未开启") +
      '</button><button class="choice" onclick="change()">调整阶段目标</button><button class="choice" onclick="memory()">查看私教记忆</button>',
  );
}
function renameCoach() {
  closeSheet();
  sheet(
    "名字和头像",
    `<div class="avatars">${[0, 1, 2, 3].map((i) => `<button aria-label="头像 ${i + 1}" onclick="selectAv(${i})">${av(i, 52, i === C().a ? "sel" : "")}</button>`).join("")}</div><p><label class="field">名字<input id="nick" maxlength="8" value="${C().n}"></label></p><button class="primary" onclick="saveCoach()">完成</button>`,
  );
}
function selectAv(i) {
  document
    .querySelectorAll(".avatars i")
    .forEach((el, j) => el.classList.toggle("sel", i === j));
}
function saveCoach() {
  let n = $("#nick").value.trim();
  if (!n) return;
  C().n = esc(n);
  C().a = [...document.querySelectorAll(".avatars i")].findIndex((el) =>
    el.classList.contains("sel"),
  );
  chat();
}
function remind() {
  closeSheet();
  sheet(
    "练习提醒",
    '<p>原型仅预览约定，不推送通知。</p><input type="time" value="19:30" id="time"><p></p><button class="primary" onclick="C().remind=$(\'#time\').value;closeSheet()">约好时间</button><button class="ic" style="width:100%" onclick="C().remind=null;closeSheet()">关闭提醒</button>',
  );
}
function memory() {
  closeSheet();
  sheet(
    "私教记忆",
    '<div class="hint">' +
      (C().style ? "仅这位私教" : "来自学习画像") +
      " · " +
      (C().style || globalStyle) +
      "</div>" +
      (C().style
        ? '<button class="lite" onclick="delete C().style;memory()">恢复全局偏好</button>'
        : "") +
      "<p>" +
      (C().forgot ? "暂无记录" : C().me) +
      '</p><button class="primary" onclick="C().forgot=true;closeSheet()">移出记忆</button>',
  );
}

function practice(ans = -1) {
  let p = C();
  page(
    head("小练习", "chat()") +
      '<main class="stack">' +
      av(p.a, 68) +
      "<h2>" +
      p.q +
      "</h2><div>" +
      p.opts
        .map(
          (o, i) =>
            `<button class="choice ${ans === i ? "sel" : ""}" onclick="practice(${i})"><i class="badge">${i ? "B" : "A"}</i><span>${o}</span></button>`,
        )
        .join("") +
      "</div>" +
      (ans < 0
        ? '<button class="lite" onclick="chat()">下次再练</button>'
        : '<div class="hint"><h3>' +
          (ans === (p.correct || 0)
            ? "选对了，接下来试着独立做一次"
            : "换个角度再试试") +
          "</h3>" +
          p.why +
          "</div><p>" +
          p.task +
          '</p><button class="primary" onclick="chat()">回到对话</button>') +
      "</main>",
  );
}
function growth() {
  page(
    '<header class="main"><h1>成长</h1></header><main class="stack">' +
      people
        .map(
          (p, i) =>
            `<button class="choice" onclick="record(${i})">${av(p.a, 42)}<span>${p.goal}<small>${p.history}</small></span>${icon("next", 18)}</button>`,
        )
        .join("") +
      "</main>",
    nav(1),
  );
}
function record(i) {
  current = i;
  let p = C();
  page(
    head("成长记录", "growth()") +
      '<main class="stack"><h2>' +
      p.goal +
      "</h2><h3>" +
      p.history +
      '</h3><div class="hint">' +
      p.me +
      "</div><h3>现在在练</h3><p>" +
      p.stage +
      "</p><h3>下一次独立挑战</h3><p>" +
      p.task +
      '</p><button class="primary" onclick="chat()">找' +
      p.n +
      "练习</button></main>",
  );
}
function me() {
  page(
    '<header class="main"><h1>我的</h1></header><main class="stack"><button class="choice" onclick="profile()"><span>学习画像</span>' +
      icon("next", 18) +
      "</button><h3>私教与提醒</h3>" +
      people
        .map(
          (p, i) =>
            `<button class="choice" onclick="current=${i};settings()">${av(p.a, 38)}<span>${p.n}</span><small>${p.remind || "未约时间"}</small>${icon("next", 18)}</button>`,
        )
        .join("") +
      '<p class="muted">AtlasMind 交互原型。对话和地图为示例，刷新后重置。</p><button class="lite" onclick="empty()">体验初次打开</button></main>',
    nav(2),
  );
}
let first = false;
function empty() {
  first = true;
  page(
    '<header class="main"><h1>私教</h1></header><main class="stack" style="justify-content:center;text-align:center"><div>' +
      sky(false) +
      '</div><h2>你想学会做什么？</h2><button class="primary" onclick="start()">创建我的第一位私教</button><button onclick="first=false;home()">返回示例</button></main>',
  );
}
function start() {
  draft = {};
  createStep(0);
}
function createStep(n) {
  const q = [
    "你希望以后能独立完成什么？",
    "上一次尝试时，卡在了哪里？",
    "先拿哪件小事试一试？",
  ];
  if (n && draft[0] != "独立弹唱一首歌")
    q[1] = "现在能自己做到哪一步？也可以说说最近的一次尝试。";
  if (n && draft[0] == "独立弹唱一首歌")
    q[1] = "最近弹唱时，是换和弦费劲，还是唱着唱着就跟不上了？";
  if (n > 1 && draft[1] == "能按和弦，一唱就乱")
    q[2] = "你已经能按和弦了。把弹和唱合起来，想先练到什么程度？";
  if (n === 3) return finish();
  let rows = q
    .slice(0, n)
    .map(
      (x, i) =>
        "<div>" + x + '</div><div class="mine">' + esc(draft[i]) + "</div>",
    )
    .join("");
  page(
    head(
      "创建私教",
      n
        ? "createStep(" + (n - 1) + ")"
        : first
          ? "first=false;home()"
          : "home()",
    ) +
      '<main class="chat">' +
      rows +
      ("<div>" +
        q[n] +
        "</div>" +
        (n === 0 || draft[0] == "独立弹唱一首歌"
          ? '<div class="actions"><button onclick="sample(' +
            n +
            ')">' +
            ["独立弹唱一首歌", "能按和弦，一唱就乱", "副歌连续弹唱八小节"][n] +
            "</button></div>"
          : "")) +
      "</main>",
    '<form class="flex composer" style="padding-left:16px" onsubmit="answer(event,' +
      n +
      ')"><div class="bar"><input required maxlength="140" aria-label="回答" placeholder="说说你的情况…" value="' +
      esc(draft[n] || "") +
      '"><button class="ic" aria-label="发送">' +
      icon("send", 20) +
      "</button></div></form>",
  );
  $("main").scrollTop = 9999;
}
function sample(i) {
  delete draft[i + 1];
  delete draft[i + 2];
  draft[i] = ["独立弹唱一首歌", "能按和弦，一唱就乱", "副歌连续弹唱八小节"][i];
  createStep(i + 1);
}
function answer(e, i) {
  e.preventDefault();
  let x = $(".bar input").value.trim();
  if (x) {
    if (draft[i] !== x) {
      delete draft[i + 1];
      delete draft[i + 2];
    }
    draft[i] = x;
    createStep(i + 1);
  }
}

function finish() {
  const name = draft[0] == "独立弹唱一首歌" ? "阿音" : "知遥";
  let g = esc(draft[0]),
    s = esc(draft[2]),
    music = draft[0] == "独立弹唱一首歌";
  let p = {
    a: music ? 2 : 3,
    n: esc(name),
    goal: g,
    skill: music ? "吉他弹唱" : g,
    t: "刚刚",
    last: "初版地图已生成，先试试「" + s + "」。",
    me: esc(draft[1]),
    intro: "我是" + esc(name) + "。我们的长期目标是「" + g + "」。",
    stage: s,
    custom: true,
    feedback: "我们就从这里开始。",
    tip: music
      ? "试着一边扫弦一边哼副歌。只要节拍能稳住，就加回一个和弦。"
      : "先试一次「" + s + "」，随时告诉我哪一步最费劲。",
    nodes: music
      ? ["跟拍扫弦", "切换和弦", "单独唱副歌", "分段伴奏", "合并弹唱"]
      : ["独立试做", "拆出难点", "分步练习", "换例自测", "完整展示"],
    action: "准备试练",
    q: "怎样才知道自己真的会了？",
    opts: ["换个例子独立完成", "看着提示重复一遍"],
    why: "换个情境试一试，才能知道哪些地方还需要帮助。",
    task: "不看提示，独立完成「" + s + "」。",
    history: "起点自述",
  };
  if (first) {
    people.length = 0;
    first = false;
    globalStyle = "根据练习逐步了解";
  }
  people.unshift(p);
  current = 0;
  chat();
}
if (location.hash == "#first") empty();
else home();
document.addEventListener("keydown", (e) => {
  if (e.key == "Escape") {
    if ($(".sheet")) closeSheet();
    else home();
  }
});
