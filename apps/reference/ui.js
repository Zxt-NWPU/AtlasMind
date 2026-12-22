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
const page = (body, nav = "") => (app.innerHTML = body + nav);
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
