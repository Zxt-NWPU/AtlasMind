function statusOf(id) {
  return s.current === id
    ? "正在练"
    : s.done.includes(id)
      ? "已通过"
      : s.skipped.includes(id)
        ? "暂跳"
        : node(id).requires.every((parent) => s.done.includes(parent))
          ? "可开始"
          : "待解锁";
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
  return `<button class="snapshot" onclick="openCurrentMap()">
 <strong>${esc(s.plan.stage)}</strong>
 <div class="strip">${sample.map((id) => `<span class="${id === s.current ? "here" : s.done.includes(id) ? "passed" : ""}"><i>${icon(glyph(id), 20)}</i><b>${esc(node(id).title)}</b></span>`).join("")}</div>
 <div class="link"><span>查看知识地图</span>${icon("next", 16)}</div></button>`;
}

// Keep the source DOM alive while the map is open. This also retains selected
// files, form state, open details and sheet scroll positions.
let mapOrigin = null;
function openCurrentMap() {
  if (busy || mapOrigin || !s?.plan || !s.route.length) return;
  mountMap(s, cid, s.current || s.route.at(-1));
}
function mapBack() {
  if (!mapOrigin) return chat();
  const origin = mapOrigin;
  mapOrigin = null;
  app.replaceChildren(origin.dom);
  const changed = cid === origin.cid && s?.revision !== origin.state?.revision;
  cid = origin.cid;
  s = origin.state;
  attempt = origin.attempt;
  attachment = origin.attachment;
  quoteId = origin.quote;
  view++;
  for (const [el, top, left] of origin.scroll) {
    el.scrollTop = top;
    el.scrollLeft = left;
  }
  if (origin.active?.isConnected) {
    origin.active.focus({ preventScroll: true });
    if (origin.selection) origin.active.setSelectionRange(...origin.selection);
  }
  if (changed) toast("地图版本已更新。返回的内容仍保留原版本，请刷新后继续操作。");
}
function mapCommit() {
  if (!mapOrigin) return;
  mapOrigin = null;
}
function mapSyncState(previousRevision) {
  if (!mapOrigin || mapOrigin.cid !== cid ||
      mapOrigin.state?.revision !== previousRevision ||
      mapOrigin.state?.exercise?.id !== s.exercise?.id) return;
  mapOrigin.state = { ...s, mail: mapOrigin.state.mail, letter: mapOrigin.state.letter };
}
function mapPage(html) {
  if (!mapOrigin) return page(html);
  $(".mapScreen").innerHTML = html;
}
function mapLink(coach, key, revision, scope) {
  if (!coach || !key || (!scope && !Number.isInteger(revision))) return "";
  return `<button type="button" class="mapEntry" data-map-coach="${esc(coach)}" data-map-node="${esc(key)}" ${Number.isInteger(revision) ? `data-map-revision="${revision}"` : ""} ${scope ? `data-map-scope="${esc(scope)}"` : ""} onclick="openMapEntry(this)">${icon("map", 17)}在地图中查看</button>`;
}
function practiceMapLink(key) {
  return s?.scopes?.[key] ? mapLink(cid, key, s.revision, s.scopes[key]) : "";
}
function mapPrerequisiteLink(coach, key, revision) {
  return mapLink(coach, key, revision, null).replace(
    'class="mapEntry"', 'class="mapEntry" data-map-current="true"'
  );
}
async function openMapEntry(button) {
  if (busy || mapOrigin) return;
  const { mapCoach: coach, mapNode: key, mapScope: scope } = button.dataset;
  const revision = button.dataset.mapRevision === undefined
    ? null : Number(button.dataset.mapRevision);
  const v = view, who = token;
  button.disabled = true;
  try {
    const fresh = await api("coaches/" + encodeURIComponent(coach));
    if (!button.isConnected || v !== view || who !== token) return;
    const exists = fresh.plan?.nodes.some((n) => n.id === key);
    const valid = exists && (button.dataset.mapCurrent === "true"
      ? !!fresh.scopes?.[key]
      : scope
      ? fresh.scopes?.[key] === scope
      : fresh.revision === revision);
    if (!valid) {
      button.nextElementSibling?.classList.contains("mapRecovery") &&
        button.nextElementSibling.remove();
      const recovery = document.createElement("div");
      recovery.className = "mapRecovery";
      recovery.setAttribute("role", "status");
      recovery.innerHTML = `<p>节点版本已更新，原记录仍可查看。</p>
        ${fresh.plan?.nodes.length ? '<button type="button" class="lite">查看这位私教的当前地图</button>' : ""}
        <button type="button" class="lite">关闭提示</button>`;
      button.after(recovery);
      const controls = recovery.querySelectorAll("button");
      if (controls.length > 1)
        controls[0].onclick = () => {
          recovery.remove();
          mountMap(fresh, coach, fresh.current || fresh.route.at(-1));
        };
      controls[controls.length - 1].onclick = () => recovery.remove();
      return;
    }
    mountMap(fresh, coach, key);
  } catch (e) {
    if (button.isConnected) {
      if (e.message?.includes("会话不存在")) {
        toast("这位私教已不可用，请返回原页面");
      } else {
        toast("无法打开地图，请检查网络后重试");
      }
    }
  } finally {
    button.disabled = false;
  }
}
function mountMap(fresh, coach, key) {
  const active = document.activeElement;
  const scroll = [...app.querySelectorAll("*")]
    .filter((el) => el.scrollTop || el.scrollLeft)
    .map((el) => [el, el.scrollTop, el.scrollLeft]);
  const selection = typeof active?.selectionStart === "number"
    ? [active.selectionStart, active.selectionEnd, active.selectionDirection] : null;
  const dom = document.createDocumentFragment();
  mapOrigin = { dom, cid, state: s, attempt, attachment, quote: quoteId, scroll, active, selection };
  while (app.firstChild) dom.append(app.firstChild);
  if (cid !== coach) {
    attempt = {};
    attachment = [];
    quoteId = null;
  }
  cid = coach;
  s = fresh;
  view++;
  const screen = document.createElement("div");
  screen.className = "mapScreen";
  app.append(screen);
  mapView(key);
}

function layout(focus, all) {
  const points = new Map(), groups = [], depths = new Map();
  const nodes = new Map((s.plan?.nodes || []).map((n) => [n.id, n]));
  function depth(id, visiting = new Set()) {
    if (depths.has(id)) return depths.get(id);
    if (visiting.has(id) || !nodes.has(id)) return 0;
    const next = new Set(visiting);
    next.add(id);
    const d = Math.max(0, ...nodes.get(id).requires.filter((k) => nodes.has(k)).map((k) => depth(k, next) + 1));
    depths.set(id, d);
    return d;
  }
  if (all) {
    for (const id of s.route) {
      if (nodes.has(id)) (groups[depth(id)] ??= []).push(id);
    }
  } else {
    const incoming = (nodes.get(focus)?.requires || []).filter((k) => nodes.has(k));
    const outgoing = s.route.filter((k) => nodes.get(k)?.requires.includes(focus));
    if (incoming.length) groups.push(incoming);
    groups.push([focus]);
    if (outgoing.length) groups.push(outgoing);
  }
  const unit = Math.max(1, parseFloat(getComputedStyle(document.documentElement).fontSize) / 16 || 1);
  const nw = 132 * unit, gap = 26 * unit, rowGap = 46 * unit;
  const canvas = document.createElement("canvas").getContext("2d");
  canvas.font = `600 ${14 * unit}px sans-serif`;
  function lines(title) {
    let count = 1, width = 0;
    for (const ch of Array.from(title)) {
      const size = canvas.measureText(ch).width;
      if (width && width + size > nw - 12 * unit) { count++; width = 0; }
      width += size;
    }
    return count;
  }
  const rows = groups.filter(Boolean);
  const width = Math.max(284 * unit, ...rows.map((g) => g.length * (nw + gap) - gap + 32 * unit));
  let top = 18 * unit;
  rows.forEach((group, row) => {
    const sizes = group.map((id) => (48 + 6 + 20 * lines(nodes.get(id)?.title || "") + 20) * unit);
    group.forEach((id, i) => {
      const x = width / 2 + (i - (group.length - 1) / 2) * (nw + gap);
      points.set(id, { x, y: top, row, height: sizes[i] });
    });
    top += Math.max(...sizes) + rowGap;
  });
  return { width, height: Math.max(100, top - rowGap + 18 * unit), points, nw };
}

const animatedMapCompletions = new Map();
function weakMapNode() {
  const gaps = s.route.filter(id => s.learning?.[id]?.gaps?.length);
  const reviews = (s.reviews || []).filter(r => node(r.node) &&
    (r.focus || r.result === "retry" || r.result === "assisted" || r.days <= 0));
  const ids = [...new Set([...gaps, ...reviews.map(r => r.node)])];
  return ids.length ? ids[(ids.indexOf(mapFocus) + 1) % ids.length] : null;
}
function graphView(focus, all) {
  const { width, height, points, nw } = layout(focus, all);
  const latest = s.history.at(-1);
  const animate = latest?.outcome === "pass" && !latest.review &&
    animatedMapCompletions.get(cid) !== latest.id &&
    !matchMedia("(prefers-reduced-motion: reduce)").matches;
  let animated = false, edges = "", nodes = "";
  for (const [id, p] of points) {
    for (const parent of node(id).requires) {
      const a = points.get(parent);
      if (!a || (!all && id !== focus && parent !== focus)) continue;
      const from = a.y + a.height, to = p.y, mid = (from + to) / 2;
      const side = a.x < width / 2 ? 6 : width - 6;
      const path = p.row - a.row > 1
        ? `M${a.x} ${from} C${a.x} ${from + 20} ${side} ${from + 10} ${side} ${from + 30} L${side} ${to - 24} C${side} ${to - 8} ${p.x} ${to - 18} ${p.x} ${to}`
        : `M${a.x} ${from} C${a.x} ${mid} ${p.x} ${mid} ${p.x} ${to}`;
      edges += `<path d="${path}" class="${s.done.includes(parent) ? "crossed" : ""}" marker-end="url(#arrow)"/>`;
      if (animate && parent === latest.node && !s.done.includes(id) &&
          node(id).requires.every((k) => s.done.includes(k))) {
        animated = true;
        edges += `<circle class="unlockSpark" r="4.5"><animateMotion dur="800ms" path="${path}"/></circle>`;
      }
    }
    const selected = id === focus;
    const due = s.reviews?.some((r) => r.node === id && r.days <= 0);
    const badge = due ? "需复习" : id.startsWith("fix_") && !s.done.includes(id) ? "补练" : "";
    nodes += `<button class="orbit ${selected ? "selected" : ""} ${id === s.current ? "here" : s.done.includes(id) ? "passed" : "future"}"
      style="left:${p.x}px;top:${p.y}px;width:${nw}px" aria-label="${esc(node(id).title)}，${statusOf(id)}"
      aria-pressed="${selected}" data-node="${esc(id)}" onclick="mapSelect(this.dataset.node)">
      <i>${icon(glyph(id), 22)}</i><strong>${esc(node(id).title)}</strong>${badge ? `<em>${badge}</em>` : ""}</button>`;
  }
  if (animated) animatedMapCompletions.set(cid, latest.id);
  return `<div class="graph ${all ? "overview" : ""}" aria-label="知识地图画布">
    <div class="surface" style="width:${width}px;height:${height}px">
      <svg class="edges" width="${width}" height="${height}" aria-hidden="true"><defs><marker id="arrow" markerWidth="7" markerHeight="7" refX="5" refY="3.5" orient="auto"><path d="M1 1L5 3.5 1 6" stroke="#457968" fill="none"/></marker></defs>${edges}</svg>${nodes}
    </div>
    <div class="zoom"><button aria-label="放大" onclick="scaleBy(1.35)">＋</button><button aria-label="缩小" onclick="scaleBy(1/1.35)">−</button>
      ${all ? '<button aria-label="适应全图" onclick="fitMap()">全图</button>' : ""}</div></div>`;
}
let mapFocus, mapMode = "near", scaleBy, fitMap;
function mapSelect(id) {
  if (!node(id)) return;
  mapView(id, mapMode);
  $(".orbit.selected, .timeline .selected")?.focus({ preventScroll: true });
}
function mapLocate(id) {
  if (id && node(id)) mapSelect(id);
}
function mapSearch(input) {
  const q = input.value.trim().toLocaleLowerCase();
  const results = $(".mapMatches");
  results.hidden = !q;
  const matches = q ? s.route.filter((id) => node(id)?.title.toLocaleLowerCase().includes(q)) : [];
  results.innerHTML = matches.map((id) => `<button data-node="${esc(id)}" onclick="mapSelect(this.dataset.node)">${esc(node(id).title)} · ${statusOf(id)}</button>`).join("") ||
    (q ? "<span>没有匹配的节点</span>" : "");
}
function mapView(focus = s.current || s.route.at(-1), mode = "near") {
  if (!s.plan || !s.route.length) return;
  if (!node(focus)) focus = s.current || s.route.at(-1);
  mapFocus = focus;
  mapMode = mode;
  const target = node(focus), all = mode === "all", list = mode === "list";
  const due = s.reviews?.find((r) => r.node === focus && r.days <= 0);
  const weak = weakMapNode();
  const sequence = `<section class="timeline"><h2>${esc(s.plan.goal)}</h2>${s.route.map((id, i) =>
    `<button class="step ${id === focus ? "selected" : ""} ${s.done.includes(id) ? "passed" : ""}" data-node="${esc(id)}" onclick="mapSelect(this.dataset.node)" aria-pressed="${id === focus}"><i class="badge">${s.done.includes(id) ? icon("ok", 18) : i + 1}</i><span class="grow">${esc(node(id).title)}</span><small>${statusOf(id)}</small></button>`).join("")}</section>`;
  const start = !s.pending && (s.exercise ? s.exercise.node === focus :
    focus === s.current || due?.completed);
  const primary = !start ? "查看详情" : s.exercise ? "继续练习" : due?.completed ? "开始复习" : "开始练习";
  mapPage(head("知识地图", "mapBack()", `<button class="textbtn" onclick="mapView(mapFocus,'${all ? "near" : "all"}')">${all ? "局部地图" : "看全图"}</button>`) +
    `<main class="atlasMap ${list ? "linear" : ""}">
      <div class="mapTools"><div class="tab"><button class="${list ? "" : "on"}" onclick="mapView(mapFocus,'near')">地图</button><button class="${list ? "on" : ""}" onclick="mapView(mapFocus,'list')">学习路线</button></div>
      <label class="mapSearch">${icon("search", 17)}<input type="search" aria-label="搜索节点" placeholder="搜索节点名称" oninput="mapSearch(this)"></label>
      <div class="mapMatches" hidden></div>
      <div class="mapLocators"><button onclick="mapLocate(s.current || s.route.at(-1))">${icon("target", 17)}定位当前</button>
      <button ${weak ? "" : "disabled"} onclick="mapLocate(weakMapNode())">待巩固项</button>
      ${s.done.length === s.route.length ? '<span class="mapComplete" role="status">阶段已完成</span>' : ""}</div></div>
      ${list ? sequence : graphView(focus, all)}
      <section class="mapDock"><div class="dockTitle"><span>${statusOf(focus)}</span><h3>${esc(target.title)}</h3>
      ${target.lesson?.minutes ? `<small>${target.lesson.minutes} 分钟</small>` : ""}</div>
      <p class="mapGoal">${esc(target.lesson?.objective || s.plan.goal)}</p>
      <div class="mapActions">${start ? `<button class="primary" onclick="mapPractice(mapFocus)">${primary}</button>
      <button class="mapMore" onclick="nodeLesson(mapFocus)">详情与其他操作</button>` :
        '<button class="primary mapMore" onclick="nodeLesson(mapFocus)">查看详情</button>'}</div></section></main>`);
  if (!list) bindViewport(all, focus);
  else $(".timeline .selected")?.scrollIntoView({ block: "nearest" });
}
function askNode(id) {
  mapCommit();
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
function bindViewport(all, focus) {
  const area = $(".graph"), layer = $(".surface"), pointers = new Map();
  const w = layer.offsetWidth, h = layer.offsetHeight;
  const fit = () => Math.min(area.clientWidth / w, area.clientHeight / h, 1);
  const selected = layer.querySelector(".selected");
  let scale = 1, x = 0, y = 0, moved = false;
  function render() {
    const maxX = Math.max(0, (w * scale - area.clientWidth) / 2) + 42;
    const maxY = Math.max(0, (h * scale - area.clientHeight) / 2) + 42;
    x = Math.max(-maxX, Math.min(maxX, x));
    y = Math.max(-maxY, Math.min(maxY, y));
    layer.style.transform = `translate(${(area.clientWidth - w * scale) / 2 + x}px,${(area.clientHeight - h * scale) / 2 + y}px) scale(${scale})`;
  }
  function centerSelected() {
    if (selected) {
      x = (w / 2 - parseFloat(selected.style.left)) * scale;
      y = (h / 2 - parseFloat(selected.style.top) - selected.offsetHeight / 2) * scale;
    }
    render();
  }
  function transform(f, from, to) {
    const next = Math.max(Math.min(fit(), 0.5), Math.min(2.4, scale * f));
    x = to.x - ((from.x - x) * next) / scale;
    y = to.y - ((from.y - y) * next) / scale;
    scale = next;
    render();
  }
  const center = { x: 0, y: 0 };
  scaleBy = (f) => transform(f, center, center);
  fitMap = () => { scale = fit(); x = y = 0; render(); };
  function relative(e) {
    const r = area.getBoundingClientRect();
    return { x: e.clientX - r.left - r.width / 2, y: e.clientY - r.top - r.height / 2 };
  }
  area.onwheel = (e) => {
    e.preventDefault();
    const p = relative(e);
    transform(e.deltaY < 0 ? 1.15 : 1 / 1.15, p, p);
  };
  function gesture() {
    const [a, b = a] = [...pointers.values()];
    return { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2, d: Math.hypot(a.x - b.x, a.y - b.y) };
  }
  area.onpointerdown = (e) => {
    if (e.target.closest(".zoom") || pointers.size >= 2 || (e.pointerType === "mouse" && e.button !== 0)) return;
    moved = pointers.size > 0;
    pointers.set(e.pointerId, { ...relative(e), initial: relative(e) });
    e.target.setPointerCapture(e.pointerId);
  };
  area.onpointermove = (e) => {
    const old = pointers.get(e.pointerId);
    if (!old) return;
    const p = relative(e);
    if (!moved && Math.hypot(p.x - old.initial.x, p.y - old.initial.y) < 6) return;
    moved = true;
    const from = gesture();
    pointers.set(e.pointerId, { ...p, initial: old.initial });
    const to = gesture();
    transform(from.d > 1 ? to.d / from.d : 1, from, to);
  };
  area.onpointercancel = area.onpointerup = area.onlostpointercapture = (e) => pointers.delete(e.pointerId);
  area.addEventListener("click", (e) => {
    if (moved && e.detail && !e.target.closest(".zoom")) { e.preventDefault(); e.stopPropagation(); }
  }, true);
  centerSelected();
  const observer = new ResizeObserver(() => {
    if (!area.isConnected) return observer.disconnect();
    render();
  });
  observer.observe(area);
}
function mapPractice(key) {
  if (s.pending) return toast("请先确认路线调整");
  if (s.exercise?.node === key) {
    mapCommit();
    return exercise();
  }
  if (s.exercise || (!s.done.includes(key) && key !== s.current))
    return nodeLesson(key);
  if (
    s.done.includes(key) &&
    s.reviews?.some((r) => r.node === key && r.days <= 0)
  ) {
    mapCommit();
    chat();
    return act(
      "talk",
      "带我复习「" + node(key).title + "」，换个情境考考我。",
      key,
    );
  }
  if (key === s.current && node(key).lesson) {
    mapCommit();
    return workNode(key);
  }
  if (key === s.current) {
    mapCommit();
    chat();
    return startLive(false);
  }
  nodeLesson(key);
}
function confirmMapSkip(id) {
  if (id !== s.current || s.pending || s.exercise) return toast("请先完成当前练习或确认路线");
  closeSheet();
  sheet("暂跳当前节点？", `<p>暂跳不会记为通过，后续仍需完成先修。</p>
    <div class="nodeActions"><button class="lite" onclick="closeSheet()">取消</button>
    <button class="primary" onclick="skipMapNode('${id}')">确认暂跳</button></div>`);
}
function skipMapNode(id) {
  if (id !== s.current || s.pending || s.exercise || busy) return;
  closeSheet();
  mapCommit();
  chat();
  act("skip");
}
