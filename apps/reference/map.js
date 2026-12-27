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
  return id===s.current ? "target" : "compass";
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

// Sky layers are decorative. Only graph.edges represents dependencies.
const stillMedia = matchMedia("(prefers-reduced-motion: reduce)");
function mapStill() {
  return stillMedia.matches || document.documentElement.classList.contains("stillMap");
}
function setSkyMotion(off) {
  document.documentElement.classList.toggle("stillMap",off);
  try { localStorage.setItem("atlasStillMap",off ? "1" : "0"); } catch {}
  const button = $(".motionSwitch");
  if (button) {
    button.setAttribute("aria-label", off ? "开启动效" : "暂停动效");
    button.innerHTML = icon(off ? "play" : "pause",21);
  }
  const svg = $(".graph .edges");
  if (svg) mapStill() ? svg.pauseAnimations?.() : svg.unpauseAnimations?.();
  if (off) $(".atlasMap")?.getAnimations({subtree:true}).forEach(a=>a.cancel());
}
try { if (localStorage.getItem("atlasStillMap")==="1") document.documentElement.classList.add("stillMap"); } catch {}
stillMedia.addEventListener?.("change",()=> {
  const svg=$(".graph .edges");
  if (mapStill()) svg?.pauseAnimations?.(); else svg?.unpauseAnimations?.();
});
function skyBackdrop() {
  const rings = Array.from({length:13},(_,n)=>{
    const r=1+n*.11;
    return `<path transform="scale(${r})" d="M -120 6 C -112 -105 -38 -114 8 -75 S 144 -43 112 44 S 36 110 -37 92 S -121 66 -120 6Z"/>`;
  }).join("");
  return `<div class="sky" aria-hidden="true">
    <svg class="stars" viewBox="0 0 460 500" preserveAspectRatio="none" fill="none">
      <defs><pattern id="paperGrid" width="25" height="25" patternUnits="userSpaceOnUse"><circle cx="12" cy="12" r="1" fill="#64576c" opacity=".14"/></pattern></defs>
      <rect width="460" height="500" fill="url(#paperGrid)"/>
      <g stroke-width=".62">
        <g transform="translate(457 18) rotate(-29)" stroke="#cca581" opacity=".3">${rings}</g>
        <g transform="translate(-48 454) rotate(25)" stroke="#af9bc4" opacity=".34">${rings}</g>
      </g>
    </svg><div class="sunrise"></div>
  </div>`;
}
function lineage(focus) {
  const ids = new Set(), pending = [focus];
  while (pending.length) {
    const id=pending.pop(), n=node(id);
    if (!n || ids.has(id)) continue;
    ids.add(id);
    pending.push(...n.requires);
  }
  return s.route.filter(id=>ids.has(id));
}
let traceGoal;
function tracedRoute() {
  if (node(traceGoal).requires.length) return lineage(traceGoal);
  const down = new Set([traceGoal]);
  for (const id of s.route) {
    if (node(id).requires.some(k=>down.has(k))) down.add(id);
  }
  return s.route.filter(id=>down.has(id));
}
function mapTrace() {
  if (mapMode==="trace") return mapView(mapFocus,"near");
  traceGoal=mapFocus;
  mapView(mapFocus, "trace");
}
function flyStep(delta) {
  if (mapMode!=="trace") return;
  const route=tracedRoute();
  const i=route.indexOf(mapFocus);
  if (i>=0 && route[i+delta]) mapSelect(route[i+delta]);
}
function flightControls(focus) {
  const ids=tracedRoute(), index=ids.indexOf(focus);
  return `<div class="flightControls">
    <button aria-label="上一个节点" ${index<=0?"disabled":""} onclick="flyStep(-1)">${icon("back",19)}</button>
    <output aria-live="polite">${index+1} / ${ids.length}</output>
    <button aria-label="下一个节点" ${index===ids.length-1?"disabled":""} onclick="flyStep(1)">${icon("next",19)}</button>
  </div>`;
}
function orbitTransition(before) {
  if (!before || mapStill()) return;
  const area=$(".graph");
  if (!area) return;
  const after=area.querySelector(".selected").getBoundingClientRect();
  const dx=before.left+before.width/2-after.left-after.width/2;
  const dy=before.top+before.height/2-after.top-after.height/2;
  if (Math.hypot(dx,dy)>3) {
    // Move the entire coordinate frame so lines stay attached to their ports.
    const layer=area.querySelector(".surface"), t=layer.style.transform;
    const distance=Math.hypot(dx,dy);
    const travel=Math.min(1,125/distance);
    const flight=layer.animate([{transform:`translate(${dx*travel}px,${dy*travel}px) ${t}`,opacity:travel < 1 ? .55 : 1},{transform:t,opacity:1}],
      {duration:Math.min(340,180+distance*.5),easing:"cubic-bezier(.2,.75,.24,1)"});
    const stop=()=>flight.cancel();
    area.addEventListener("pointerdown",stop,{once:true});
    area.addEventListener("wheel",stop,{once:true});
  }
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
  const parents = (id) => (nodes.get(id)?.requires || []).filter(k => nodes.has(k));
  const children = (id) => s.route.filter(k => nodes.get(k)?.requires.includes(id));
  // Use the original DAG, including cross-links. A boundary node gets a second
  // hop for context. Disconnected topics stay separate even on a short route.
  const visible = new Set(mapMode==="trace" ? tracedRoute() : all ? s.route : [focus, ...parents(focus), ...children(focus)]);
  if (!all && visible.size < 3) {
    for (const id of [...visible]) {
      for (const neighbor of [...parents(id), ...children(id)]) visible.add(neighbor);
    }
  }
  for (const id of s.route) {
    if (nodes.has(id) && visible.has(id)) (groups[depth(id)] ??= []).push(id);
  }
  const rows = groups.filter(Boolean);
  // Stable barycentre ordering keeps siblings close without changing the route.
  function order(layers, adjacent) {
    const ranks = new Map();
    for (const row of layers) {
      const keys = row.map((id, i) => {
        const xs = adjacent(id).filter(k => ranks.has(k)).map(k => ranks.get(k));
        return { id, rank: xs.length ? xs.reduce((a, b) => a + b) / xs.length : (i + .5) / row.length };
      });
      keys.sort((a,b) => a.rank - b.rank);
      keys.forEach(({id}, i) => {
        row[i] = id;
        ranks.set(id, (i + .5) / row.length);
      });
    }
  }
  order(rows, parents);
  order([...rows].reverse(), children);
  order(rows, parents);
  const unit = Math.max(1, parseFloat(getComputedStyle(document.documentElement).fontSize) / 16 || 1);
  const short = matchMedia("(max-height: 740px)").matches;
  const gap = 18 * unit, rowGap = (short ? 24 : all ? 44 : 52) * unit;
  const size = row => (row.length === 1 ? 224 : 166) * unit;
  const width = Math.max(...rows.map(row => (size(row) + gap) * row.length - gap + 40 * unit));
  const height = (short ? 66 : 76) * unit;
  const inset = (short ? 14 : 18) * unit;
  let top = inset;
  rows.forEach((group, row) => {
    const nw = size(group);
    group.forEach((id, i) => {
      const x = width / 2 + (i - (group.length - 1) / 2) * (nw + gap);
      points.set(id, { x, y: top, row, height, nw, branch: group.length > 1 });
    });
    top += height + rowGap;
  });
  return { width, height: top - rowGap + inset, points };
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
  const { width, height, points } = layout(focus, all);
  const latest = s.history.at(-1);
  const trace = mapMode === "trace";
  let trails = "", aircraft = "";
  const animate = latest?.outcome === "pass" && !latest.review && !latest.skill_result &&
    animatedMapCompletions.get(cid) !== latest.id &&
    !mapStill();
  let animated = false, edges = "", nodes = "";
  for (const [id, p] of points) {
    for (const parent of node(id).requires) {
      const a = points.get(parent);
      if (!a) continue;
      const from = a.y + a.height, to = p.y - 6, mid = (from + to) / 2;
      const side = a.x < width / 2 ? 6 : width - 6;
      const path = p.row - a.row > 1
        ? `M${a.x} ${from} C${a.x} ${from + 20} ${side} ${from + 10} ${side} ${from + 30} L${side} ${to - 24} C${side} ${to - 8} ${p.x} ${to - 18} ${p.x} ${to}`
        : `M${a.x} ${from} C${a.x} ${mid} ${p.x} ${mid} ${p.x} ${to}`;
      edges += `<path d="${path}" class="${trace || id === focus || parent === focus ? "linked" : s.done.includes(parent) ? "crossed" : ""}" marker-end="url(#arrow)"/>`;
      if ((trace || parent === focus || id === focus) && p.row < 84) {
        const delay = trace ? Math.min(a.row * .18, 2.5) : parent === focus ? .45 : 0;
        trails += `<path d="${path}" style="--delay:${delay}s"/>`;
        if (!aircraft && !mapStill() && (id === focus || parent === focus)) {
          aircraft = `<g class="aircraft" opacity="0">
            <circle r="11" fill="#ff965c" opacity=".18"/>
            <path d="M9 0 -6 -6 -3 0 -6 6Z" fill="#ff965c" stroke="#fff5ca" stroke-width="1"/>
            <animate attributeName="opacity" values="0;1;1;0" keyTimes="0;.13;.8;1" dur="1.45s" repeatCount="2"/>
            <animateMotion dur="1.45s" rotate="auto" path="${path}" repeatCount="2"/>
          </g>`;
        }
      }
      if (animate && parent === latest.node && !s.done.includes(id) &&
          node(id).requires.every((k) => s.done.includes(k))) {
        animated = true;
        edges += `<circle class="unlockSpark" r="4.5"><animateMotion dur="800ms" path="${path}"/></circle>`;
      }
    }
    const selected = id === focus;
    const due = s.reviews?.some((r) => r.node === id && r.days <= 0);
    const badge = due ? "需复习" : id.startsWith("fix_") && !s.done.includes(id) ? "补练" : "";
    nodes += `<button class="orbit ${selected ? "selected" : ""} ${id === s.current ? "here" : s.done.includes(id) ? "passed" : "future"} ${p.branch ? "branch" : ""}"
      style="left:${p.x}px;top:${p.y}px;width:${p.nw}px;height:${p.height}px" aria-label="${esc(node(id).title)}，${statusOf(id)}"
      aria-pressed="${selected}" data-node="${esc(id)}" onclick="mapSelect(this.dataset.node)">
      <i>${icon(glyph(id), 21)}</i><strong>${esc(node(id).title)}</strong>
      <span class="mapNumber" aria-hidden="true">${s.route.indexOf(id)+1}</span>
      ${id === s.current && !selected ? '<b class="currentDot" aria-hidden="true"></b>' : ""}${badge ? `<em>${badge}</em>` : ""}</button>`;
  }
  if (animated) animatedMapCompletions.set(cid, latest.id);
  const tiny = [...points].map(([id,p]) =>
    `<rect x="${p.x-p.nw/2}" y="${p.y}" width="${p.nw}" height="${p.height}" rx="17"
      fill="${id === focus ? "#342e3c" : s.done.includes(id) ? "#a796b2" : "#c9c4cf"}"/>`).join("");
  return `<div class="graph ${all ? "overview" : ""}" aria-label="知识地图画布">
    ${skyBackdrop()}<div class="surface" style="width:${width}px;height:${height}px">
      <svg class="edges" width="${width}" height="${height}" aria-hidden="true"><defs><marker id="arrow" markerWidth="7" markerHeight="7" refX="5" refY="3.5" orient="auto"><path d="M1 1L5 3.5 1 6" stroke="#92869e" stroke-linecap="round" fill="none"/></marker></defs>${edges}<g class="trails">${trails}</g>${aircraft}</svg>${nodes}
    </div>
    <button class="miniMap" hidden aria-label="缩略导航，按回车查看全图">
      <svg viewBox="0 0 ${width} ${height}" preserveAspectRatio="none" aria-hidden="true">
        ${tiny}<rect class="viewBox" fill="#4271ee1a" stroke="#295cda" stroke-width="1.5" vector-effect="non-scaling-stroke"/>
      </svg>
    </button></div>`;
}
let mapFocus, mapMode = "near", scaleBy, fitMap;
function mapSelect(id) {
  if (!node(id)) return;
  if (mapMode==="trace" && !tracedRoute().includes(id)) return mapView(id,"near");
  const rect = Array.from(document.querySelectorAll(".graph .orbit")).find(el => el.dataset.node === id)?.getBoundingClientRect();
  mapView(id, mapMode, true);
  orbitTransition(rect);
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
function mapView(focus = s.current || s.route.at(-1), mode = "near", zoomToNode = false) {
  if (!s.plan || !s.route.length) return;
  const prior = $(".atlasMap");
  const switched = prior && mapMode !== mode;
  const changed = prior && mapFocus !== focus;
  if (!node(focus)) focus = s.current || s.route.at(-1);
  mapFocus = focus;
  mapMode = mode;
  if (mode!=="trace") traceGoal=null;
  else if (!traceGoal || !node(traceGoal)) traceGoal=focus;
  const target = node(focus), all = mode === "all" || mode === "trace", list = mode === "list";
  const due = s.reviews?.find((r) => r.node === focus && r.days <= 0);
  const weak = weakMapNode();
  const sequence = `<section class="timeline"><h2>${esc(s.plan.goal)}</h2>${s.route.map((id, i) =>
    `<button class="step ${id === focus ? "selected" : ""} ${s.done.includes(id) ? "passed" : ""}" data-node="${esc(id)}" onclick="mapSelect(this.dataset.node)" aria-pressed="${id === focus}"><i class="badge">${s.done.includes(id) ? icon("ok", 18) : i + 1}</i><span class="grow">${esc(node(id).title)}</span><small>${statusOf(id)}</small></button>`).join("")}</section>`;
  const start = !s.pending && (s.exercise ? s.exercise.node === focus :
    focus === s.current || due?.completed);
  const primary = !start ? "查看详情" : s.exercise ? "继续练习" : due?.completed ? "开始复习" : "开始练习";
  const locators = `<div class="mapLocators">
    ${!list ? `<button class="traceSwitch" aria-label="${mode==='trace' ? '退出追踪' : target.requires.length ? '追踪先修' : '追踪后续'}" aria-pressed="${mode==="trace"}" onclick="mapTrace()">${icon("branches",22)}</button>` : ""}
    <button aria-label="定位当前" onclick="mapLocate(s.current || s.route.at(-1))">${icon("locate",21)}</button>
    ${weak ? `<button aria-label="待巩固项" onclick="mapLocate(weakMapNode())">${icon("refresh",20)}</button>` : ""}
    </div>`;
  mapPage(head("知识地图", "mapBack()", `<button class="mapSwitch" onclick="mapView(mapFocus,'${all ? "near" : "all"}')">${icon(all ? "target" : "fit",17)}${all ? "局部地图" : "看全图"}</button>`) +
    `<main class="atlasMap ${list ? "linear" : "flightMap"} ${mode==="trace" ? "tracing" : ""}">
      <div class="mapTools">
        ${list ? "" : `<button class="motionSwitch" aria-label="${mapStill()?"开启动效":"暂停动效"}" onclick="setSkyMotion(!mapStill())">${icon(mapStill()?"play":"pause",21)}</button>`}
        <label class="mapSearch">${icon("search",19)}<input type="search" aria-label="搜索节点" placeholder="搜索节点" oninput="mapSearch(this)"></label>
        <div class="tab">
          <button aria-pressed="${!list}" aria-label="地图" onclick="mapView(mapFocus,'near')">${icon("map",20)}</button>
          <button aria-pressed="${list}" aria-label="学习路线" onclick="mapView(mapFocus,'list')">${icon("list",20)}<span>学习路线</span></button>
        </div>
        <div class="mapMatches" hidden></div>
      </div>
      ${list ? sequence : graphView(focus, all)}
      <div class="mapBar">${locators}
        ${s.done.length === s.route.length ? '<span class="mapComplete" role="status">阶段已完成</span>' : ""}
        ${list ? "" : `<div class="zoom">
          <button aria-label="缩小" onclick="scaleBy(1/1.35)">${icon("minus",21)}</button>
          <button aria-label="适应全图" onclick="fitMap()">${icon("fit",19)}</button>
          <button aria-label="放大" onclick="scaleBy(1.35)">${icon("add",21)}</button></div>`}
      </div>
      <section class="mapDock">
        <div class="mapMeta"><span data-status="${statusOf(focus)}">${mode==="trace" ? node(traceGoal).requires.length ? "先修路径" : "后续路径" : statusOf(focus)}</span>
          ${mode==="trace" ? flightControls(focus) : `
          <div class="mapProgress" role="progressbar" aria-label="已通过节点" aria-valuenow="${s.done.length}" aria-valuemin="0" aria-valuemax="${s.route.length}"><i style="width:${100*s.done.length/s.route.length}%"></i></div>${s.done.length}/${s.route.length}`}
        </div>
        <div class="dockTitle"><h3>${esc(target.title)}</h3>
          ${target.lesson?.minutes ? `<span>${icon("clock",17)}${target.lesson.minutes} 分钟</span>` : ""}</div>
        ${target.lesson?.objective && target.lesson.objective !== target.title ? `<p class="mapGoal">${esc(target.lesson.objective)}</p>` : ""}
        <div class="mapActions">${!s.pending ? `<button type="button" class="mapAsk" aria-label="就此节点提问" onclick="askNode(mapFocus)">${icon("chat",22)}</button>` : ""}${start ? `<button class="mapMore" aria-label="详情与其他操作" onclick="nodeLesson(mapFocus)">${icon("detail",21)}</button>
          <button class="primary" onclick="mapPractice(mapFocus)">${icon("play",18)}${primary}</button>` :
          `<button class="mapMore primary" onclick="nodeLesson(mapFocus)">${icon("detail",19)}查看详情</button>`}</div>
      </section></main>`);
  if (!list) bindViewport(all, focus, zoomToNode);
  else $(".timeline .selected")?.scrollIntoView({ block: "nearest" });
  if (mode !== "trace") atlasMotion.browse($(".mapDock"),focus,s.route);
  if (!mapStill()) {
    const easing = "cubic-bezier(.2,.75,.24,1)";
    if (switched || !prior)
      $(".graph, .timeline")?.animate([{opacity:.5,transform:"translateY(5px)"},{opacity:1,transform:"none"}],{duration:195,easing});
    if (changed)
      document.querySelectorAll(".mapDock .dockTitle,.mapDock .mapGoal").forEach(el=>
        el.animate([{opacity:.45,transform:"translateY(4px)"},{opacity:1,transform:"none"}],{duration:175,easing}));
  }
}
function askNode(id, reading = false) {
  if (busy || !node(id) || s.pending) return;
  mapCommit();
  chat();
  const field = $("#text");
  if (field) {
    const prompt = reading
      ? "请结合我之前的尝试，带我跟着「" + node(id).title + "」的节点资料练一步。"
      : "帮我讲讲「" + node(id).title + "」";
    const draft=field.value.startsWith(prompt) ? field.value : prompt + (field.value ? "\n" + field.value : "");
    if (draft.length > field.maxLength) return toast("草稿太长了，请先精简几句");
    field.value = draft;
    field.dataset.topic=id;
    field.dataset.question=prompt;
    draftText(field);
    field.focus();
  }
}
function bindViewport(all, focus, zoomToNode) {
  const area = $(".graph"), layer = $(".surface"), pointers = new Map();
  const w = layer.offsetWidth, h = layer.offsetHeight;
  const fit = () => Math.min(area.clientWidth / w, area.clientHeight / h, 1);
  const selected = layer.querySelector(".selected");
  area.ondblclick = e=>{
    if (e.target.closest("button")) return;
    transform(1.55,relative(e),center);
  };
  const mini = area.querySelector(".miniMap"), box = mini.querySelector(".viewBox");
  mini.style.width = Math.max(52, Math.min(86, 78 * w / h)) + "px";
  mini.style.height = Math.max(52, Math.min(78, 86 * h / w)) + "px";
  mini.onclick = e => {
    if (!e.detail) return fitMap();
    const r = mini.querySelector("svg").getBoundingClientRect();
    x = (.5 - (e.clientX - r.left) / r.width) * w * scale;
    y = (.5 - (e.clientY - r.top) / r.height) * h * scale;
    touched = true;
    render();
  };
  let scale = 1, x = 0, y = 0, moved = false, touched = false;
  function render() {
    const maxX = Math.max(0, (w * scale - area.clientWidth) / 2) + 42;
    const maxY = Math.max(0, (h * scale - area.clientHeight) / 2) + 42;
    x = Math.max(-maxX, Math.min(maxX, x));
    y = Math.max(-maxY, Math.min(maxY, y));
    layer.classList.toggle("condensed", scale < .94);
    layer.classList.toggle("compact", scale < .69);
    layer.classList.toggle("distant", scale < .39);
    layer.style.setProperty("--label", Math.max(17,16/scale).toFixed(2)+"px");
    const sky=area.querySelector(".stars");
    sky.style.transform=`translate(${Math.tanh(x/340)*15}px,${Math.tanh(y/340)*16}px)`;
    const vw = area.clientWidth / scale, vh = area.clientHeight / scale;
    const left = (w - vw)/2 - x/scale, top = (h - vh)/2 - y/scale;
    mini.hidden = w <= vw + 1 && h <= vh + 1;
    if (!mini.hidden) {
      box.setAttribute("x", Math.max(0,left));
      box.setAttribute("y", Math.max(0,top));
      box.setAttribute("width", Math.min(w,left+vw)-Math.max(0,left));
      box.setAttribute("height", Math.min(h,top+vh)-Math.max(0,top));
    }
    layer.style.transform = `translate(${(area.clientWidth - w * scale) / 2 + x}px,${(area.clientHeight - h * scale) / 2 + y}px) scale(${scale})`;
  }
  function centerSelected() {
    if (selected) {
      x = w * scale <= area.clientWidth ? 0 : (w / 2 - parseFloat(selected.style.left)) * scale;
      y = h * scale <= area.clientHeight ? 0 : (h / 2 - parseFloat(selected.style.top) - selected.offsetHeight / 2) * scale;
    }
    render();
  }
  function transform(f, from, to) {
    touched = true;
    const next = Math.max(Math.min(fit(), 0.5), Math.min(2.4, scale * f));
    x = to.x - ((from.x - x) * next) / scale;
    y = to.y - ((from.y - y) * next) / scale;
    scale = next;
    render();
  }
  const center = { x: 0, y: 0 };
  // Keep the destination logical state for repeated taps, but start the next
  // movement from the currently painted frame. A new finger takes over there.
  let glide;
  function easeViewport(change) {
    const start = getComputedStyle(layer).transform;
    layer.getAnimations().forEach(a=>a.cancel());
    change();
    if (mapStill() || !layer.animate) return;
    glide=layer.animate([{transform:start},{transform:layer.style.transform}],
      {duration:245,easing:"cubic-bezier(.2,.72,.22,1)"});
  }
  function takeOver() {
    if (glide?.playState !== "running") return;
    const matrix = new DOMMatrixReadOnly(getComputedStyle(layer).transform);
    glide.cancel();
    scale=matrix.a;
    x=matrix.e-(area.clientWidth-w*scale)/2;
    y=matrix.f-(area.clientHeight-h*scale)/2;
    render();
  }
  scaleBy = f => easeViewport(()=>transform(f, center, center));
  fitMap = () => easeViewport(()=>{ touched = true; zoomToNode = false; scale = fit(); x = y = 0; render(); });
  function relative(e) {
    const r = area.getBoundingClientRect();
    return { x: e.clientX - r.left - r.width / 2, y: e.clientY - r.top - r.height / 2 };
  }
  area.onwheel = (e) => {
    e.preventDefault();
    takeOver();
    const p = relative(e);
    transform(e.deltaY < 0 ? 1.15 : 1 / 1.15, p, p);
  };
  function gesture() {
    const [a, b = a] = [...pointers.values()];
    return { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2, d: Math.hypot(a.x - b.x, a.y - b.y) };
  }
  area.onpointerdown = (e) => {
    takeOver();
    if (e.target.closest(".miniMap") || pointers.size >= 2 || (e.pointerType === "mouse" && e.button !== 0)) return;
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
    if (moved && e.detail && !e.target.closest(".miniMap")) { e.preventDefault(); e.stopPropagation(); }
  }, true);
  function initialView() {
    // Keep a readable trace stationary as the learner steps between siblings.
    if (all && (!zoomToNode || (mapMode === "trace" && fit() >= .69))) {
      scale=fit(); x=y=0; render(); return;
    }
    scale = all ? 1 : Math.max(.79, fit());
    if (!all && scale === fit()) { x = y = 0; render(); }
    else centerSelected();
  }
  initialView();
  const observer = new ResizeObserver(() => {
    if (!area.isConnected) return observer.disconnect();
    if (!touched) initialView(); else render();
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
