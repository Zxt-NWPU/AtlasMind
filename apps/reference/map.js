function mapView(focus = s.current || s.route.at(-1), mode = "near") {
  const target = node(focus),
    all = mode === "all",
    list = mode === "list";
  const state = (k) =>
    s.done.includes(k)
      ? "已通过"
      : s.skipped.includes(k)
        ? "暂跳"
        : k === s.current
          ? "正在练"
          : "待练";
  const points = new Map(),
    levels = [];
  if (all) {
    const depth = new Map();
    for (const id of s.route) {
      const d = Math.max(-1, ...node(id).requires.map((k) => depth.get(k))) + 1;
      depth.set(id, d);
      (levels[d] ??= []).push(id);
    }
  } else
    levels.push(
      target.requires,
      [focus],
      s.route.filter((id) => node(id).requires.includes(focus)),
    );
  const width = Math.max(354, ...levels.map((g) => g.length * 172)),
    height = Math.max(346, levels.length * 114);
  levels.forEach((g, j) =>
    g.forEach((id, i) =>
      points.set(id, [
        177 + (i - (g.length - 1) / 2) * 172,
        173 + (j - (levels.length - 1) / 2) * 114,
      ]),
    ),
  );
  let wires = "",
    nodes = "";
  for (const [id, [x, y]] of points) {
    const n = node(id);
    for (const parent of n.requires) {
      if (!points.has(parent)) continue;
      const [a, b] = points.get(parent),
        m = (b + y) / 2;
      wires += `<path d="M${a} ${b + 22} C${a} ${m} ${x} ${m} ${x} ${y - 27}" stroke="#84b1ee" fill="none" stroke-width="2"/>`;
    }
    nodes += `<button class="point ${id === focus ? "focus" : ""}" style="left:${x}px;top:${y}px" onclick="mapView('${id}')">${s.done.includes(id) ? "✓ " : ""}${esc(n.title)}</button>`;
  }
  const seq = s.route
    .map(
      (id, i) =>
        `<button class="step ${id === focus ? "selected" : ""}" onclick="mapView('${id}')"><i class="badge">${i + 1}</i><span class="grow">${esc(node(id).title)}</span><small>${state(id)}</small></button>`,
    )
    .join("");
  const graph = `<div class="graph ${all ? "overview" : ""}"><div class="surface"><svg width="354" height="346" style="overflow:visible">${wires}</svg>${nodes}</div>
 <div class="zoom"><button aria-label="放大" onclick="scaleBy(1.35)">＋</button><button aria-label="缩小" onclick="scaleBy(.72)">−</button></div></div>`;
  page(
    head(
      "知识地图",
      "chat()",
      `<button class="textbtn" onclick="mapView(undefined,'${all ? "near" : "all"}')">${all ? "回到当前" : "看全图"}</button>`,
    ) +
      `<main class="stack learn">
 <h2>${esc(s.plan.goal)}</h2>
 <div class="tab"><button class="${list ? "" : "on"}" onclick="mapView()">地图</button><button class="${list ? "on" : ""}" onclick="mapView('${focus}','list')">学习路线</button></div>
 ${list ? "<div>" + seq + "</div>" : graph}
 <div class="detail"><small>${state(focus)}</small><h3>${esc(target.title)}</h3><p class="muted">${esc(s.plan.stage)}</p></div>
 <div class="actions"><button class="primary" onclick="chat()">回到对话</button>${focus === s.current ? "<button onclick=\"act('skip')\">暂时跳过</button>" : '<button onclick="mapView()">定位当前</button>'}<button onclick="askNode('${focus}')">问私教</button></div></main>`,
  );
  if (!list) bindViewport(width, height, all);
}
function askNode(id) {
  chat();
  if ($("#text")) {
    $("#text").value = "帮我讲讲「" + node(id).title + "」";
    $("#text").focus();
  }
}
let scaleBy;
function bindViewport(width, height, all) {
  const view = $(".graph"),
    layer = $(".surface"),
    pointers = new Map();
  const initial = Math.min(
    view.clientWidth / (all ? width : 354),
    all ? 336 / height : 1,
  );
  let scale = initial,
    x = 0,
    y = 0;
  const apply = () => {
    x = Math.min(
      Math.max(width, height) * scale,
      Math.max(-Math.max(width, height) * scale, x),
    );
    y = Math.min(
      Math.max(width, height) * scale,
      Math.max(-Math.max(width, height) * scale, y),
    );
    layer.style.transform = `translate(${x}px,${y}px) scale(${scale})`;
  };
  scaleBy = (f) => {
    scale = Math.max(initial * 0.72, Math.min(2, scale * f));
    apply();
  };
  apply();
  view.onwheel = (e) => {
    if (e.ctrlKey) {
      e.preventDefault();
      scaleBy(e.deltaY < 0 ? 1.12 : 0.89);
    }
  };
  const dist = () => {
    const [a, b] = [...pointers.values()];
    return b ? Math.hypot(a.x - b.x, a.y - b.y) : 0;
  };
  let moved = false;
  view.onpointerdown = (e) => {
    if (e.target.closest(".zoom")) return;
    if (!pointers.size) moved = false;
    pointers.set(e.pointerId, e);
    e.target.setPointerCapture(e.pointerId);
  };
  view.onpointermove = (e) => {
    const old = pointers.get(e.pointerId);
    if (!old) return;
    const d = dist(),
      dx = e.x - old.x,
      dy = e.y - old.y;
    if (!moved && Math.hypot(dx, dy) < 5) return;
    moved = true;
    pointers.set(e.pointerId, e);
    if (d > 0) scaleBy(dist() / d);
    else {
      x += dx;
      y += dy;
      apply();
    }
  };
  view.onpointercancel = view.onpointerup = (e) => pointers.delete(e.pointerId);
  view.addEventListener(
    "click",
    (e) => {
      if (moved && !e.target.closest(".zoom")) {
        e.stopPropagation();
        moved = false;
      }
    },
    true,
  );
}
