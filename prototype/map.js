// Interaction study: every coach uses the same small example graph.
function activeStep(p) {
  return p.custom ? 0 : p.skipped ? 3 : 2;
}
function stateOf(p, i) {
  if (i === activeStep(p)) return "正在练";
  if (p.custom) return "待练";
  if (i < 2) return "已练过";
  if (i === 2 && p.skipped) return "已跳过";
  return i === 3 ? "可并行" : "待练";
}
function map(list = false, k = activeStep(C()), full = false) {
  const p = C();
  const links = [
    [0, 2],
    [1, 2],
    [0, 3],
    [2, 4],
    [3, 4],
  ];
  const selected = p.nodes[k],
    state = stateOf(p, k);
  const prev = links.filter(([a, b]) => b === k).map(([a]) => a);
  const next = links.filter(([a]) => a === k).map(([, b]) => b);
  const points = full
    ? [
        [88, 59],
        [266, 59],
        [266, 173],
        [88, 173],
        [177, 287],
      ]
    : [];
  if (!full) {
    points[k] = [177, 173];
    for (const [ids, y] of [
      [prev, 55],
      [next, 291],
    ]) {
      ids.forEach(
        (id, j) => (points[id] = [ids.length === 1 ? 177 : 92 + j * 170, y]),
      );
    }
  }
  const wires = links
    .map(([a, b]) => {
      if (!points[a] || !points[b]) return "";
      const [x, y] = points[a],
        [u, v] = points[b],
        mid = (y + v) / 2;
      return `<path d="M${x} ${y + 21} C${x} ${mid + 10} ${u} ${mid - 10} ${u} ${v - 23}" stroke="${a == k || b == k ? "#8ab9fc" : "#c7d7eb"}" marker-end="url(#arrow)"/>`;
    })
    .join("");
  const nodes = points
    .map(([x, y], i) => {
      const st = stateOf(p, i);
      return `<button class="point ${i === k ? "focus" : ""} ${st === "已练过" ? "past" : ""}" style="left:${x}px;top:${y}px" onclick="map(false,${i},${full})">${st === "已练过" ? icon("ok", 16) : ""}${p.nodes[i]}</button>`;
    })
    .join("");
  const graph = `<div class="graph ${full ? 'overview' : ''}">
 <div class="surface">
 <svg width="354" height="346" fill="none" stroke-width="2"><defs><marker id="arrow" viewBox="0 0 12 12" refX="10" refY="6" markerWidth="5" markerHeight="5" orient="auto-start-reverse"><path d="M1 1 11 6 1 11" stroke="#87b1e8" stroke-width="2"/></marker></defs>${wires}</svg>
 ${nodes}
 ${!full && !prev.length ? '<span class="pole top">从这里开始</span>' : ""}
 ${!full && !next.length ? '<span class="pole bottom">独立完成挑战</span>' : ""}
 </div>
 <div class="zoom"><button aria-label="放大" onclick="scaleBy(1.22)">＋</button><button aria-label="缩小" onclick="scaleBy(.82)">−</button></div>
 </div>`;
  const line = p.nodes
    .map(
      (n, i) =>
        `<button class="step ${k == i ? "selected" : ""}" onclick="map(true,${i})"><i class="badge">${i + 1}</i><span class="grow">${n}</span><small>${stateOf(p, i)}</small></button>`,
    )
    .join("");
  const reason =
    k === 4
      ? p.task
      : k === 2 && !p.custom
        ? p.tip
        : [
            "先独立试一次，看看哪个动作需要单独练。",
            "把难点拆开，慢慢试一次。",
            "分开练习，再把两步连起来。",
            "这一项也可以单独试。合练前再回来看另一项。",
          ][k];
  page(
    head(
      "知识地图",
      "chat()",
      list
        ? ""
        : `<button class="textbtn" onclick="map(false,activeStep(C()),${!full})">${full ? "回到当前" : "看全图"}</button>`,
    ) +
      `<main class="stack learn"><h2>${p.goal}</h2>
 <div class="tab"><button class="${list ? "" : "on"}" onclick="map(false,${k})">地图</button><button class="${list ? "on" : ""}" onclick="map(true,${k})">学习路线</button></div>
 ${list ? "<div>" + line + "</div>" : graph}
 <div class="detail"><div class="line"><h3>${selected}</h3><small>${state}</small></div><p class="muted">${reason}</p></div>
 <div class="actions"><button class="primary" onclick="chat()">回到对话</button>
 ${!p.custom && k === 2 ? `<button onclick="C().skipped=!C().skipped;map(${list})">${p.skipped ? "恢复练习" : "暂时跳过"}</button>` : ""}
 ${k !== activeStep(p) ? `<button class="lite" onclick="map(${list})">定位当前</button>` : ""}
 ${p.skipped && k === 3 ? '<button onclick="C().skipped=false;map(' + list + ')">撤销跳过</button>' : ""}</div></main>`,
  );
  if (!list) bindViewport();
}
let scaleBy;
function bindViewport() {
  const view = $(".graph"),
    layer = $(".surface"),
    pointers = new Map();
  const initial = Math.min(view.clientWidth / 354, 1);
  let scale = initial,
    x = 0,
    y = 0;
  const apply = () => {
    x = Math.min(145 * scale, Math.max(-145 * scale, x));
    y = Math.min(145 * scale, Math.max(-145 * scale, y));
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
