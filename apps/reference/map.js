function statusOf(id) {
  return s.current === id
    ? "正在练"
    : s.done.includes(id)
      ? "已通过"
      : s.skipped.includes(id)
        ? "暂跳"
        : "待练";
}
function glyph(id) {
  if (s.done.includes(id)) return "ok";
  if (!s.route.some((k) => node(k).requires.includes(id))) return "flag";
  const title = node(id).title;
  if (/曲|唱|弦|音|拍|奏|鼓/.test(title)) return "music";
  if (/写|制作|实作|画|创作/.test(title)) return "pen";
  if (/读|学|理解|概念|基础/.test(title)) return "book";
  return ["compass", "growth", "target", "spark"][s.route.indexOf(id) % 4];
}
function routePreview() {
  const start = Math.max(
    0,
    Math.min(s.route.length - 3, s.route.indexOf(s.current) - 1),
  );
  const sample = s.route.slice(start, start + 3);
  return `<button class="snapshot" onclick="mapView()">
 <strong>${esc(s.plan.stage)}</strong>
 <div class="strip">${sample.map((id) => `<span class="${id === s.current ? "here" : s.done.includes(id) ? "passed" : ""}"><i>${icon(glyph(id), 20)}</i><b>${esc(node(id).title)}</b></span>`).join("")}</div>
 <div class="link"><span>查看知识地图</span>${icon("next", 16)}</div></button>`;
}

function layout(focus, all) {
  const groups = [],
    depth = new Map(),
    points = new Map();
  if (all) {
    for (const id of s.route) {
      const d =
        1 +
        Math.max(-1, ...node(id).requires.map((parent) => depth.get(parent)));
      depth.set(id, d);
      (groups[d] ??= []).push(id);
    }
  } else {
    const incoming = node(focus).requires,
      outgoing = s.route.filter((id) => node(id).requires.includes(focus));
    if (incoming.length) groups.push(incoming);
    groups.push([focus]);
    if (outgoing.length) groups.push(outgoing);
  }
  const widest = Math.max(...groups.map((g) => g.length));
  const width = Math.max(284, widest * 122 + 16);
  const dense = all && groups.length >= 5;
  const gap = dense ? 98 : 158;
  const height = groups.length * gap;
  groups.forEach((g, row) =>
    g.forEach((id, i) => {
      const offset =
        !dense && g.length === 1 && groups.length > 1
          ? row % 2
            ? 34
            : -34
          : dense &&
              g.length === 1 &&
              groups[row - 1]?.length === 1 &&
              groups[row + 1]?.length === 1
            ? row % 2
              ? 43
              : -43
            : 0;
      const x = width / 2 + (i - (g.length - 1) / 2) * 122 + offset;
      points.set(id, { x, y: row * gap + (dense ? 26 : 56), row });
    }),
  );
  return { width, height, points, dense };
}

function graphView(focus, all) {
  const { width, height, points, dense } = layout(focus, all);
  let edges = "",
    nodes = "";
  for (const [id, { x, y, row }] of points) {
    for (const parent of node(id).requires) {
      if (!points.has(parent) || (!all && id !== focus && parent !== focus))
        continue;
      const a = points.get(parent);
      const multiline = Array.from(node(parent).title).length > 7;
      const from = a.y + (dense ? (multiline ? 59 : 45) : multiline ? 79 : 65),
        to = y - (dense ? 25 : 39),
        mid = (from + to) / 2;
      const side = a.x + x > width ? width - 5 : 5;
      const path =
        row - a.row > 1
          ? `M${a.x} ${from} C${a.x} ${from + 22} ${side} ${from + 6} ${side} ${from + 32} L${side} ${to - 32} C${side} ${to - 6} ${x} ${to - 22} ${x} ${to}`
          : `M${a.x} ${from} C${a.x} ${mid + 16} ${x} ${mid - 16} ${x} ${to}`;
      edges += `<path d="${path}" class="${s.done.includes(parent) ? "crossed" : ""}" marker-end="url(#arrow)"/>`;
    }
    const selected = id === focus;
    const due = s.reviews?.some((r) => r.node === id && r.days <= 0);
    const badge = due
      ? "需复习"
      : id.startsWith("fix_") && !s.done.includes(id)
        ? "补练"
        : "";
    nodes += `<button class="orbit ${selected ? "selected" : ""} ${id === s.current ? "here" : s.done.includes(id) ? "passed" : "future"}" style="left:${x}px;top:${y}px" aria-label="${esc(node(id).title)}，${statusOf(id)}" onclick="${selected && !all ? "nodeLesson" : "mapView"}('${id}')"><i>${icon(glyph(id), dense ? 19 : selected ? 27 : 23)}</i><strong>${esc(node(id).title)}</strong>${badge ? `<em>${badge}</em>` : ""}</button>`;
  }
  return `<div class="graph ${all ? "overview" : ""} ${dense ? "dense" : ""}">
 <div class="surface" style="width:${width}px;height:${height}px">
 <svg class="edges" width="${width}" height="${height}"><defs><marker id="arrow" markerWidth="7" markerHeight="7" refX="5" refY="3.5" orient="auto"><path d="M1 1L5 3.5 1 6" stroke="#457968" fill="none" stroke-linecap="round"/></marker></defs>${edges}</svg>
 ${nodes}</div>
 <div class="zoom"><button aria-label="放大" onclick="scaleBy(1.35)">＋</button><button aria-label="缩小" onclick="scaleBy(1/1.35)">−</button>${ic("target", "定位当前", "mapView()")}</div></div>`;
}

function mapView(focus = s.current || s.route.at(-1), mode = "near") {
  const target = node(focus),
    all = mode === "all",
    list = mode === "list";
  const sequence = () =>
    `<section class="timeline"><h2>${esc(s.plan.goal)}</h2>${s.route.map((id, i) => `<button class="step ${id === focus ? "selected" : ""} ${s.done.includes(id) ? "passed" : ""}" onclick="mapView('${id}')"><i class="badge">${s.done.includes(id) ? icon("ok", 18) : i + 1}</i><span class="grow">${esc(node(id).title)}${node(id).lesson ? `<small class="stepGoal">${esc(node(id).lesson.objective)}</small>` : ""}</span><small>${statusOf(id)}</small></button>`).join("")}</section>`;
  const record = s.learning?.[focus];
  const gap = record?.gaps[0];
  const due = s.reviews?.find((r) => r.node === focus && r.days <= 0);
  const links = gap
    ? `<button class="mapGap" onclick="recallSource('${gap.source}')">${icon("book", 16)}${esc(gap.title)}${icon("next", 15)}</button>`
    : "";
  const start =
    focus === s.current || due?.completed || s.exercise?.node === focus;
  page(
    head(
      "知识地图",
      "chat()",
      `<button class="textbtn" onclick="mapView(${all ? "undefined" : "'" + focus + "'"},'${all ? "near" : "all"}')">${all ? "回到当前" : "看全图"}</button>`,
    ) +
      `<main class="atlasMap ${list ? "linear" : ""}"><div class="tab"><button class="${list ? "" : "on"}" onclick="mapView('${focus}')">地图</button><button class="${list ? "on" : ""}" onclick="mapView('${focus}','list')">学习路线</button></div>
 ${list ? sequence() : graphView(focus, all)}
 <section class="mapDock">
 ${list ? "" : `<div class="dockTitle"><span>${statusOf(focus)}</span><h3>${esc(target.title)}</h3>${focus === s.current && !s.pending ? "<button onclick=\"act('skip')\">暂跳</button>" : ""}</div><button class="lessonLink" onclick="nodeLesson('${focus}')"><span>${esc(target.lesson?.objective || "查看节点详情")}</span><b>${target.lesson ? target.lesson.minutes + " 分钟" : ""}${icon("next", 16)}</b></button>${links}`}
 <div class="mapActions">${s.pending || list ? '<button onclick="chat()">回到对话</button>' : `<button onclick="askNode('${focus}')">问私教</button><button class="primary" onclick="mapPractice('${focus}')">${start ? (s.exercise ? "继续练习" : due?.completed ? "开始复习" : "开始练习") : "查看详情"}</button>`}</div>
 </section></main>`,
  );
  if (!list) bindViewport(all);
  else $(".timeline .selected")?.scrollIntoView({ block: "nearest" });
}
function askNode(id) {
  chat();
  const field = $("#text");
  if (field) {
    const prompt = "帮我讲讲「" + node(id).title + "」";
    if (!field.value.includes(prompt))
      field.value = prompt + (field.value ? "\n" + field.value : "");
    draftText(field);
    field.focus();
  }
}
let scaleBy;
function bindViewport(all) {
  const area = $(".graph"),
    layer = $(".surface"),
    pointers = new Map();
  const w = layer.offsetWidth,
    h = layer.offsetHeight;
  const fit = () => Math.min(area.clientWidth / w, area.clientHeight / h, 1.16);
  let scale = all ? fit() : Math.max(0.78, Math.min(fit(), 1.07)),
    x = 0,
    y = 0;
  const clamp = (v, a) => Math.min(a, Math.max(-a, v));
  function render() {
    x = clamp(x, Math.max(0, (w * scale - area.clientWidth) / 2) + 46);
    y = clamp(y, Math.max(0, (h * scale - area.clientHeight) / 2) + 32);
    layer.style.transform = `translate(${(area.clientWidth - w * scale) / 2 + x}px,${(area.clientHeight - h * scale) / 2 + y}px) scale(${scale})`;
  }
  function transform(f, from, to) {
    const next = Math.max(fit() * 0.8, Math.min(2.4, scale * f));
    x = to.x - ((from.x - x) * next) / scale;
    y = to.y - ((from.y - y) * next) / scale;
    scale = next;
    render();
  }
  const center = { x: 0, y: 0 };
  scaleBy = (f) => transform(f, center, center);
  function relative(e) {
    const rect = area.getBoundingClientRect();
    return {
      x: e.clientX - rect.left - rect.width / 2,
      y: e.clientY - rect.top - rect.height / 2,
    };
  }
  area.onwheel = (e) => {
    e.preventDefault();
    const p = relative(e);
    transform(e.deltaY < 0 ? 1.15 : 1 / 1.15, p, p);
  };
  function gesture() {
    const [a, b = a] = [...pointers.values()];
    return {
      x: (a.x + b.x) / 2,
      y: (a.y + b.y) / 2,
      d: Math.hypot(a.x - b.x, a.y - b.y),
    };
  }
  let moved = false;
  area.onpointerdown = (e) => {
    if (e.target.closest(".zoom") || pointers.size >= 2) return;
    moved = pointers.size > 0;
    pointers.set(e.pointerId, relative(e));
    e.target.setPointerCapture(e.pointerId);
  };
  area.onpointermove = (e) => {
    const old = pointers.get(e.pointerId);
    if (!old) return;
    const p = relative(e);
    if (!moved && Math.hypot(p.x - old.x, p.y - old.y) < 5) return;
    moved = true;
    const from = gesture();
    pointers.set(e.pointerId, p);
    const to = gesture();
    transform(from.d > 1 ? to.d / from.d : 1, from, to);
  };
  area.onpointercancel = area.onpointerup = (e) => pointers.delete(e.pointerId);
  area.addEventListener(
    "click",
    (e) => {
      if (moved && e.detail && !e.target.closest(".zoom")) e.stopPropagation();
    },
    true,
  );
  render();
  const observer = new ResizeObserver(() => {
    if (!area.isConnected) return observer.disconnect();
    render();
  });
  observer.observe(area);
}
function mapPractice(key) {
  if (s.exercise?.node === key) return exercise();
  if (s.exercise || (!s.done.includes(key) && key !== s.current))
    return nodeLesson(key);
  if (
    s.done.includes(key) &&
    s.reviews?.some((r) => r.node === key && r.days <= 0)
  ) {
    chat();
    return act(
      "talk",
      "带我复习「" + node(key).title + "」，换个情境考考我。",
      key,
    );
  }
  if (key === s.current && node(key).lesson) return nodeLesson(key);
  if (key === s.current) {
    chat();
    return startLive(false);
  }
  nodeLesson(key);
}
