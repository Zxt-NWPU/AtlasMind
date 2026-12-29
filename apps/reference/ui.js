const $ = (s) => document.querySelector(s),
  app = $("#app");
const paths = {
  grip:"M8 6h.3M16 6h.3M8 12h.3M16 12h.3M8 18h.3M16 18h.3",
  info:"M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0ZM12 11v6M12 7v.3",
  camera: "M3 7h4l2-3h6l2 3h4v13H3ZM16 13a4 4 0 1 1-8 0 4 4 0 1 1 8 0M18.5 9.5h.1",
  bell:"M6 9a6 6 0 0 1 12 0v4l2 4H4l2-4V9m4 11q2 2 4 0",
  external: "M13 4h7v7M20 4 9 15M9 5H5a1 1 0 0 0-1 1v13a1 1 0 0 0 1 1h13a1 1 0 0 0 1-1v-5",
  pause:"M8 6v12m8-12v12",
  plusCircle:"M21.5 12a9.5 9.5 0 1 1-19 0 9.5 9.5 0 1 1 19 0ZM7.8 12h8.4M12 7.8v8.4",
  history:"M3 11a9 9 0 1 1 2.7 7.5M3 5v6h6M12 7v5l3 2",
  refresh:"M19.6 9a8 8 0 0 0-14.4-1.4M20 4v5h-5M4.4 15a8 8 0 0 0 14.4 1.4M4 20v-5h5",
  tune:"M3 7h4m4 0h10M3 17h10m4 0h4M11 7a2 2 0 1 1-4 0 2 2 0 0 1 4 0M17 17a2 2 0 1 1-4 0 2 2 0 0 1 4 0",
  play:"M21.5 12a9.5 9.5 0 1 1-19 0 9.5 9.5 0 1 1 19 0ZM10 8.5v7l5.5-3.5Z",
  bars:"M4 20v-7m8 7V4m8 16V9",
  photo:
    "M4 3h16q1 0 1 2v14q0 2-2 2H5q-2 0-2-2V5q0-2 1-2ZM3 16l5-5 5 5 3-3 5 5M16 7a1 1 0 1 1-.1 0",
  film: "M3 6h12v12H3ZM15 10l6-4v12l-6-4",
  trash: "M6 6l1 15h10l1-15M10 10v7m4-7v7",
  stop: "M6 6h12v12H6Z",
  pin: "M8 3h8l-1 8 4 4H5l4-4ZM12 15v6",
  heart: "M12 21 4 13C-2 7 5 0 10 5l2 2 2-2c5-5 12 2 6 8Z",
  clock: "M12 3a9 9 0 1 1-.01 0M12 7v5l3 2",
  globe:
    "M21.5 12a9.5 9.5 0 1 1-19 0 9.5 9.5 0 0 1 19 0ZM2.5 12h19M12 2.5q-8 9.5 0 19 8-9.5 0-19",
  brain:
    "M12 6a3 3 0 0 0-6-.5 4 4 0 0 0-2 6.5 4 4 0 0 0 1 7 4 4 0 0 0 7-1V6a3 3 0 0 1 6-.5 4 4 0 0 1 2 6.5 4 4 0 0 1-1 7 4 4 0 0 1-7-1M4 12h2m14 0h-2M9 9q3 0 3 3m3 3q-3 0-3 3",
  save: "M5 4q0-1 1-1h12q1 0 1 1v17l-7-5-7 5Z",
  calendar:
    "M5 5h14q2 0 2 2v12q0 2-2 2H5q-2 0-2-2V7q0-2 2-2M8 3v4m8-4v4M3 10h18M8 15l3 3 5-5",
  lamp: "M9 18h6c0-4 4-4 4-9a7 7 0 0 0-14 0c0 5 4 5 4 9Zm1 3h4",
  lock: "M6 10h12q2 0 2 2v7q0 2-2 2H6q-2 0-2-2v-7q0-2 2-2ZM8 10V7a4 4 0 0 1 8 0v3m-4 5v2",
  exit: "M10 4H4v16h6M9 12h12m-5-5 5 5-5 5",
  folder: "M3 5h7l2 3h9v12H3ZM3 11h18",
  wave: "M3 10v4m5-9v14m4-17v20m4-16v12m5-8v4",

  compass: "M12 2a10 10 0 1 0 .01 0M16 8l-2.5 5.5L8 16l2.5-5.5Z",
  music:
    "M9 17V6l11-3v12M9 17a3 3 0 1 1-6 0 3 3 0 0 1 6 0M20 15a3 3 0 1 1-6 0 3 3 0 0 1 6 0",
  target:
    "M12 3a9 9 0 1 0 .01 0M12 8a4 4 0 1 0 .01 0M12 1v4m0 14v4M1 12h4m14 0h4",
  flag: "M5 21V4q4-3 8 0t7 0v10q-3 3-7 0t-8 0",
  mic: "M9 6a3 3 0 0 1 6 0v6a3 3 0 0 1-6 0ZM5 11a7 7 0 0 0 14 0M12 18v4",
  pen: "M4 16L17 3l4 4L8 20l-5 1ZM14 6l4 4",
  spark: "M10 4Q9 12 2 13q7 1 8 9 1-8 8-9-7-1-8-9M19 2v6M16 5h6",
  quote: "M3 10q0-5 6-6M3 10h6v8H3zM14 10q0-5 6-6M14 10h6v8h-6z",
  copy: "M9 8h11v13H9zM5 16H3V3h11v2",
  speaker: "M3 9h4l5-5v16l-5-5H3ZM16 8q4 4 0 8M19 5q7 7 0 14",
  branches: "M9 5a3 3 0 1 1 6 0a3 3 0 1 1-6 0M5 15v-2q0-2 2-2h10q2 0 2 2v2m-7-7v3M2 18a3 3 0 1 1 6 0a3 3 0 1 1-6 0M16 18a3 3 0 1 1 6 0a3 3 0 1 1-6 0",
  fit: "M4 9V4h5m6 0h5v5M4 15v5h5m6 0h5v-5",
  list: "M4 6h.1M8 6h12M4 12h.1M8 12h12M4 18h.1M8 18h12",
  locate: "M5 12a7 7 0 1 0 14 0a7 7 0 1 0-14 0M12 2v3m0 14v3M2 12h3m14 0h3M9 12a3 3 0 1 0 6 0a3 3 0 1 0-6 0",
  minus: "M5 12h14",
  detail: "M6 3h12q2 0 2 2v14q0 2-2 2H6q-2 0-2-2V5q0-2 2-2M8 8h8m-8 4h8m-8 4h4",
  add: "M12 5v14M5 12h14",
  search: "M17 17l4 4 M18.5 10.5a8 8 0 1 1-16 0 8 8 0 1 1 16 0",
  back: "M15 4l-8 8 8 8",
  next: "M9 6l6 6-6 6",
  close: "M6 6l12 12M6 18L18 6",
  chat: "M21.5 11.6c0 5.2-4.4 9-9.6 9-1.5 0-3-.25-4.3-.9l-5 1.1 1.3-4.5A8.4 8.4 0 0 1 2.4 11.6c0-5 4.3-9 9.6-9s9.5 4 9.5 9ZM8 11.5h.1M12 11.5h.1M16 11.5h.1",
  growth: "M12 21V11M12 16Q1 17 2.5 7Q12 7 12 16M12 12Q11 2 22 3Q22 13 12 12",
  user: "M17 7a5 5 0 1 0-10 0 5 5 0 0 0 10 0ZM3.5 21a8.5 7 0 0 1 17 0Z",
  map: "M2 5l6-2 8 3 6-2v15l-6 2-8-3-6 2zM8 3v15M16 6v15",
  plane:"M21 3L3 10.5l7.2 3.3L13.5 21z M21 3L10.2 13.8",
  send: "M12 20V4m-7 7 7-7 7 7",
  paper: "M7 17l9-9a2 2 0 0 0-3-3L4 14a5 5 0 0 0 7 7L21 11",
  ok: "M4 13l5 5L20 6",
  book: "M12 6Q6 2 2 5v14q4-3 10 1 6-4 10-1V5q-4-3-10 1v14",
  more: "M5 12h.2M12 12h.2M19 12h.2",
};
const icon = (k, z = 24) =>
  '<svg aria-hidden="true" focusable="false" width="' +
  z +
  '" height="' +
  z +
  '" data-glyph="' + esc(k) + '" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="' +
  (k === "more" || k === "grip" ? 3.2 : 1.7) +
  '" stroke-linecap="round" stroke-linejoin="round">' +
  (k === "trash" ? '<path class="binLid" d="M3 6h18M9 6V3h6v3"/>' : "") +
  '<path d="' + (Object.hasOwn(paths,k) ? paths[k] : paths.more) +
  '"/></svg>';
const ic = (k, label, act) =>
  '<button type="button" class="ic" aria-label="' +
  esc(label) +
  '" onclick="' +
  act +
  '">' +
  icon(k) +
  "</button>";
const av = (index, s = 56, c = "") => {
  const i = Number.isInteger(index) && index >= 0 && index < 12 ? index : 3;
  return `<i class="av illustrated ${c}" style="--s:${s}px;--pos:${(i % 4) * 100 / 3}% ${Math.floor(i / 4) * 50}%"></i>`;
};
const esc = (s) =>
  String(s)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
function page(body, nav = "") {
  // A full page replacement (e.g. visiting a previous answer from the map)
  // leaves the map. Only mapBack should restore a detached source page.
  if (typeof conversationFlush === "function") conversationFlush();
  if (typeof rememberInboxPosition === "function") rememberInboxPosition();
  if (typeof releaseConversationOperation === "function") releaseConversationOperation();
  if (app.querySelector(".mapScreen")) mapCommit();
  const lastTab = app.querySelector(".atlasNav .on");
  const previous = lastTab?.dataset.tab;
  const position = Number(lastTab?.parentElement?.dataset.position);
  app.innerHTML = body + nav;
  atlasMotion.enter(previous, position);
}
const head = (t, go = "home()", end = "") =>
  "<header>" + ic("back", "返回", go) + "<b>" + t + "</b>" + end + "</header>";
const nav = (i) => Island.nav(i);
function sheet(title, html) {
  const opener = document.activeElement;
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
  const panel = $(".sheet:last-child");
  if (panel) {
    panel.returnFocus = opener;
    atlasMotion.drawer(panel);
  }
}
function closeSheet() {
  const panel = $(".sheet"), opener = panel?.returnFocus;
  panel?.remove();
  if (opener?.isConnected && typeof opener.focus === "function") opener.focus({ preventScroll: true });
}

function sky() {
  return '<img class="land" src="/flight.webp" width="1984" height="793" alt="">';
}
