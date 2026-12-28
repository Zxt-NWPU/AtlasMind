function statusOf(id) {
  const n = node(id);
  if (!n || !Array.isArray(s?.route) || !s.route.includes(id)) return "待解锁";
  const done = s.done || [], skipped = s.skipped || [];
  return s.current === id
    ? "正在练"
    : done.includes(id)
      ? "已通过"
      : skipped.includes(id)
        ? "暂跳"
        : Array.isArray(n.requires) && n.requires.every((parent) => done.includes(parent))
          ? "可开始"
          : "待解锁";
}
// Abstract local symbols give nodes variety without implying course-specific
// meaning. Keep the existing icon(glyph(id)) route-preview contract.
const mapGlyphPaths = Object.freeze({
  mapUnit: "M12 3 20 7.5v9L12 21l-8-4.5v-9Z M4 7.5 12 12l8-4.5 M12 12v9",
  mapLayers: "M12 3 21 8l-9 5-9-5Z M3 12l9 5 9-5 M3 16l9 5 9-5",
  mapFacet: "M12 3 21 12l-9 9-9-9Z M12 3v18 M3 12h18 M7.5 7.5l9 9 M16.5 7.5l-9 9",
  mapLinks: "M7.1 7.1l3.2 7.8 M16.9 7.1l-3.2 7.8 M8 5h8 M8 5a3 3 0 1 1-6 0 3 3 0 1 1 6 0 M22 5a3 3 0 1 1-6 0 3 3 0 1 1 6 0 M15 18a3 3 0 1 1-6 0 3 3 0 1 1 6 0",
  mapPrism: "M8 3h8l5 9-5 9H8l-5-9Z M8 3l-1 9 1 9 M16 3l1 9-1 9 M3 12h18",
  mapPetal: "M12 12C1 13 2 3 7 3c4 0 5 5 5 9Zm0 0C11 1 21 2 21 7c0 4-5 5-9 5Zm0 0c11-1 10 9 5 9-4 0-5-5-5-9Zm0 0C13 23 3 22 3 17c0-4 5-5 9-5Z",
  mapTiles: "M5 3h4v4H5Z M15 3h4v4h-4Z M5 17h4v4H5Z M15 17h4v4h-4Z M7 7v10 M17 7v10 M9 5h6 M9 19h6 M9 12h6",
  mapLoops: "M6.8 9.5 4.2 12a4.1 4.1 0 0 0 5.8 5.8l3.8-3.8a4.1 4.1 0 0 0-.2-6 M17.2 14.5l2.6-2.5A4.1 4.1 0 0 0 14 6.2L10.2 10a4.1 4.1 0 0 0 .2 6",
  mapRosette: "M12 3 15 7.5 20.2 7.3 18 12l2.2 4.7-5.2-.2L12 21l-3-4.5-5.2.2L6 12 3.8 7.3l5.2.2Z M12 8l3.5 4-3.5 4-3.5-4Z",
  mapWeave: "M5 4h14v16H5Z M5 9l9-5 M5 15 19 7 M10 20l9-5 M9 4l10 16 M5 8l7 12",
});
Object.assign(paths, mapGlyphPaths);
const mapGlyphs = Object.freeze(Object.keys(mapGlyphPaths));
function glyph(id) {
  if (typeof id !== "string" || !id) return "mapUnit";
  const identity = (cid || "atlas") + ":" + id;
  let hash = 2166136261;
  for (let i = 0; i < identity.length; i++)
    hash = Math.imul(hash ^ identity.charCodeAt(i), 16777619);
  return mapGlyphs[(hash >>> 0) % mapGlyphs.length];
}
function routePreview() {
  const start = Math.max(
    0,
    Math.min(s.route.length - 3, s.route.indexOf(s.current) - 1),
  );
  const sample = s.route.slice(start, start + 3);
  return `<button class="snapshot" onclick="openCurrentMap()">
 <strong>${esc(s.plan.stage)}</strong>
 <div class="strip sp-track">${sample.map((id) => `<span class="${id === s.current ? "here" : s.done.includes(id) ? "passed" : ""}"><i>${icon(glyph(id), 20)}</i><b>${esc(node(id).title)}</b></span>`).join("")}</div>
 <div class="link"><span>查看知识地图</span>${icon("next", 16)}</div></button>`;
}

// Keep the source DOM alive while the map is open. This also retains selected
// files, form state, open details and sheet scroll positions.
let mapOrigin = null;
let mapReturns = [], mapEntrySerial = 0, mapUrlUndo = null, mapIgnoreHash = null;
const mapRestoredViews = new Map();
function mapViewCurrent(v) { return view === v || mapRestoredViews.get(v) === view; }
function mapResumeBranch(previous) {
  const entry = mapReturns.at(-1);
  if (entry && entry.owner === token && entry.coach === cid && entry.view === previous)
    entry.view = view;
}
function mapClearNavigation(clearUrl = false) {
  if (mapUrlUndo) mapFinishUrlUndo();
  const hadNavigation = !!mapOrigin || !!mapReturns.length;
  mapOrigin = null;
  mapReturns = [];
  ++mapEntrySerial;
  mapRestoredViews.clear();
  if (clearUrl || hadNavigation) {
    const url = new URL(location.href);
    if (url.hash.startsWith("#map?")) url.hash = "";
    history.replaceState(null, "", url);
  }
}
function openCurrentMap() {
  if (busy || mapOrigin || !s?.plan || !Array.isArray(s.route) || !s.route.length) return;
  return mapReadEntry(cid, s.current || s.route.at(-1), null, null, null, true);
}
function mapRecoveryContent(message, actions) {
  return `<div class="mapRecovery"><p role="status">${esc(message)}</p>
    <div class="mapRecoveryActions">${actions.map((a, i) =>
      `<button type="button" class="${i === 0 ? "primary" : "lite"}" data-map-action="${i}">${esc(a.label)}</button>`).join("")}</div></div>`;
}
function mapShowRecovery(button, title, message, actions) {
  const html = mapRecoveryContent(message, actions);
  let box, dismiss;
  if (button?.isConnected) {
    if (button.nextElementSibling?.classList.contains("mapRecovery")) button.nextElementSibling.remove();
    button.insertAdjacentHTML("afterend", html);
    box = button.nextElementSibling;
  } else {
    const opener = document.activeElement;
    closeSheet();
    sheet(title, html);
    const overlay = $(".sheet");
    overlay.classList.add("mapRecoverySheet");
    box = $(".sheet .mapRecovery");
    dismiss = () => {
      closeSheet();
      if (!mapOrigin && location.hash.startsWith("#map?")) {
        const url = new URL(location.href);
        url.hash = "";
        history.replaceState(null, "", url);
      }
      if (opener?.isConnected) opener.focus({ preventScroll: true });
    };
    overlay.addEventListener("click", e => {
      if (e.target === overlay || e.target.closest('[aria-label="关闭"]')) {
        e.preventDefault(); e.stopPropagation(); dismiss();
      }
    }, true);
    overlay.addEventListener("keydown", e => {
      if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); dismiss(); return; }
      if (e.key !== "Tab") return;
      const controls = [...overlay.querySelectorAll("button:not([disabled]), summary")]
        .filter(el => el.getClientRects().length);
      if (e.shiftKey && document.activeElement === controls[0]) {
        e.preventDefault(); controls.at(-1)?.focus();
      } else if (!e.shiftKey && document.activeElement === controls.at(-1)) {
        e.preventDefault(); controls[0]?.focus();
      }
    });
  }
  const inline = !!button?.isConnected;
  box.querySelectorAll("[data-map-action]").forEach((control, i) => {
    control.onclick = () => {
      if (actions[i].keepOpen) return actions[i].run?.(box, control, dismiss);
      if (inline) box.remove(); else if (!actions[i].run) dismiss(); else closeSheet();
      if (!actions[i].run && inline) button.focus({ preventScroll: true });
      actions[i].run?.();
    };
  });
  if (!inline) box.querySelector("button")?.focus({ preventScroll: true });
  return box;
}
function mapActionNotice(key) {
  const host = $(".nodeDetailSheet .panel");
  const message = "无法核对路线，请检查网络后重试。";
  if (!host) {
    if ($(".mapRecoverySheet [data-map-check]")) return;
    const box = mapShowRecovery(null, "无法核对路线", message, [
      { label: "重试核对", keepOpen: true, run: async (box, control, dismiss) => {
        control.disabled = true;
        control.setAttribute("aria-busy", "true");
        if (await mapActionReady(key) && box.isConnected) {
          dismiss();
          toast("路线已核对，请再次选择操作");
        }
        if (control.isConnected) {
          control.disabled = false;
          control.removeAttribute("aria-busy");
        }
      } },
      { label: "关闭提示" },
    ]);
    box.dataset.mapCheck = key;
    return;
  }
  host.querySelector(":scope > .mapRecovery")?.remove();
  host.insertAdjacentHTML("beforeend", mapRecoveryContent(message, [
    { label: "重试核对" }, { label: "关闭提示" },
  ]));
  const box = host.querySelector(":scope > .mapRecovery");
  const [retry, dismiss] = box.querySelectorAll("button");
  retry.onclick = async () => {
    retry.disabled = true;
    if (await mapActionReady(key)) {
      box.remove();
      toast("路线已核对，请再次选择操作");
    }
    if (retry.isConnected) retry.disabled = false;
  };
  dismiss.onclick = () => { box.remove(); host.querySelector("button")?.focus({ preventScroll: true }); };
  retry.focus();
}
async function mapOpenHome() {
  mapClearNavigation(true);
  const who = token, expected = view + 1;
  try { await home(); }
  catch {
    if (token !== who || view !== expected) return;
    mapShowRecovery(null, "无法读取私教列表", "请检查网络连接。", [
      { label: "重试返回列表", run: () => { void mapOpenHome(); } },
      { label: "返回原页面" },
    ]);
  }
}
function mapBack(fromHistory = false) {
  if (!mapOrigin) return chat();
  const origin = mapOrigin;
  mapOrigin = null;
  mapRestoreSource(origin);
  mapRestoreUrl(origin, fromHistory);
}
function mapRestoreUrl(origin, fromHistory = false) {
  if (!origin?.url) return;
  if (!fromHistory && origin.pushed && history.state?.atlasMap === origin.urlKey) {
    let resolve;
    const promise = new Promise(done => { resolve = done; });
    mapUrlUndo = { promise, resolve, url: origin.url, state: origin.urlState };
    mapUrlUndo.timer = setTimeout(mapFinishUrlUndo, 800);
    history.back();
  } else history.replaceState(origin.urlState || null, "", origin.url);
}
function mapFinishUrlUndo() {
  const undo = mapUrlUndo;
  if (!undo) return;
  clearTimeout(undo.timer);
  mapUrlUndo = null;
  history.replaceState(undo.state || null, "", undo.url);
  mapIgnoreHash = location.href;
  undo.resolve();
}
function mapUrl(coach, key, scope) {
  const url = new URL(location.href);
  url.hash = "map?" + new URLSearchParams({ coach, node: key, ...(scope ? { scope } : {}) });
  return url.href;
}
function mapOpenLocation() {
  if (!token || !account || !location.hash.startsWith("#map?")) return;
  const q = new URLSearchParams(location.hash.slice(5));
  const coach = q.get("coach"), key = q.get("node"), scope = q.get("scope");
  if (![coach, key].every(x => x && /^[\w-]{1,128}$/.test(x))) {
    mapShowRecovery(null, "地图链接无效", "链接缺少有效的私教或节点信息。", [
      { label: "返回私教列表", run: mapOpenHome },
    ]);
    return;
  }
  return mapReadEntry(coach, key, null, scope || null);
}
window.addEventListener("popstate", () => {
  if (mapUrlUndo) return mapFinishUrlUndo();
  if (!token) {
    if (location.hash.startsWith("#map?")) mapClearNavigation(true);
    return;
  }
  if (mapOrigin && $(".sheet")) {
    closeSheet();
    history.pushState({ atlasMap: mapOrigin.urlKey }, "", mapUrl(cid, mapFocus, s.scopes?.[mapFocus]));
    mapOrigin.pushed = true;
    return;
  }
  if (mapOrigin) return mapBack(true);
  if (mapReturns.length) return mapReturnToMap(true);
  if (location.hash.startsWith("#map?")) void mapOpenLocation();
});
window.addEventListener("hashchange", event => {
  if (event.newURL !== location.href) return;
  if (mapIgnoreHash === event.newURL) { mapIgnoreHash = null; return; }
  mapIgnoreHash = null;
  if (location.hash.startsWith("#map?") && !mapOrigin) void mapOpenLocation();
});
function mapDestinationKey(back = app.querySelector('header [aria-label="返回"], header [aria-label="返回私教"]')) {
  if (!back) return null;
  return JSON.stringify([back.getAttribute("onclick"), back.getAttribute("aria-label"),
    app.querySelector(":scope > main")?.className || ""]);
}
app.addEventListener("click", event => {
  const back = event.target.closest('header [aria-label="返回"], header [aria-label="返回私教"]');
  const entry = mapReturns.at(-1);
  if (!back || !entry || mapOrigin || entry.owner !== token || entry.coach !== cid || entry.view !== view ||
      !entry.destination || entry.destination !== mapDestinationKey(back)) return;
  event.preventDefault(); event.stopImmediatePropagation();
  if (busy) return toast("请等待当前操作完成");
  void mapReturnToMap();
}, true);
app.addEventListener("click", () => { if (mapOrigin) mapSyncUrl(); });
function mapSyncUrl() {
  if (!mapOrigin || !mapFocus || !s?.scopes?.[mapFocus]) return;
  history.replaceState({ ...(history.state || {}), ...(mapOrigin.pushed ? { atlasMap: mapOrigin.urlKey } : {}) },
    "", mapUrl(cid, mapFocus, s.scopes[mapFocus]));
}
// A retained plan can still describe nodes no longer on the active route.
function mapRefreshTarget(state, key) {
  const ids = new Set(state.plan?.nodes?.map(n => n.id));
  const route = state.route?.filter(id => ids.has(id)) || [];
  return route.includes(key) ? key : route.includes(state.current) ? state.current : route.at(-1);
}
function mapRefreshMode(target) {
  if (mapMode === "trace" && (!node(traceGoal) || !s.route.includes(traceGoal) ||
      !tracedRoute().includes(target))) return "near";
  return mapMode;
}
// Actions that leave the map must use the same route and exercise that were
// shown. A changed route is displayed first and requires another explicit click.
async function mapActionReady(key) {
  const origin = mapOrigin;
  if (!origin) return true;
  const focus = mapFocus;
  const selection = mapSelectionSerial;
  if (busy || !node(key) || focus !== key ||
      (origin.checking && origin.checking.selection === selection)) return false;
  const who = token, v = view, coach = cid, revision = s.revision, scope = s.scopes?.[key];
  const check = { selection };
  origin.checking = check;
  try {
    const fresh = await api("coaches/" + encodeURIComponent(coach));
    if (mapOrigin !== origin || origin.checking !== check || who !== token || v !== view ||
        cid !== coach || mapSelectionSerial !== selection || mapFocus !== focus) return false;
    const target = mapRefreshTarget(fresh, key);
    if (target !== key || fresh.revision !== revision || (scope && fresh.scopes?.[key] !== scope)) {
      const snapshot = target === key ? mapCaptureViewport?.() : null;
      s = fresh;
      closeSheet();
      if (target) mapView(target, mapRefreshMode(target), false, snapshot);
      else mapBack();
      toast("路线已变化，请核对地图后再操作");
      return false;
    }
    s = fresh;
    return true;
  } catch {
    if (mapOrigin === origin && origin.checking === check && who === token && v === view &&
        cid === coach && mapSelectionSerial === selection && mapFocus === focus)
      mapActionNotice(key);
    return false;
  } finally { if (origin.checking === check) origin.checking = null; }
}
function mapRestoreSource(origin) {
  if (!origin || origin.owner !== token || origin.name !== account?.name) return;
  mapOrigin = null;
  app.replaceChildren(origin.dom);
  const changed = origin.latest && origin.latest.revision !== origin.state?.revision;
  cid = origin.cid;
  s = origin.state;
  attempt = origin.attempt;
  attachment = origin.attachment;
  quoteId = origin.quote;
  chatHistory = origin.history;
  ++view;
  mapResumeBranch(origin.view);
  for (const [old, restored] of mapRestoredViews)
    if (restored === origin.view) mapRestoredViews.set(old, view);
  mapRestoredViews.set(origin.view, view);
  const field = $("#text");
  const draft = cid && sessionStorage.getItem("draft:" + cid);
  if (field && draft !== null && draft !== false) {
    field.value = draft;
    mapDraftTopic(field);
    draftText(field);
  }
  for (const [el, top, left] of origin.scroll) {
    el.scrollTop = top;
    el.scrollLeft = left;
  }
  if (origin.active?.isConnected) {
    origin.active.focus({ preventScroll: true });
    if (origin.selection) origin.active.setSelectionRange(...origin.selection);
  }
  if (changed) mapSourceNotice(origin);
  else if (origin.cid) void mapCheckSource(origin);
}
function mapDraftTopic(field) {
  try {
    const topic = JSON.parse(sessionStorage.getItem("mapTopic:" + cid) || "null");
    if (topic && s?.scopes?.[topic.id] === topic.scope && field.value.startsWith(topic.question)) {
      if (topic.kind === "resource") {
        delete field.dataset.topic;
        field.dataset.resourceNode = topic.id;
      } else {
        delete field.dataset.resourceNode;
        field.dataset.topic = topic.id;
      }
      field.dataset.question = topic.question;
    } else {
      delete field.dataset.topic;
      delete field.dataset.resourceNode;
      delete field.dataset.question;
    }
  } catch {
    delete field.dataset.topic;
    delete field.dataset.resourceNode;
    delete field.dataset.question;
  }
}
function mapSourceNotice(origin) {
  if (app.querySelector(".mapSourceNotice")) return;
    const notice = document.createElement("div");
    notice.className = "mapRecovery mapSourceNotice";
    notice.setAttribute("role", "status");
    notice.innerHTML = '<span>来源版本已变化，原草稿仍保留。</span> <button type="button">查看最新私教</button>';
    notice.querySelector("button").onclick = () => mapRefreshSource(origin, notice);
    app.prepend(notice);
}
async function mapCheckSource(origin) {
  const v = view;
  try {
    const fresh = await api("coaches/" + encodeURIComponent(origin.cid));
    if (origin.owner !== token || cid !== origin.cid || v !== view) return;
    if (fresh.revision !== origin.state?.revision) { origin.latest = fresh; mapSourceNotice(origin); }
  } catch { /* The preserved source remains usable offline. */ }
}
function mapCommit() {
  if (!mapOrigin) return;
  // Preserve both levels when an explicit map action opens a conversation or
  // exercise. Detaching keeps the viewport, sheet and form controls alive.
  const screen = app.querySelector(".mapScreen");
  if (screen) {
    const dom = document.createDocumentFragment();
    const scroll = [...app.querySelectorAll("*")].filter(el => el.scrollTop || el.scrollLeft)
      .map(el => [el, el.scrollTop, el.scrollLeft]);
    const entry = { origin: mapOrigin, dom, coach: cid, owner: token,
      name: account?.name, view, state: s, focus: mapFocus, mode: mapMode, trace: traceGoal, scroll,
      active: document.activeElement,
      viewport: { scaleBy, fitMap, mapReveal, snapshot: mapCaptureViewport?.() } };
    mapReturns.push(entry);
    // Some actions render chat and then an exercise synchronously. Capture the
    // final destination, so nested pages first execute their own back action.
    queueMicrotask(() => {
      if (mapReturns.at(-1) === entry && entry.owner === token && entry.coach === cid &&
          entry.view === view && !app.querySelector(".mapScreen"))
        entry.destination = mapDestinationKey();
    });
    while (app.firstChild) dom.append(app.firstChild);
    // The visible destination is no longer the map. Reloading here must not
    // reopen a stale map URL over the active conversation or exercise.
    if (mapOrigin.url) history.replaceState(mapOrigin.urlState || null, "", mapOrigin.url);
  }
  mapOrigin = null;
}
async function mapRefreshSource(origin, notice) {
  if (origin.owner !== token || !origin.cid || !notice.isConnected) return;
  const v = view, owner = token;
  notice.querySelector("button").disabled = true;
  try {
    const fresh = await api("coaches/" + encodeURIComponent(origin.cid));
    if (owner !== token || v !== view || !notice.isConnected) return;
    const field = $("#text"), draft = field?.value, files = attachment, quote = quoteId;
    const savedAttempt = attempt;
    cid = origin.cid; s = fresh; attachment = files;
    attempt = savedAttempt?.id && savedAttempt.id === fresh.exercise?.id ? savedAttempt : {};
    quoteId = null;
    ++view;
    chat();
    if (draft && $("#text")) { $("#text").value = draft; draftText($("#text")); }
    if (quote && historyIndex(quote) >= 0 && $("#text")) setQuote(historyIndex(quote));
    toast("已重新读取当前私教");
  } catch {
    if (notice.isConnected) {
      notice.querySelector("span").textContent = "无法读取最新私教，原草稿仍保留。";
      notice.querySelector("button").textContent = "重新读取最新私教";
    }
  }
  finally { if (notice.isConnected) notice.querySelector("button").disabled = false; }
}
async function mapReturnToMap(fromHistory = false) {
  const entry = mapReturns.at(-1);
  if (!entry || entry.owner !== token || entry.name !== account?.name || entry.coach !== cid) return false;
  if (entry.loading) return true;
  entry.loading = true;
  const v = view;
  let progress;
  const timer = setTimeout(() => {
    if (entry !== mapReturns.at(-1) || token !== entry.owner || view !== v || $(".mapRecoverySheet")) return;
    progress = document.createElement("div");
    progress.className = "mapReadProgress";
    progress.setAttribute("role", "status");
    progress.textContent = "正在返回地图…";
    app.prepend(progress);
  }, 300);
  try {
    const fresh = await api("coaches/" + encodeURIComponent(entry.coach));
    if (entry !== mapReturns.at(-1) || token !== entry.owner || view !== v || cid !== entry.coach) return true;
    mapReturns.pop();
    app.replaceChildren(entry.dom);
    mapOrigin = entry.origin;
    if (fromHistory) mapOrigin.pushed = false;
    if (mapOrigin.cid === entry.coach) mapOrigin.latest = fresh;
    s = fresh; cid = entry.coach; view++;
    const target = mapRefreshTarget(fresh, entry.focus);
    const keptFocus = target === entry.focus;
    history.replaceState({ ...(history.state || {}), ...(mapOrigin.pushed ? { atlasMap: mapOrigin.urlKey } : {}) },
      "", target ? mapUrl(cid, target, fresh.scopes?.[target]) : mapOrigin.url || "/");
    mapFocus = entry.focus; mapMode = entry.mode; traceGoal = entry.trace;
    ({ scaleBy, fitMap, mapReveal } = entry.viewport);
    if (fresh.revision !== entry.state.revision || !keptFocus) {
      if (!target) { mapBack(); return true; }
      closeSheet();
      const mode = mapRefreshMode(target);
      mapView(target, mode, false, keptFocus ? entry.viewport?.snapshot : null);
      if (!keptFocus) toast("原选节点已移除，已定位到当前学习节点。");
      else toast("地图已更新，请核对当前节点");
      if (mode === "list" && keptFocus) {
        const oldTimeline = entry.scroll.find(([el]) => el?.classList?.contains("timeline"));
        const timeline = $(".mapScreen .timeline");
        if (oldTimeline && timeline) {
          timeline.scrollTop = oldTimeline[1];
          timeline.scrollLeft = oldTimeline[2];
        }
      }
    } else {
      for (const [el, top, left] of entry.scroll) { el.scrollTop = top; el.scrollLeft = left; }
      if (entry.active?.isConnected) entry.active.focus({ preventScroll: true });
    }
  } catch {
    if (entry === mapReturns.at(-1) && token === entry.owner && view === v) {
      mapShowRecovery(null, "无法刷新地图", "地图暂时无法读取，原页面仍保留。", [
        { label: "重试返回地图", keepOpen: true, run: async (box, control) => {
          control.disabled = true;
          control.setAttribute("aria-busy", "true");
          await mapReturnToMap();
          if (control.isConnected) {
            control.disabled = false;
            control.removeAttribute("aria-busy");
          }
        } },
        { label: "返回原来源", run: () => {
          if (entry !== mapReturns.at(-1) || token !== entry.owner || cid !== entry.coach) return;
          mapReturns.pop();
          mapRestoreSource(entry.origin);
        } },
      ]);
    }
  } finally {
    clearTimeout(timer);
    progress?.remove();
    entry.loading = false;
  }
  return true;
}
function mapSyncState(previousRevision) {
  if (!mapOrigin || mapOrigin.cid !== cid ||
      mapOrigin.state?.revision !== previousRevision ||
      mapOrigin.state?.exercise?.id !== s.exercise?.id) return;
  mapOrigin.latest = s;
}
function mapPage(html) {
  if (!mapOrigin) return page(html);
  $(".mapScreen").innerHTML = html;
  mapSyncUrl();
}
function mapLink(coach, key, revision, scope) {
  if (!coach || !key || (!scope && !Number.isInteger(revision))) return "";
  return `<button type="button" class="mapEntry" data-map-coach="${esc(coach)}" data-map-node="${esc(key)}" ${Number.isInteger(revision) ? `data-map-revision="${revision}"` : ""} ${scope ? `data-map-scope="${esc(scope)}"` : ""} onclick="openMapEntry(this)">${icon("map", 17)}在地图中查看</button>`;
}
function mapCoachLink(coach, name) {
  return `<button type="button" class="mapEntry" data-coach="${esc(coach)}" aria-label="查看${esc(name || "这位私教")}的当前地图" onclick="mapReadEntry(this.dataset.coach,null,null,null,this,true)">${icon("map",17)}查看当前地图</button>`;
}
function practiceMapLink(key) {
  if (!s?.route?.includes(key)) return "";
  const link = mapLink(cid, key, s.revision, s.scopes?.[key]);
  return s.scopes?.[key] ? link : link.replace("在地图中查看", "查看当前节点");
}
function mapPrerequisiteLink(coach, key, revision) {
  return mapLink(coach, key, revision, null).replace(
    'class="mapEntry"', 'class="mapEntry" data-map-current="true"'
  );
}
async function openMapEntry(button) {
  const { mapCoach: coach, mapNode: key, mapScope: scope } = button.dataset;
  const revision = button.dataset.mapRevision === undefined
    ? null : Number(button.dataset.mapRevision);
  return mapReadEntry(coach, key, revision, scope, button, button.dataset.mapCurrent === "true");
}
async function mapReadEntry(coach, key, revision, scope, button = null, current = false) {
  if (mapUrlUndo) {
    const who = token, v = view;
    await mapUrlUndo.promise;
    if (who !== token || v !== view || (button && !button.isConnected)) return;
  }
  if (busy || mapOrigin || !token || !coach || (!key && !current)) return;
  const v = view, who = token, serial = ++mapEntrySerial;
  if (button) {
    button.disabled = true;
    if (button.nextElementSibling?.classList.contains("mapRecovery")) button.nextElementSibling.remove();
  }
  const loading = button || (document.activeElement instanceof HTMLButtonElement ? document.activeElement : null);
  let progress;
  if (loading) loading.setAttribute("aria-busy", "true");
  const timer = setTimeout(() => {
    if (serial !== mapEntrySerial || who !== token || v !== view) return;
    progress = document.createElement("span");
    progress.className = "mapReadProgress";
    progress.setAttribute("role", "status");
    progress.textContent = "正在读取地图…";
    if (loading?.isConnected) loading.after(progress); else app.prepend(progress);
  }, 300);
  try {
    const fresh = await api("coaches/" + encodeURIComponent(coach));
    if ((button && !button.isConnected) || v !== view || who !== token || serial !== mapEntrySerial) return;
    const hasMap = !!(fresh.plan?.nodes?.length && Array.isArray(fresh.route) && fresh.route.length);
    if (!hasMap) {
      mapShowRecovery(button, "暂无知识地图", "这位私教尚未生成路线。", [
        { label: "返回原页面" },
      ]);
      return;
    }
    if (current && !scope && revision === null) key = fresh.current || fresh.route?.at(-1);
    const exists = fresh.plan?.nodes?.some((n) => n.id === key) && fresh.route?.includes(key);
    const valid = exists && (scope
      ? fresh.scopes?.[key] === scope
      : fresh.revision === revision);
    if (current && revision === null && exists) {
      if (!button) closeSheet();
      return mountMap(cid === coach && s?.revision === fresh.revision ? s : fresh, coach, key);
    }
    if (!valid) {
      mapShowRecovery(button, "节点已变化", "节点版本已更新，原记录仍可查看。", [
        { label: "查看这位私教的当前地图", run: () => {
          if (who === token && v === view) void mapReadEntry(coach, null, null, null, button?.isConnected ? button : null, true);
        } },
      ]);
      return;
    }
    if (!button) closeSheet();
    mountMap(fresh, coach, key);
  } catch (e) {
    if (who === token && v === view && serial === mapEntrySerial && (!button || button.isConnected)) {
      const denied = [403, 404].includes(e.status);
      const actions = denied ? [
        { label: button ? "返回原页面" : "返回私教列表", run: button ? null : mapOpenHome },
      ] : [
        { label: "重新读取地图", run: () => {
          if (who === token && v === view) void mapReadEntry(coach, key, revision, scope, button?.isConnected ? button : null, current);
        } },
        { label: button ? "返回原页面" : "返回私教列表", run: button ? null : mapOpenHome },
      ];
      mapShowRecovery(button, "无法打开地图", denied ? "这位私教已不可用或无权查看。" : "地图尚未读取，请检查网络。",
        actions);
    }
  } finally {
    clearTimeout(timer);
    progress?.remove();
    loading?.removeAttribute("aria-busy");
    if (button) button.disabled = false;
  }
}
function mountMap(fresh, coach, key) {
  if (!token || !account || !fresh?.plan || !fresh.route?.includes(key) || mapOrigin) return;
  const active = document.activeElement;
  const scroll = [...app.querySelectorAll("*")]
    .filter((el) => el.scrollTop || el.scrollLeft)
    .map((el) => [el, el.scrollTop, el.scrollLeft]);
  const selection = typeof active?.selectionStart === "number"
    ? [active.selectionStart, active.selectionEnd, active.selectionDirection] : null;
  const dom = document.createDocumentFragment();
  const deep = location.hash.startsWith("#map?") && !mapReturns.length;
  const sourceUrl = new URL(location.href);
  if (deep) sourceUrl.hash = "";
  const urlKey = crypto.randomUUID();
  mapOrigin = { dom, cid, state: s, attempt, attachment, quote: quoteId, scroll, active, selection,
    owner: token, name: account.name, url: sourceUrl.href, urlState: history.state,
    urlKey, pushed: !deep, view, history: chatHistory };
  if (!deep) history.pushState({ atlasMap: urlKey }, "", mapUrl(coach, key, fresh.scopes?.[key]));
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
// Only view changes, preview changes and discrete positioning are slowed.
const mapMotion = { view:234, preview:210, locate:294, zoom:245 };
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
  if (mapStill()) $(".atlasMap")?.getAnimations({subtree:true}).forEach(a=>a.cancel());
});
function skyBackdrop() {
  return "";
}
function mapRequires(n) {
  return Array.isArray(n?.requires) ? n.requires : [];
}
function lineage(focus) {
  const ids = new Set(), pending = [focus];
  while (pending.length) {
    const id=pending.pop(), n=node(id);
    if (!n || ids.has(id)) continue;
    ids.add(id);
    pending.push(...mapRequires(n));
  }
  return s.route.filter(id=>ids.has(id));
}
let traceGoal;
function tracedRoute() {
  if (mapRequires(node(traceGoal)).length) return lineage(traceGoal);
  const down = new Set([traceGoal]);
  for (const id of s.route) {
    if (mapRequires(node(id)).some(k=>down.has(k))) down.add(id);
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
  // Viewport movement is handled by bindViewport, without moving the graph itself.
}

function layout(focus, all) {
  const points = new Map(), groups = [], depths = new Map();
  const nodes = new Map((s.plan?.nodes || []).map((n) => [n.id, n]));
  function depth(id, visiting = new Set()) {
    if (depths.has(id)) return depths.get(id);
    if (visiting.has(id) || !nodes.has(id)) return 0;
    const next = new Set(visiting);
    next.add(id);
    const d = Math.max(0, ...mapRequires(nodes.get(id)).filter((k) => nodes.has(k)).map((k) => depth(k, next) + 1));
    depths.set(id, d);
    return d;
  }
  const parents = (id) => mapRequires(nodes.get(id)).filter(k => nodes.has(k));
  const children = (id) => s.route.filter(k => mapRequires(nodes.get(k)).includes(id));
  // Use the original DAG, including cross-links. A boundary node gets a second
  // hop for context. Disconnected topics stay separate even on a short route.
  const next = children(focus);
  const visible = new Set(mapMode==="trace" ? tracedRoute() : all ? s.route :
    [focus, ...parents(focus), ...next, ...next.flatMap(parents)]);
  for (const id of s.route) {
    if (nodes.has(id) && visible.has(id)) (groups[depth(id)] ??= []).push(id);
  }
  const rows = groups.filter(Boolean);
  const ranks = new Map(rows.flatMap((row, i) => row.map(id => [id, i])));
  const crossLayer = [...visible].some(id => parents(id).some(parent =>
    ranks.has(parent) && ranks.get(id) - ranks.get(parent) > 1));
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
  // Cross-layer links turn in the gaps and travel outside every node's label.
  // Keep the familiar compact layout when there are no such dependencies.
  const gap = 16 * unit, rowGap = (crossLayer ? 48 : short ? 22 : 32) * unit;
  const size = row => row.length === 1 ? 216 * unit : !all ?
    Math.min(168 * unit, Math.max(100 * unit, (Math.min(480, innerWidth) - 48 * unit - gap) / 2)) : 156 * unit;
  const gutter = (crossLayer ? 48 : 24) * unit;
  const width = Math.max(...rows.map(row => (size(row) + gap) * row.length - gap + gutter * 2));
  const inset = 12 * unit;
  const canvas = document.createElement("canvas").getContext("2d");
  canvas.font = `600 ${16 * unit}px sans-serif`;
  function cardHeight(id, nw) {
    let lines = 1, used = 0;
    for (const ch of Array.from(nodes.get(id).title)) {
      const w = canvas.measureText(ch).width;
      if (used && used + w > nw - 12 * unit) { lines++; used = 0; }
      used += w;
    }
    // Badge, title, status and their spacing use the same rem scale as the CSS.
    return (64 + 6 + 21 * lines + 25) * unit;
  }
  let top = inset;
  rows.forEach((group, row) => {
    const nw = size(group);
    const height = Math.max(...group.map(id => cardHeight(id, nw)));
    group.forEach((id, i) => {
      const x = width / 2 + (i - (group.length - 1) / 2) * (nw + gap);
      points.set(id, { x, y: top, row, height, nw, branch: group.length > 1 });
    });
    top += height + rowGap;
  });
  return { width, height: Math.max(1, top - rowGap + inset), points, unit };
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
  const { width, height, points, unit } = layout(focus, all);
  const latest = s.history.at(-1);
  const trace = mapMode === "trace";
  let trails = "";
  const animate = latest?.outcome === "pass" && !latest.review && !latest.skill_result &&
    animatedMapCompletions.get(cid) !== latest.id &&
    !mapStill();
  let animated = false, edges = "", nodes = "";
  const lanes = [0, 0];
  for (const [id, p] of points) {
    for (const parent of mapRequires(node(id))) {
      const a = points.get(parent);
      if (!a) continue;
      const from = a.y + a.height, to = p.y - 6, mid = (from + to) / 2;
      const left = a.x < width / 2, lane = lanes[left ? 0 : 1]++ % 4;
      const channel = (12 + lane * 6) * unit;
      const side = left ? channel : width - channel;
      const path = p.row - a.row > 1
        ? `M${a.x} ${from} C${a.x} ${from + 20*unit} ${side} ${from + 10*unit} ${side} ${from + 30*unit} L${side} ${to - 24*unit} C${side} ${to - 8*unit} ${p.x} ${to - 18*unit} ${p.x} ${to}`
        : `M${a.x} ${from} C${a.x} ${mid} ${p.x} ${mid} ${p.x} ${to}`;
      edges += `<path d="${path}" data-from="${esc(parent)}" data-to="${esc(id)}" class="${trace || id === focus || parent === focus ? "linked" : s.done.includes(parent) ? "crossed" : ""}" marker-end="url(#arrow)"/>`;
      if ((trace || parent === focus || id === focus) && p.row < 84) {
        const delay = trace ? Math.min(a.row * .18, 2.5) : parent === focus ? .45 : 0;
        trails += `<path d="${path}" style="--delay:${delay}s"/>`;
      }
      if (animate && parent === latest.node && !s.done.includes(id) &&
          mapRequires(node(id)).every((k) => s.done.includes(k))) {
        animated = true;
        edges += `<circle class="unlockSpark" r="4.5"><animateMotion dur="800ms" path="${path}"/></circle>`;
      }
    }
    const selected = id === focus;
    const due = s.reviews?.some((r) => r.node === id && r.days <= 0);
    const badge = due ? "需复习" : id.startsWith("fix_") && !s.done.includes(id) ? "补练" : "";
    const status = statusOf(id);
    const stateIcon = {"已通过":"ok", "正在练":"play", "暂跳":"next", "可开始":"add", "待解锁":"lock"}[status];
    nodes += `<button class="orbit ${selected ? "selected" : ""} ${id === s.current ? "here" : s.done.includes(id) ? "passed" : "future"} ${p.branch ? "branch" : ""}"
      style="left:${p.x}px;top:${p.y}px;width:${p.nw}px;height:${p.height}px" aria-label="${esc(node(id).title)}，${status}"
      aria-pressed="${selected}" data-node="${esc(id)}" onclick="mapSelect(this.dataset.node)">
      <span class="mapBadge" aria-hidden="true">
        <span class="mapSymbol">${icon(glyph(id),30)}</span>
        <span class="mapNumber">${s.route.indexOf(id)+1}</span>
        <span class="mapStatus">${icon(stateIcon,13)}</span>
      </span>
      <strong>${esc(node(id).title)}</strong>
      <small class="nodeState">${status}${badge ? " · " + badge : ""}</small></button>`;
  }
  if (animated) animatedMapCompletions.set(cid, latest.id);
  const tiny = [...points].map(([id,p]) =>
    `<circle cx="${p.x}" cy="${p.y+32}" r="28"
      fill="${id === focus ? "#28272a" : s.done.includes(id) ? "#8d9296" : "#c5c4c1"}"/>`).join("");
  return `<div class="graph ${all ? "overview" : ""}" aria-label="知识地图画布">
    ${skyBackdrop()}<div class="surface" style="width:${width}px;height:${height}px">
      <svg class="edges" width="${width}" height="${height}" aria-hidden="true"><defs><marker id="arrow" markerWidth="7" markerHeight="7" refX="5" refY="3.5" orient="auto"><path d="M1 1L5 3.5 1 6" stroke="#777d85" stroke-linecap="round" fill="none"/></marker></defs>${edges}<g class="trails">${trails}</g></svg>${nodes}
    </div>
    <button class="miniMap" hidden aria-label="缩略导航，按回车查看全图">
      <svg viewBox="0 0 ${width} ${height}" preserveAspectRatio="none" aria-hidden="true">
        ${tiny}<rect class="viewBox" fill="#4271ee1a" stroke="#295cda" stroke-width="1.5" vector-effect="non-scaling-stroke"/>
      </svg>
    </button></div>`;
}
let mapFocus, mapMode = "near", scaleBy, fitMap, mapReveal, mapCaptureViewport;
let mapSelectionSerial = 0;
function animateMapPreview(direction = 0) {
  if (mapStill()) return;
  $(".mapDockText")?.animate(
    [{opacity:.52,transform:direction ? `translateX(${direction*20}px)` : "translateY(4px)"},{opacity:1,transform:"none"}],
    {duration:mapMotion.preview,easing:"cubic-bezier(.2,.75,.24,1)"}
  );
}
function mapSelect(id) {
  if (!node(id)) return;
  if (mapMode==="trace" && !tracedRoute().includes(id)) return mapView(id,"near");
  const items = [...document.querySelectorAll(".graph .orbit, .timeline .step")];
  const selected = items.find(el => el.dataset.node === id);
  if (!selected) return mapView(id, "near", true);
  const direction = Math.sign(s.route.indexOf(id)-s.route.indexOf(mapFocus));
  const changed = mapFocus !== id;
  if (changed) mapSelectionSerial++;
  mapFocus = id;
  for (const el of items) {
    const active = el === selected;
    el.classList.toggle("selected", active);
    el.setAttribute("aria-pressed", String(active));
  }
  for (const edge of document.querySelectorAll(".graph .edges > path[data-from]")) {
    const linked = mapMode === "trace" || edge.dataset.from === id || edge.dataset.to === id;
    edge.classList.toggle("linked", linked);
    edge.classList.toggle("crossed", !linked && s.done.includes(edge.dataset.from));
  }
  const dock = $(".mapDock");
  if (dock) {
    dock.outerHTML = mapDock(id, mapMode);
    atlasMotion.browse($(".mapDock"),id,mapMode==="trace" ? [] : s.route);
  }
  if (changed) animateMapPreview(direction);
  const matches = $(".mapMatches");
  if (matches) matches.hidden = true;
  if (mapMode === "list") selected.scrollIntoView({block:"nearest"});
  else mapReveal?.(id);
  selected.focus({ preventScroll: true });
  mapSyncUrl();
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
function mapDock(focus, mode) {
  const target = node(focus), due = s.reviews?.find(r => r.node === focus && r.days <= 0);
  const start = !s.pending && (s.exercise ? s.exercise.node === focus :
    focus === s.current || due?.completed);
  const primary = !start ? "查看详情" : s.exercise ? "继续练习" : due?.completed ? "开始复习" : "开始练习";
  return `<section class="mapDock">
    <div class="mapMeta"><span data-status="${statusOf(focus)}">${mode === "trace" ? "路径 · " + statusOf(focus) : statusOf(focus)}</span>
      ${target.lesson?.minutes ? `<span class="mapMinutes">${icon("clock",17)}${target.lesson.minutes} 分钟</span>` : ""}
      ${mode === "trace" ? flightControls(focus) : `<div class="mapProgress" role="progressbar" aria-label="已通过节点" aria-valuenow="${s.done.length}" aria-valuemin="0" aria-valuemax="${s.route.length}"><i style="width:${100*s.done.length/s.route.length}%"></i></div>${s.done.length}/${s.route.length}`}
    </div>
    <div class="mapDockContent" id="nodePreview">
      <div class="mapDockText"><div class="dockTitle"><h3>${esc(target.title)}</h3></div>
        ${target.lesson?.objective && target.lesson.objective !== target.title ? `<p class="mapGoal">${esc(target.lesson.objective)}</p>` : ""}</div>
    </div>
    <div class="mapActions">${!s.pending ? `<button type="button" class="mapAsk" aria-label="就此节点提问" onclick="askNode(mapFocus)">${icon("chat",21)}</button>` : ""}
    ${start ? `<button class="mapMore" aria-label="详情与其他操作" onclick="nodeLesson(mapFocus)">${icon("detail",21)}</button>
      <button class="primary" onclick="mapPractice(mapFocus)">${icon("play",18)}${primary}</button>` :
      `<button class="mapMore primary" onclick="nodeLesson(mapFocus)">${icon("detail",19)}${primary}</button>`}
      <button type="button" class="dockFold" aria-controls="nodePreview"><span>${esc(target.title)}</span>${icon("next",21)}</button></div>
  </section>`;
}
function mapView(focus = s.current || s.route.at(-1), mode = "near", zoomToNode = false, restoreViewport = null) {
  if (!s.plan || !s.route.length) return;
  const prior = $(".atlasMap");
  const switched = prior && mapMode !== mode;
  const changed = prior && mapFocus !== focus;
  if (!node(focus)) focus = s.current || s.route.at(-1);
  if (mapFocus !== focus) mapSelectionSerial++;
  mapFocus = focus;
  mapMode = mode;
  if (mode!=="trace") traceGoal=null;
  else if (!traceGoal || !node(traceGoal)) traceGoal=focus;
  const target = node(focus), all = mode === "all" || mode === "trace", list = mode === "list";
  const weak = weakMapNode();
  const sequence = `<section class="timeline"><h2>${esc(s.plan.goal)}</h2>${s.route.map((id, i) =>
    `<button class="step ${id === focus ? "selected" : ""} ${s.done.includes(id) ? "passed" : ""}" data-node="${esc(id)}" onclick="mapSelect(this.dataset.node)" aria-pressed="${id === focus}"><i class="badge">${s.done.includes(id) ? icon("ok", 18) : i + 1}</i><span class="grow">${esc(node(id).title)}</span><small>${statusOf(id)}</small></button>`).join("")}</section>`;
  const locators = `<div class="mapLocators">
    ${!list ? `<button class="traceSwitch" aria-label="${mode==='trace' ? '退出追踪' : mapRequires(target).length ? '追踪先修' : '追踪后续'}" aria-pressed="${mode==="trace"}" onclick="mapTrace()">${icon("branches",20)}<span>${mode === "trace" ? "退出" : "追踪"}</span></button>` : ""}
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
      ${mapDock(focus, mode)}</main>`);
  if (!list) bindViewport(all, focus, zoomToNode, restoreViewport);
  else {
    mapCaptureViewport = null;
    $(".timeline .selected")?.scrollIntoView({ block: "nearest" });
  }
  atlasMotion.browse($(".mapDock"),focus,mode==="trace" ? [] : s.route);
  if (!mapStill()) {
    const easing = "cubic-bezier(.2,.75,.24,1)";
    if (switched || !prior)
      $(".graph, .timeline")?.animate([{opacity:.5,transform:"translateY(5px)"},{opacity:1,transform:"none"}],{duration:mapMotion.view,easing});
    if (changed) animateMapPreview();
  }
}
async function askNode(id, reading = false) {
  if (busy || !node(id) || s.pending) return;
  const owner = token, coach = cid, scope = s.scopes?.[id];
  if (reading && !scope) return toast("节点范围未确认，请重新查看地图");
  // Drafting is local. When offline, retain the known scope and validate again
  // on the explicit send through the ordinary turn flow.
  if ((online || !scope) && !(await mapActionReady(id))) return;
  if (busy || owner !== token || coach !== cid || !node(id) || s.scopes?.[id] !== scope || s.pending) return;
  mapCommit();
  chat();
  const field = $("#text");
  if (field) {
    const prompt = reading === "materials"
      ? "请为「" + node(id).title + "」找两份可靠的学习资料，并给出具体练法。"
      : reading
      ? "请结合我之前的尝试，带我跟着「" + node(id).title + "」的节点资料练一步。"
      : "帮我讲讲「" + node(id).title + "」";
    let original = field.value;
    if (field.dataset.question && original.startsWith(field.dataset.question))
      original = original.slice(field.dataset.question.length).replace(/^\n/, "");
    const draft = field.value.startsWith(prompt) ? field.value : prompt + (original ? "\n" + original : "");
    if (draft.length > field.maxLength) return toast("草稿太长了，请先精简几句");
    field.value = draft;
    delete field.dataset.topic;
    delete field.dataset.resourceNode;
    if (reading === "materials") field.dataset.resourceNode = id;
    else field.dataset.topic = id;
    field.dataset.question=prompt;
    draftText(field);
    field.focus();
  }
}
function bindViewport(all, focus, zoomToNode, restoreViewport = null) {
  const area = $(".graph"), layer = $(".surface"), pointers = new Map();
  const w = layer.offsetWidth, h = layer.offsetHeight;
  const fit = () => Math.min(area.clientWidth / w, area.clientHeight / h, 1);
  const selected = () => layer.querySelector(".orbit.selected");
  area.ondblclick = e=>{
    if (e.target.closest("button")) return;
    takeOver();
    transform(1.55,relative(e),center);
  };
  const mini = area.querySelector(".miniMap"), box = mini.querySelector(".viewBox");
  mini.style.width = Math.max(52, Math.min(86, 78 * w / h)) + "px";
  mini.style.height = Math.max(52, Math.min(78, 86 * h / w)) + "px";
  const miniW = parseFloat(mini.style.width), miniH = parseFloat(mini.style.height);
  const occupied = [...layer.querySelectorAll(".orbit")].map(el => ({
    x:parseFloat(el.style.left) - parseFloat(el.style.width) / 2,
    y:parseFloat(el.style.top), w:parseFloat(el.style.width), h:parseFloat(el.style.height)
  }));
  let miniCorner = 0;
  function placeMini(left, top) {
    const aw = area.clientWidth, ah = area.clientHeight, pad = 8;
    const corners = [[aw-miniW-pad,ah-miniH-pad],[pad,ah-miniH-pad],
      [aw-miniW-pad,pad],[pad,pad]];
    // Keep the overview off labels. During gestures or a glide it stays hidden
    // so that it never jumps between corners under the pointer.
    const fits = left <= 1 && top <= 1 && left + aw/scale >= w-1 && top + ah/scale >= h-1;
    if (fits || pointers.size || glide?.playState === "running") { mini.hidden = true; return; }
    const clear = ([cx, cy]) => cx >= 0 && cy >= 0 && !occupied.some(p => {
      const l = (area.clientWidth-w*scale)/2+x+p.x*scale;
      const t = (area.clientHeight-h*scale)/2+y+p.y*scale;
      return l < cx+miniW+4 && l+p.w*scale > cx-4 &&
        t < cy+miniH+4 && t+p.h*scale > cy-4;
    });
    const order = [miniCorner, ...corners.map((_,i)=>i).filter(i=>i!==miniCorner)];
    const corner = order.find(i=>clear(corners[i]));
    if (corner === undefined) { mini.hidden = true; return; }
    miniCorner = corner;
    mini.style.left = corners[corner][0] + "px";
    mini.style.top = corners[corner][1] + "px";
    mini.style.right = mini.style.bottom = "auto";
    mini.hidden = false;
  }
  mini.onclick = e => {
    if (!e.detail) return fitMap();
    const r = mini.querySelector("svg").getBoundingClientRect();
    easeViewport(() => {
      x = (.5 - (e.clientX - r.left) / r.width) * w * scale;
      y = (.5 - (e.clientY - r.top) / r.height) * h * scale;
      touched = true;
      render();
    });
  };
  let scale = 1, x = 0, y = 0, moved = false, touched = false;
  function render() {
    // Keep part of the graph visible while allowing an off-centre pinch to
    // retain its anchor even when the graph is smaller than the viewport.
    const maxX = Math.max(42, (w * scale + area.clientWidth) / 2 - 44);
    const maxY = Math.max(42, (h * scale + area.clientHeight) / 2 - 44);
    x = Math.max(-maxX, Math.min(maxX, x));
    y = Math.max(-maxY, Math.min(maxY, y));
    layer.classList.toggle("condensed", scale < .94);
    layer.classList.toggle("compact", scale < .69);
    layer.classList.toggle("distant", scale < .39);
    layer.style.setProperty("--label", "1rem");
    const vw = area.clientWidth / scale, vh = area.clientHeight / scale;
    const left = (w - vw)/2 - x/scale, top = (h - vh)/2 - y/scale;
    placeMini(left, top);
    if (!mini.hidden) {
      box.setAttribute("x", Math.max(0,left));
      box.setAttribute("y", Math.max(0,top));
      box.setAttribute("width", Math.min(w,left+vw)-Math.max(0,left));
      box.setAttribute("height", Math.min(h,top+vh)-Math.max(0,top));
    }
    layer.style.transform = `translate(${(area.clientWidth - w * scale) / 2 + x}px,${(area.clientHeight - h * scale) / 2 + y}px) scale(${scale})`;
  }
  function centerSelected() {
    const el = selected();
    if (el) reveal(el);
    render();
  }
  function reveal(el) {
    x = w * scale <= area.clientWidth ? 0 : (w / 2 - parseFloat(el.style.left)) * scale;
    const state = el.querySelector(".nodeState");
    const contentHeight = state?.offsetHeight ? state.offsetTop + state.offsetHeight : el.offsetHeight;
    const visibleHeight = area.clientHeight / scale;
    const offset = contentHeight > visibleHeight - 24 ? Math.min(contentHeight / 2, visibleHeight / 2 - 12) : contentHeight / 2;
    y = h * scale <= area.clientHeight ? 0 : (h / 2 - parseFloat(el.style.top) - offset) * scale;
  }
  mapReveal = id => {
    const el = [...layer.querySelectorAll(".orbit")].find(n => n.dataset.node === id);
    if (!el) return;
    touched = true;
    if (glide?.playState === "running" && glideTarget === id) return;
    const r = el.getBoundingClientRect(), a = area.getBoundingClientRect();
    const vertical = r.height > a.height - 24 ? r.top >= a.top - 1 && r.top <= a.top + 24 :
      r.top >= a.top && r.bottom <= a.bottom;
    if (glide?.playState === "running" || scale < 1 || r.left < a.left || r.right > a.right || !vertical) {
      easeViewport(() => { scale = Math.max(scale, 1); render(); reveal(el); render(); }, mapMotion.locate, id);
    }
  };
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
  let glide, glideTarget;
  function easeViewport(change, duration = mapMotion.locate, target = null) {
    const start = getComputedStyle(layer).transform;
    layer.getAnimations().forEach(a=>a.cancel());
    glideTarget = target;
    change();
    if (mapStill() || !layer.animate) return;
    const animation=layer.animate([{transform:start},{transform:layer.style.transform}],
      {duration,easing:"cubic-bezier(.2,.72,.22,1)"});
    glide=animation;
    mini.hidden = true;
    animation.onfinish = () => { if (glide === animation) render(); };
    animation.oncancel = () => { if (glide === animation) render(); };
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
  scaleBy = f => easeViewport(()=>transform(f, center, center), mapMotion.zoom);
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
  area.onpointercancel = area.onpointerup = area.onlostpointercapture = (e) => {
    if (pointers.delete(e.pointerId) && !pointers.size) render();
  };
  area.addEventListener("click", (e) => {
    if (!e.detail || e.target.closest(".miniMap")) return;
    if (moved) { e.preventDefault(); e.stopPropagation(); return; }
    if (scale < .69) {
      // At overview scale, resolve a tap to the nearest badge within 22 CSS
      // pixels. This enlarges the hit area without overlapping DOM buttons.
      let nearest = null, distance = 22;
      for (const el of layer.querySelectorAll(".orbit")) {
        const r = el.querySelector(".mapBadge").getBoundingClientRect();
        const d = Math.hypot(e.clientX - r.left - r.width / 2, e.clientY - r.top - r.height / 2);
        if (d <= distance) { nearest = el.dataset.node; distance = d; }
      }
      if (nearest || e.target.closest(".orbit")) {
        e.preventDefault(); e.stopPropagation();
        if (nearest) mapSelect(nearest);
      }
    }
  }, true);
  function initialView() {
    // Keep a readable trace stationary as the learner steps between siblings.
    scale = 1;
    const el = selected();
    if (!all && el && h > area.clientHeight) {
      x = w <= area.clientWidth ? 0 : (w / 2 - parseFloat(el.style.left));
      const scrollTop = Math.max(0, Math.min(h - area.clientHeight,
        parseFloat(el.style.top) - area.clientHeight * .46));
      y = (h - area.clientHeight) / 2 - scrollTop;
      render();
    } else centerSelected();
  }
  function restoreView(snapshot) {
    if (!snapshot || !Number.isFinite(snapshot.scale) || !snapshot.node) return false;
    const el = [...layer.querySelectorAll(".orbit")].find(item => item.dataset.node === snapshot.node);
    if (!el || !Number.isFinite(snapshot.screenX) || !Number.isFinite(snapshot.screenY)) return false;
    scale = Math.max(Math.min(fit(), .5), Math.min(2.4, snapshot.scale));
    touched = true;
    const localX = parseFloat(el.style.left);
    const localY = parseFloat(el.style.top) + el.offsetHeight / 2;
    x = snapshot.screenX - (area.clientWidth - w * scale) / 2 - localX * scale;
    y = snapshot.screenY - (area.clientHeight - h * scale) / 2 - localY * scale;
    render();
    return true;
  }
  mapCaptureViewport = () => {
    const currentLayer = $(".surface"), el = currentLayer?.querySelector(".orbit.selected");
    if (!el || !currentLayer?.isConnected) return null;
    const rect = el.getBoundingClientRect(), areaBox = currentLayer.parentElement.getBoundingClientRect();
    const matrix = new DOMMatrixReadOnly(getComputedStyle(currentLayer).transform);
    return {
      node: mapFocus,
      scale: matrix.a,
      screenX: rect.left + rect.width / 2 - areaBox.left,
      screenY: rect.top + rect.height / 2 - areaBox.top,
    };
  };
  if (!restoreView(restoreViewport)) initialView();
  const observer = new ResizeObserver(() => {
    if (!area.isConnected) return observer.disconnect();
    if (!touched) initialView(); else render();
  });
  observer.observe(area);
}
async function mapPractice(key) {
  if (!(await mapActionReady(key)) || busy || !node(key)) return;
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
  const detail = !!$(".nodeDetailSheet");
  closeSheet();
  sheet("暂跳当前节点？", `<p>暂跳不会记为通过，后续仍需完成先修。</p>
    <div class="nodeActions"><button class="lite" onclick="closeSheet()${detail ? ";nodeLesson('" + esc(id) + "')" : ""}">取消</button>
    <button class="primary" onclick="skipMapNode('${id}')">确认暂跳</button></div>`);
}
async function skipMapNode(id) {
  if (id !== s.current || s.pending || s.exercise || busy) return;
  if (!(await mapActionReady(id)) || id !== s.current || s.pending || s.exercise || busy) return;
  closeSheet();
  mapCommit();
  chat();
  act("skip");
}
