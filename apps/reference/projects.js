// Project work and evidence are read and written independently of the active exercise.
function projectEntry() {
  return cid && s?.plan ? `<button class="chatMenuRow" onclick="openProjects()">${icon("folder", 20)}实战作品</button>` : "";
}
function projectMessageEntry(i) {
  const row = s?.history?.[i];
  return row?.project_offer && row.id
    ? '<button type="button" class="portfolioMessageLink" onclick="openProjectOffer(\'' + row.id + '\')">' +
      icon("target", 19) + '查看此消息的实战提议</button>' : "";
}
function openProjectOffer(turnId, back = null) {
  const coach = cid, i = typeof turnId === "number" ? turnId : s?.history?.findIndex(r => r.id === turnId);
  const row = s?.history?.[i];
  if (!row?.project_offer || !row.id) return toast("此消息的实战提议已不可用，请重新读取");
  openProjects(coach, row.id, back || (() => visitTurn(i)));
}
function projectPendingEntry(item) {
  if (!item || typeof item.coach !== "string" || typeof item.project !== "string" ||
      typeof item.parent !== "string" || !Number.isInteger(item.revision) ||
      !Number.isInteger(item.version) || typeof item.title !== "string" ||
      typeof item.status !== "string" || typeof item.action !== "string") return "";
  const summary = { coach: item.coach, project: item.project, parent: item.parent,
    revision: item.revision, version: item.version, title: item.title,
    status: item.status, action: item.action };
  const action = ({ prepare_transfer: "准备复验题", transfer: "独立复验" })[item.action] || "查看详情";
  return '<div class="portfolioPending"><b>' + esc(item.title) + '</b><small>' + esc(projectPendingStatus(item.status)) +
    ' · ' + action + '</small><button class="lite" data-project-pending="' + esc(JSON.stringify(summary)) +
    '" onclick="openProjectPending(JSON.parse(this.dataset.projectPending))">查看实战待办</button></div>';
}
function projectPendingStatus(status) {
  return ({ needs_question: "待准备复验题", ready: "待独立复验", needs_revision: "待修改",
    complete: "已完成", archived: "已归档", stale: "路线已变化" })[status] || status;
}
function portfolioSourceBack() {
  const source = $(".sheet"), focus = document.activeElement;
  const scroll = [...app.querySelectorAll("*")].filter(el => el.scrollTop || el.scrollLeft)
    .map(el => [el, el.scrollTop, el.scrollLeft]);
  if (source) source.remove();
  return () => {
    closeSheet();
    if (source) app.append(source);
    for (const [el, top, left] of scroll) if (el.isConnected) { el.scrollTop = top; el.scrollLeft = left; }
    if (focus?.isConnected) focus.focus({ preventScroll: true });
  };
}
async function openProjectPending(item, back = null) {
  if (!item?.coach || !item.project || !item.parent) return;
  back ||= portfolioSourceBack();
  const coach = item.coach, owner = token, el = portfolioPanel("实战待办", "<p>正在核对待办…</p>");
  try {
    const data = await api(portfolioPath(coach, item.project));
    if (!portfolioLive(el, coach, owner)) return;
    const p = data.project, original = p.submissions.find(r => r.id === item.parent && r.kind === "draft");
    const current = data.revision === item.revision && p.version === item.version &&
      p.valid && !p.prerequisites?.length && original && original.independent &&
      !Object.keys(original.corrections || {}).length;
    el.innerHTML = '<button data-pback class="lite"></button><h3>' + esc(item.title) + '</h3>' +
      '<p>' + esc(projectPendingStatus(item.status)) + '</p><div data-pending-actions></div><div data-recovery></div>';
    portfolioBack("返回", back, el);
    const actions = el.querySelector("[data-pending-actions]");
    if (!current) {
      actions.innerHTML = '<p>待办已变化，请核对同一实战的最新状态。</p><button class="lite" data-open>查看实战</button>';
    } else if (item.action === "prepare_transfer" && p.transfer_state === "needs_question") {
      actions.innerHTML = '<button class="primary" data-prepare>准备复验题</button>';
      actions.querySelector("[data-prepare]").onclick = () =>
        projectWrite(coach, data, { action: "prepare_transfer", parent: item.parent }, back, el);
    } else if (item.action === "transfer" && p.transfer_state === "ready" && p.transfer?.parent === item.parent) {
      actions.innerHTML = '<button class="primary" data-open>继续独立复验</button>';
    } else {
      actions.innerHTML = '<p>此待办暂不可启动，请查看实战状态。</p><button class="lite" data-open>查看实战</button>';
    }
    const open = actions.querySelector("[data-open]");
    if (open) open.onclick = () => openProject(coach, item.project, back);
  } catch (err) { portfolioError(el, err, () => openProjectPending(item, back), coach, item.revision); }
}
// The review schedule is a sheet created by the existing calendar. Read the
// optional weekly field only when it opens. Older servers return no such rows.
new MutationObserver(records => {
  for (const record of records) for (const n of record.addedNodes) {
    if (!(n instanceof HTMLElement) || !n.matches(".sheet")) continue;
    const panel = n.querySelector('[aria-label="复习日程"]');
    if (!panel) continue;
    const owner = token;
    api("week?minutes=" + ([5, 10, 20, 30].includes(Number(localStorage.getItem("daily:" + account?.name)))
      ? Number(localStorage.getItem("daily:" + account?.name)) : 10)).then(data => {
      if (!panel.isConnected || owner !== token || !Array.isArray(data.project_pending)) return;
      const entries = data.project_pending.map(projectPendingEntry).filter(Boolean);
      if (!entries.length || panel.querySelector("[data-week-projects]")) return;
      const box = document.createElement("section");
      box.dataset.weekProjects = "1";
      box.innerHTML = "<h3>实战待办</h3>" + entries.join("");
      panel.append(box);
    }).catch(() => {});
  }
}).observe(app, { childList: true });
function evidenceMenuItem(i) {
  const row = s?.history?.[i];
  return row?.outcome && row.node && row.id
    ? `<button class="chatMenuRow" onclick="openEvidenceFromMessage(${i})">${icon("book", 19)}查看作答依据</button>` : "";
}
function portfolioPanel(title, html) {
  closeSheet();
  sheet(title, `<div class="portfolioPane">${html}</div>`);
  return $(".portfolioPane");
}
function portfolioId() { return crypto.randomUUID().replaceAll("-", ""); }
function portfolioPath(coach, project = "") {
  return "coaches/" + encodeURIComponent(coach) + "/projects" +
    (project ? "/" + encodeURIComponent(project) : "");
}
function portfolioLive(el, coach, owner) {
  return el.isConnected && token === owner && !!coach;
}
function portfolioError(el, err, retry, coach, revision) {
  if (!el.isConnected) return;
  el.querySelector(":scope > .portfolioError")?.remove();
  const box = document.createElement("div");
  box.className = "portfolioError";
  box.setAttribute("role", "alert");
  box.innerHTML = `<p>${esc(err.message || "连接失败")}</p>
    ${(err.prerequisites || []).map(k => mapPrerequisiteLink(coach, k, revision)).join("")}
    <button type="button" class="lite">重新读取</button>`;
  el.prepend(box);
  box.lastElementChild.onclick = retry;
}
function portfolioBack(label, fn, pane) {
  const b = pane.querySelector("[data-pback]");
  if (b) { b.innerHTML = icon("back",18) + esc(label); b.onclick = fn; }
}
async function openProjects(coach = cid, offer = null, back = null) {
  if (!coach) return;
  const owner = token, el = portfolioPanel("实战作品", `<p>正在读取…</p>`);
  try {
    const data = await api(portfolioPath(coach));
    if (!portfolioLive(el, coach, owner)) return;
    const selected = offer && data.offers.find(x => x.id === offer);
    if (selected) return renderProjectOffer(coach, data, selected, back);
    if (offer) {
      el.innerHTML = '<button data-pback class="lite"></button><p>这条消息的实战提议已失效。</p>';
      portfolioBack("返回来源", back || (() => openProjects(coach)), el);
      return;
    }
    el.innerHTML = `${back ? '<button data-pback class="lite"></button>' : ""}
      <h3>进行与归档</h3>${data.projects.map(p => `<button class="portfolioRow" data-project="${esc(p.id)}">
        <b>${esc(p.spec.title)}</b><small>${esc(projectStatus(p))}</small>${icon("next", 16)}</button>`).join("") || "<p>暂无实战作品。</p>"}
      <h3>实战提议</h3>${data.offers.map(p => `<button class="portfolioRow" data-offer="${esc(p.id)}">
        <b>${esc(p.title)}</b><small>${p.eligible ? "可开始" : p.scope_valid ? "需要先修" : "已失效"}</small>${icon("next", 16)}</button>`).join("") || "<p>暂无实战提议。</p>"}
      <button data-evidence-list class="lite">查看作答依据</button>`;
    portfolioBack("返回", back, el);
    el.querySelectorAll("[data-project]").forEach(b => b.onclick = () => openProject(coach, b.dataset.project, () => openProjects(coach, null, back)));
    el.querySelectorAll("[data-offer]").forEach(b => b.onclick = () => openProjects(coach, b.dataset.offer, back));
    el.querySelector("[data-evidence-list]").onclick = () => openEvidenceList(coach, () => openProjects(coach, null, back));
  } catch (e) { portfolioError(el, e, () => openProjects(coach, offer, back), coach, s?.revision); }
}
function projectStatus(p) {
  if (p.status === "archived") return "已归档";
  return !p.valid ? "路线已变化" : ({
    awaiting_draft: "等待原稿", needs_revision: "待修改", needs_question: "待准备复验题",
    ready: "可换情境复验", complete: "已完成", archived: "已归档"
  }[p.transfer_state] || p.status);
}
function renderProjectOffer(coach, data, p, back) {
  const existing = data.projects.find(x => x.offer === p.id);
  const el = portfolioPanel("实战提议", `<button data-pback class="lite"></button>
    <h3>${esc(p.title)}</h3><p>${esc(p.scenario)}</p><p>${esc(p.deliverable)} · ${p.minutes} 分钟</p>
    <ul>${p.criteria.map(c => `<li>${esc(c.text)}</li>`).join("")}</ul>
    ${(p.prerequisites || []).map(k => mapPrerequisiteLink(coach, k, data.revision)).join("")}
    ${existing ? '<button class="primary" data-existing>查看已开始的实战</button>' :
      p.eligible ? '<button class="primary" data-start>开始实战</button>' :
        '<p>提议已失效或需要先完成先修。</p><button class="lite" data-refresh-offer>重新读取提议</button>'}`);
  portfolioBack(back ? "返回来源" : "实战列表", back || (() => openProjects(coach)), el);
  const refresh = el.querySelector("[data-refresh-offer]");
  if (refresh) refresh.onclick = () => openProjects(coach, p.id, back);
  const prior = el.querySelector("[data-existing]");
  if (prior) prior.onclick = () => openProject(coach, existing.id, () => openProjects(coach, p.id, back));
  const start = el.querySelector("[data-start]");
  if (!start) return;
  start.onclick = async () => {
    start.disabled = true;
    const key = "portfolioStart:" + JSON.stringify([account.name, coach, p.id]);
    const request = sessionStorage.getItem(key) || portfolioId();
    sessionStorage.setItem(key, request);
    try {
      const r = await api(portfolioPath(coach), { revision: data.revision, offer: p.id, request_id: request });
      sessionStorage.removeItem(key);
      await openProject(coach, r.project.id, () => openProjects(coach, p.id, back));
    } catch (e) {
      if (e.status && e.status < 500) sessionStorage.removeItem(key);
      portfolioError(el, e, () => openProjects(coach, p.id, back), coach, data.revision);
      start.disabled = false;
    }
  };
}
async function portfolioRevision(coach, revision) {
  if (cid !== coach || !s || !Number.isInteger(revision) || revision < s.revision) return;
  const owner = token;
  try {
    const fresh = await api("coaches/" + encodeURIComponent(coach));
    if (cid !== coach || token !== owner || fresh.revision < s.revision) return;
    if (JSON.stringify(fresh.exercise || null) !== JSON.stringify(s.exercise || null)) {
      toast("普通练习已在其他页面变化，草稿仍保留。请返回后重新读取。");
      return;
    }
    s = fresh;
  } catch {
    // Keep the previous snapshot until the next successful read.
  }
}
function portfolioDraftKey(coach, project, kind = "draft") {
  return "portfolio:" + JSON.stringify([account.name, coach, project, kind]);
}
function portfolioRead(key) {
  try { return JSON.parse(sessionStorage.getItem(key) || "null"); } catch { return null; }
}
async function openProject(coach, id, back = null) {
  const owner = token, el = portfolioPanel("实战详情", "<p>正在读取…</p>");
  try {
    const data = await api(portfolioPath(coach, id));
    if (!portfolioLive(el, coach, owner)) return;
    portfolioRevision(coach, data.revision);
    renderProject(coach, data, back);
  } catch (e) { portfolioError(el, e, () => openProject(coach, id, back), coach, s?.revision); }
}
function renderProject(coach, data, back) {
  const p = data.project, id = p.id, key = portfolioDraftKey(coach, id);
  const rows = p.submissions || [], main = rows.filter(r => r.kind === "draft").at(-1);
  const saved = portfolioRead(key) || p.draft || { text: "", materials: [], helped: false, parent: main?.id || null };
  const pendingKey = portfolioDraftKey(coach, id, "pending");
  const pending = portfolioRead(pendingKey);
  const el = portfolioPanel("实战详情", `<button data-pback class="lite"></button>
    <h3>${esc(p.spec.title)}</h3><p>${esc(p.spec.scenario)}</p>
    <p>${esc(p.spec.deliverable)} · ${p.spec.minutes} 分钟 · ${esc(projectStatus(p))}</p>
    <details><summary>冻结的练习标准</summary><ol>${p.spec.criteria.map(c => `<li>${esc(c.text)}</li>`).join("")}</ol></details>
    ${!p.valid || p.status === "archived" ? "<p>历史作品仍可查看。此实战不能继续提交。</p>" : ""}
    ${(p.prerequisites || []).map(k => mapPrerequisiteLink(coach, k, data.revision)).join("")}
    <h3>原稿与复验</h3><div data-rows></div>
    <div data-actions></div><div data-recovery></div>`);
  portfolioBack(back ? "返回来源" : "返回实战列表", back || (() => openProjects(coach)), el);
  const rowsEl = el.querySelector("[data-rows]");
  rowsEl.innerHTML = rows.map(r => `<button class="portfolioRow" data-submission="${esc(r.id)}">
    <b>${r.kind === "transfer" ? "换情境复验" : "原稿"} · ${esc(r.id.slice(0, 8))}</b>
    <small>${Object.keys(r.corrections || {}).length ? "评语已更正" : r.helped ? "使用帮助" : r.independent ? "独立达标" : "待完善"}</small></button>`).join("") || "<p>尚无提交。</p>";
  rowsEl.querySelectorAll("[data-submission]").forEach(b => b.onclick = () =>
    projectSubmission(coach, data, b.dataset.submission, back));
  const drafts = rows.filter(r => r.kind === "draft");
  const actions = el.querySelector("[data-actions]");
  if (drafts.length >= 2 && p.valid) {
    const b = document.createElement("button");
    b.className = "lite"; b.textContent = "对照两稿";
    actions.append(b);
    b.onclick = () => projectCompare(coach, data, drafts[0].id, drafts.at(-1).id, () => renderProject(coach, data, back));
  }
  const recovery = el.querySelector("[data-recovery]");
  if (pending) {
    recovery.innerHTML = '<p>上次请求结果待核对，草稿已保留。</p><button class="primary">检查同编号回执</button>';
    recovery.querySelector("button").onclick = () => projectRecover(coach, id, pendingKey, pending, back, recovery);
    return;
  }
  if (p.status === "archived") return;
  if (!p.valid || p.prerequisites?.length) {
    actions.insertAdjacentHTML("beforeend", "<p>请先核对当前路线与先修要求。</p>");
  } else {
  if (p.transfer_state === "needs_question") {
    const b = document.createElement("button");
    b.className = "primary"; b.textContent = "为已达标原稿准备复验题"; actions.append(b);
    b.onclick = () => projectWrite(coach, data, { action: "prepare_transfer", parent: main.id }, back, el);
  } else if (p.transfer_state === "ready" && p.transfer && main?.id === p.transfer.parent) {
    actions.insertAdjacentHTML("beforeend", `<h3>换情境复验</h3><p>${esc(p.transfer.question)}</p>
      <p>复验需独立作答，原情境达标记录会保留。</p><form data-transfer>
      <textarea aria-label="复验作答" maxlength="12000" required></textarea>
      <label><input type="checkbox" data-transfer-help>这次使用了帮助</label><p data-help-note hidden>有帮助的尝试不能作为独立复验。保留草稿，准备好后再独立作答。</p>
      <button class="primary">提交独立复验</button></form>`);
    const form = actions.querySelector("[data-transfer]"), field = form.querySelector("textarea");
    const transferKey = portfolioDraftKey(coach, id, ["transfer", p.transfer.parent, p.transfer.question]);
    field.value = portfolioRead(transferKey)?.text || "";
    const help = form.querySelector("[data-transfer-help]");
    help.checked = !!portfolioRead(transferKey)?.helped;
    const stash = () => {
      sessionStorage.setItem(transferKey, JSON.stringify({ text: field.value, helped: help.checked }));
      form.querySelector("button").disabled = help.checked;
      form.querySelector("[data-help-note]").hidden = !help.checked;
    };
    field.oninput = help.onchange = stash;
    stash();
    form.onsubmit = e => {
      e.preventDefault();
      if (!help.checked) projectWrite(coach, data, { action: "transfer", parent: main.id, text: field.value }, back, el, transferKey);
    };
  } else if (p.transfer_state !== "complete" && p.transfer_state !== "needs_question") {
    actions.insertAdjacentHTML("beforeend", `<form class="portfolioForm">
      <label>作品原稿<textarea aria-label="作品原稿" maxlength="12000" required></textarea></label>
      <label><input type="checkbox" data-help>使用了帮助</label>
      <details><summary>引用已有材料</summary><div data-selected></div><div data-materials></div><button type="button" data-load>读取材料记录</button></details>
      <div class="portfolioActions"><button type="button" class="lite" data-save>保存草稿</button><button class="primary">提交作品</button></div></form>`);
    const form = actions.querySelector("form"), field = form.querySelector("textarea"), helped = form.querySelector("[data-help]");
    let materials = saved.materials || [], parent = saved.parent ?? null;
    field.value = saved.text || ""; helped.checked = !!saved.helped;
    const stash = () => sessionStorage.setItem(key, JSON.stringify({ text: field.value, helped: helped.checked, materials, parent }));
    field.oninput = helped.onchange = stash;
    const materialBox = form.querySelector("[data-materials]"), selectedBox = form.querySelector("[data-selected]");
    const showSelected = () => {
      selectedBox.innerHTML = materials.map((m, i) => `<button type="button" data-remove="${i}">${esc(m.turn)} · 附件 ${m.index + 1} ×</button>`).join("");
      selectedBox.querySelectorAll("[data-remove]").forEach(b => b.onclick = () => {
        materials.splice(Number(b.dataset.remove), 1); stash(); showSelected();
      });
    };
    showSelected();
    form.querySelector("[data-load]").onclick = () => projectMaterials(coach, materialBox, materials, stash, showSelected);
    if (parent !== (main?.id || null)) {
      form.insertAdjacentHTML("afterbegin", '<p>原稿版本已变化。核对后可将本地草稿接到最新原稿。</p><button type="button" data-rebase>确认使用最新父稿</button>');
      form.querySelector("[data-rebase]").onclick = e => { parent = main?.id || null; stash(); e.currentTarget.remove(); };
    }
    const write = action => {
      if (!field.value.trim()) return field.focus();
      if (parent !== (main?.id || null)) return toast("请先核对父稿版本");
      stash();
      projectWrite(coach, data, { action, parent, text: field.value, helped: helped.checked, materials }, back, el, key);
    };
    form.querySelector("[data-save]").onclick = () => write("draft");
    form.onsubmit = e => { e.preventDefault(); write("submit"); };
  }
  }
  if (p.status !== "archived") {
    const b = document.createElement("button");
    b.className = "lite"; b.textContent = "归档实战"; actions.append(b);
    b.onclick = () => {
      b.outerHTML = '<div data-archive-confirm><p>归档后仍可回看，无法继续提交。</p><button>确认归档</button><button data-cancel>取消</button></div>';
      const box = actions.querySelector("[data-archive-confirm]");
      box.querySelector("button").onclick = () => projectWrite(coach, data, { action: "archive" }, back, el);
      box.querySelector("[data-cancel]").onclick = () => renderProject(coach, data, back);
    };
  }
}
async function projectMaterials(coach, box, selected, stash, reset) {
  const owner = token;
  box.innerHTML = "<p>正在读取…</p>";
  let before = null;
  async function load() {
    try {
      const page = await api("coaches/" + coach + "/history?limit=50" + (before === null ? "" : "&before=" + before));
      if (!box.isConnected || token !== owner) return;
      if (before === null) box.innerHTML = "";
      box.querySelector("[data-next-material]")?.remove();
      for (const r of [...page.items].reverse()) {
        if (!r.media || (r.outcome && r.reference?.quotable !== true)) continue;
        (r.materials || [r.media]).forEach((m, index) => {
          const b = document.createElement("button");
          b.type = "button"; b.textContent = m.name + " · 引用";
          b.onclick = () => {
            if (selected.length >= 4) return toast("最多引用四份材料");
            if (!selected.some(x => x.turn === r.id && x.index === index)) selected.push({ turn: r.id, index });
            stash(); reset();
          };
          box.append(b);
        });
      }
      before = page.before;
      if (before !== null) {
        const b = document.createElement("button");
        b.type = "button"; b.dataset.nextMaterial = "1"; b.textContent = "更多材料"; b.onclick = load; box.append(b);
      } else if (!box.children.length) box.textContent = "没有可引用的材料";
    } catch { if (box.isConnected) box.textContent = "材料读取失败，请重新打开材料列表。"; }
  }
  await load();
}
async function projectWrite(coach, data, fields, back, el, draftKey) {
  const id = data.project.id, pendingKey = portfolioDraftKey(coach, id, "pending");
  if (!el.isConnected || el.dataset.sending) return;
  const existing = portfolioRead(pendingKey);
  if (existing) return projectRecover(coach, id, pendingKey, existing, back, el.querySelector("[data-recovery]"));
  const payload = { revision: data.revision, version: data.project.version, request_id: portfolioId(), ...fields };
  sessionStorage.setItem(pendingKey, JSON.stringify({ payload, draftKey }));
  el.dataset.sending = "1";
  try {
    await api(portfolioPath(coach, id), payload);
    sessionStorage.removeItem(pendingKey);
    if (draftKey) sessionStorage.removeItem(draftKey);
    if (el.isConnected) await openProject(coach, id, back);
  } catch (e) {
    if (!el.isConnected) return;
    if (e.status && e.status < 500 && ![409, 408].includes(e.status)) {
      sessionStorage.removeItem(pendingKey);
      portfolioError(el, e, () => openProject(coach, id, back), coach, data.revision);
    } else {
      await projectRecover(coach, id, pendingKey, { payload, draftKey }, back, el.querySelector("[data-recovery]"), e);
    }
  } finally { delete el.dataset.sending; }
}
async function projectRecover(coach, id, key, pending, back, box, error = null) {
  if (!box) return;
  box.innerHTML = "<p>正在核对原请求…</p>";
  const owner = token;
  try {
    const receipt = await api(portfolioPath(coach, id) + "/requests/" + pending.payload.request_id);
    if (!portfolioLive(box, coach, owner)) return;
    if (receipt.status === "completed") {
      sessionStorage.removeItem(key);
      if (pending.draftKey) sessionStorage.removeItem(pending.draftKey);
      return openProject(coach, id, back);
    }
    box.innerHTML = `<p>${esc({ running: "正在处理，请稍后检查。", unknown: "结果不明确，请保留草稿并稍后检查。", absent: "尚未执行。请核对版本后决定。" }[receipt.status] || "结果未知。")}</p>
      <button data-check>再次检查</button>`;
    box.querySelector("[data-check]").onclick = () => projectRecover(coach, id, key, pending, back, box);
    if (receipt.status === "absent" && error?.prerequisites?.length) {
      box.insertAdjacentHTML("beforeend", error.prerequisites.map(k =>
        mapPrerequisiteLink(coach, k, receipt.revision)).join("") + '<button data-reload>重新读取实战</button>');
      box.querySelector("[data-reload]").onclick = () => { sessionStorage.removeItem(key); openProject(coach, id, back); };
    } else if (receipt.status === "absent" &&
      (receipt.revision !== pending.payload.revision || receipt.version !== pending.payload.version)) {
      box.innerHTML = '<p>版本已变化，原请求未执行。草稿已保留。</p><button data-reload>重新读取实战</button>';
      box.querySelector("[data-reload]").onclick = () => { sessionStorage.removeItem(key); openProject(coach, id, back); };
    } else if (receipt.status === "absent") {
      const retry = document.createElement("button");
      retry.textContent = "核对后重试原请求";
      box.append(retry);
      // The checked absent request can be sent only after an explicit user action.
      retry.onclick = async () => {
        retry.disabled = true;
        try {
          const check = await api(portfolioPath(coach, id) + "/requests/" + pending.payload.request_id);
          if (!box.isConnected) return;
          if (check.status !== "absent") return projectRecover(coach, id, key, pending, back, box);
          const current = await api(portfolioPath(coach, id));
          if (!box.isConnected) return;
          if (current.revision !== pending.payload.revision || current.project.version !== pending.payload.version) {
            sessionStorage.removeItem(key);
            return openProject(coach, id, back);
          }
          await api(portfolioPath(coach, id), pending.payload);
          sessionStorage.removeItem(key);
          if (pending.draftKey) sessionStorage.removeItem(pending.draftKey);
          if (box.isConnected) await openProject(coach, id, back);
        } catch { if (box.isConnected) projectRecover(coach, id, key, pending, back, box); }
      };
    }
  } catch {
    if (box.isConnected) {
      box.innerHTML = '<p>无法读取回执，草稿已保留。</p><button>检查回执</button>';
      box.querySelector("button").onclick = () => projectRecover(coach, id, key, pending, back, box);
    }
  }
}

function projectSubmission(coach, data, id, back) {
  const p = data.project, row = p.submissions.find(r => r.id === id);
  if (!row) return;
  const marks = row.feedback?.marks || [], changes = row.corrections || {};
  const el = portfolioPanel("作品点评", '<button data-pback class="lite"></button>' +
    '<h3>' + (row.kind === "transfer" ? "换情境复验" : "原情境作答") + '</h3>' +
    '<p>' + (Object.keys(changes).length ? "原点评已更正" : row.helped ? "使用帮助" : row.independent ? "独立达标" : "待完善") + '</p>' +
    (!p.valid || p.status === "archived" ? "<p>历史记录，当前不可继续修改。</p>" : "") +
    '<details><summary>查看原稿</summary><p class="portfolioText">' + esc(row.text) + '</p></details>' +
    '<div data-marks></div><p>' + esc(row.feedback?.next_step || "") + '</p><div data-change></div>');
  portfolioBack("返回实战", () => renderProject(coach, data, back), el);
  const box = el.querySelector("[data-marks]");
  box.innerHTML = marks.map(m => '<section class="portfolioMark"><b>' +
    esc(p.spec.criteria[m.criterion]?.text || "") + '</b><p>' + esc(m.result) + ' · ' + esc(m.note) + '</p>' +
    (changes[m.criterion] ? '<p>已更正 · ' + esc(changes[m.criterion]) + '</p>' :
      p.valid && p.status !== "archived" ? '<button class="lite" data-correct="' + m.criterion + '">更正此项点评</button>' : "") +
    '</section>').join("");
  box.querySelectorAll("[data-correct]").forEach(b => b.onclick = () => {
    const index = Number(b.dataset.correct), form = el.querySelector("[data-change]");
    form.innerHTML = '<form class="portfolioForm"><label>更正说明<textarea maxlength="280" required></textarea></label>' +
      '<button class="primary">确认更正点评</button><button type="button" data-cancel>取消</button></form>';
    form.querySelector("[data-cancel]").onclick = () => { form.innerHTML = ""; };
    form.querySelector("form").onsubmit = async e => {
      e.preventDefault();
      const note = form.querySelector("textarea").value.trim();
      if (!note) return;
      const submit = form.querySelector("button"); submit.disabled = true;
      try {
        const result = await api(portfolioPath(coach, p.id) + "/submissions/" + encodeURIComponent(id) + "/correction",
          { revision: data.revision, version: p.version, criterion: index, note });
        await portfolioRevision(coach, result.revision);
        if (el.isConnected) projectSubmission(coach, result, id, back);
      } catch (err) {
        if (el.isConnected) portfolioError(form, err, () => openProject(coach, p.id, back), coach, data.revision);
      } finally { submit.disabled = false; }
    };
  });
}
async function projectCompare(coach, data, left, right, back) {
  const owner = token, el = portfolioPanel("同标准两稿对照", "<p>正在读取…</p>");
  try {
    const q = new URLSearchParams({ left, right });
    const [result, fresh, coachState] = await Promise.all([
      api(portfolioPath(coach, data.project.id) + "/compare?" + q),
      api(portfolioPath(coach, data.project.id)), api("coaches/" + encodeURIComponent(coach))
    ]);
    if (!portfolioLive(el, coach, owner)) return;
    const rows = [left, right].map(id => fresh.project.submissions.find(r => r.id === id));
    const restricted = !result.valid || fresh.revision !== coachState.revision || rows.some(r => !r ||
      Object.keys(r.corrections || {}).length || (r.materials || []).some(m => {
        const original = coachState.history.find(t => t.id === m.turn);
        return !original || (original.outcome && original.reference?.quotable !== true);
      }));
    el.innerHTML = '<button data-pback class="lite"></button>' +
      (restricted ? "<p>路线或点评已变化，不能将历史评语作为改善证明。</p>" :
        result.common.map(c => '<section class="portfolioMark"><b>' + esc(c.standard) + '</b><p>前稿 · ' +
          esc(c.before.result) + (c.before_helped ? " · 使用帮助" : "") + ' · ' + esc(c.before.note) +
          '</p><p>后稿 · ' + esc(c.after.result) + (c.after_helped ? " · 使用帮助" : "") + ' · ' +
          esc(c.after.note) + '</p></section>').join(""));
    portfolioBack("返回实战", back, el);
  } catch (err) { portfolioError(el, err, () => projectCompare(coach, data, left, right, back), coach, data.revision); }
}
function evidencePath(coach, source = "") {
  return "coaches/" + encodeURIComponent(coach) + "/evidence" + (source ? "/" + encodeURIComponent(source) : "");
}
function openEvidenceFromMessage(i) {
  const row = s?.history?.[i], coach = cid;
  if (row?.outcome && row.id) openEvidence(coach, row.id, () => messageOptions(i));
}
async function openEvidenceList(coach = cid, back = null) {
  if (!coach) return;
  const owner = token, el = portfolioPanel("作答依据", '<button data-pback class="lite"></button>' +
    '<div data-evidence-rows></div><button data-more hidden>更多记录</button>');
  portfolioBack("返回", back, el);
  const list = el.querySelector("[data-evidence-rows]"), more = el.querySelector("[data-more]");
  let before = null, loading = false;
  async function load() {
    if (loading) return;
    loading = true; more.disabled = true;
    try {
      const page = await api(evidencePath(coach) + "?limit=20" + (before === null ? "" : "&before=" + before));
      if (!portfolioLive(el, coach, owner)) return;
      if (before === null) list.innerHTML = "";
      for (const r of page.items) {
        const b = document.createElement("button");
        b.className = "portfolioRow"; b.dataset.source = r.source;
        const status = r.status === "active" && r.criteria?.some(c => c.status !== "active") ? "limited" : r.status;
        b.innerHTML = '<b>' + esc((coach === cid && node(r.node)?.title) || r.node) + '</b><small>' +
          esc(evidenceStatus(status)) + ' · ' + esc(r.result) + '</small>';
        b.onclick = () => openEvidence(coach, r.source, () => openEvidenceList(coach, back));
        list.append(b);
      }
      if (!list.children.length) list.textContent = "暂无作答依据。";
      before = page.before; more.hidden = before === null;
    } catch (err) { portfolioError(el, err, load, coach, s?.revision); more.hidden = false; }
    finally { loading = false; more.disabled = false; }
  }
  more.onclick = load;
  await load();
}
function evidenceStatus(status) {
  return ({ active: "当前可用", limited: "分项已更正", withdrawn: "已撤回", stale: "版本已变化",
    correct: "已更正", withdraw: "已撤回" })[status] || "状态未知";
}
// Recheck the exact source, node, scope and revision before displaying an excerpt.
async function authorizedEvidence(coach, row, revision, criterionIndex = null) {
  if (!row?.source || !row.node || !row.scope || !Number.isInteger(revision)) return null;
  if (row.reference?.quotable !== true && !(row.reference?.status === "limited" && criterionIndex !== null)) return null;
  const q = new URLSearchParams({ node: row.node, scope: row.scope, revision });
  if (criterionIndex !== null) q.set("criterion_index", criterionIndex);
  const ref = await api(evidencePath(coach, row.source) + "/reference?" + q);
  return ref.source === row.source && ref.node === row.node && ref.scope === row.scope ? ref : null;
}
async function openNodeEvidence(coach, source, key, scope, revision, back) {
  const owner = token;
  try {
    const row = await api(evidencePath(coach, source));
    if (token !== owner || row.node !== key || row.scope !== scope) return toast("依据与当前节点不匹配，请重新查看");
    const ref = await authorizedEvidence(coach, row, revision);
    if (token !== owner) return;
    if (!ref || row.reference.quotable !== true) return toast("此记录不能作为当前依据，请从练习记录查看原作");
    const index = cid === coach ? s?.history.findIndex(r => r.id === source && r.node === key && r.scope === scope) : -1;
    if (index >= 0) visitTurn(index);
    else openEvidence(coach, source, back);
  } catch { if (token === owner) toast("依据已更新或无法读取，请重新查看节点"); }
}
async function openEvidence(coach, source, back = null) {
  const owner = token, el = portfolioPanel("作答依据详情", "<p>正在读取…</p>");
  try {
    const [row, page] = await Promise.all([
      api(evidencePath(coach, source)), api(evidencePath(coach) + "?limit=1")
    ]);
    if (!portfolioLive(el, coach, owner)) return;
    const ref = await authorizedEvidence(coach, row, page.revision);
    if (!portfolioLive(el, coach, owner)) return;
    el.innerHTML = '<button data-pback class="lite"></button><h3>' + esc((coach === cid && node(row.node)?.title) || row.node) +
      '</h3><p>' + esc(evidenceStatus(row.reference.status)) + '</p>' +
      (ref && row.reference.quotable === true ? '<section class="portfolioMark"><b>当前授权依据</b><p>' +
        esc(ref.excerpt || "") + '</p></section>' :
        "<p>此原作不能作为当前教学依据或改善证明。可主动查看历史原作。</p>") +
      '<button class="lite" data-original>查看历史原作</button><div data-raw></div>' +
      '<h3>分项点评</h3><div data-criteria></div><div data-change></div>' +
      '<button class="lite" data-whole>更正或撤回整份依据</button>';
    portfolioBack("返回", back || (() => openEvidenceList(coach)), el);
    el.querySelector("[data-original]").onclick = () => {
      const raw = el.querySelector("[data-raw]");
      raw.innerHTML = '<section class="portfolioMark"><b>历史原作</b>' +
        '<p class="portfolioText">' + esc(row.response || row.media?.transcript ||
          (row.responses || []).join("\n") || "未保存文字原作") + '</p><p>此处仅供回看原始记录。</p>' +
        (row.media ? '<button class="lite" data-raw-file>打开历史附件</button><div data-file-preview></div>' : "") + '</section>';
      const file = raw.querySelector("[data-raw-file]");
      if (file) file.onclick = () => evidenceRawFile(coach, source, row.media.name, file);
    };
    const criteria = el.querySelector("[data-criteria]");
    for (const c of row.criteria || []) {
      const section = document.createElement("section");
      section.className = "portfolioMark";
      section.innerHTML = '<b>' + esc(c.title) + '</b><p>' + esc(evidenceStatus(c.status)) + ' · ' + esc(c.result) + '</p>' +
        (c.status === "active" && (row.reference.quotable || row.reference.status === "limited")
          ? '<button class="lite" data-part>核对分项权限</button>' : "") +
        '<button class="lite" data-part-change>更正或撤回此项</button><div data-part-result></div>';
      criteria.append(section);
      const check = section.querySelector("[data-part]");
      if (check) check.onclick = async () => {
        check.disabled = true;
        try {
          const part = await authorizedEvidence(coach, row, page.revision, c.index);
          if (!section.isConnected) return;
          section.querySelector("[data-part-result]").textContent = part?.mark
            ? "保留的判断：" + part.mark.title + " · " + part.mark.result
            : part && row.reference.quotable ? "此项可用，原文见当前授权依据。" : "此项不可引用。";
        } catch { if (section.isConnected) section.querySelector("[data-part-result]").textContent = "权限已变化，请重新读取。"; }
        finally { check.disabled = false; }
      };
      section.querySelector("[data-part-change]").onclick = () => evidenceChange(el, coach, source, page.revision, c.index, back);
    }
    el.querySelector("[data-whole]").onclick = () => evidenceChange(el, coach, source, page.revision, null, back);
  } catch (err) { portfolioError(el, err, () => openEvidence(coach, source, back), coach, s?.revision); }
}
async function evidenceRawFile(coach, source, name, button) {
  button.disabled = true;
  try {
    const blob = await api("coaches/" + encodeURIComponent(coach) + "/assets/" + encodeURIComponent(source) + "?index=0", null, true);
    if (!button.isConnected) return;
    const box = button.nextElementSibling, type = fileType(name);
    box.replaceChildren();
    if (["photo", "wave", "film"].includes(type)) {
      const url = URL.createObjectURL(blob), media = document.createElement(
        type === "photo" ? "img" : type === "wave" ? "audio" : "video");
      media.src = url;
      if (type === "photo") media.alt = name;
      else { media.controls = true; media.setAttribute("playsinline", ""); }
      media.style.maxWidth = "100%";
      box.append(media);
      whenClosed($(".sheet"), () => URL.revokeObjectURL(url));
    } else {
      const save = document.createElement("button");
      save.textContent = "保存历史附件 · " + name;
      save.onclick = () => download(blob, name);
      box.append(save);
      if (/\.(txt|md|csv|json)$/i.test(name)) {
        const text = document.createElement("pre");
        text.textContent = (await blob.text()).slice(0, 65536);
        box.append(text);
      }
    }
  } catch { if (button.isConnected) toast("历史附件读取失败，请重试"); }
  finally { button.disabled = false; }
}
function evidenceChange(el, coach, source, revision, criterion, back) {
  const box = el.querySelector("[data-change]");
  box.innerHTML = '<form class="portfolioForm"><label>更正说明<textarea maxlength="280"></textarea></label>' +
    '<button class="primary" type="submit">确认更正</button><button type="button" data-withdraw>撤回' +
    (criterion === null ? "整份依据" : "此项") + '</button><button type="button" data-cancel>取消</button><div data-confirm></div></form>';
  box.querySelector("[data-cancel]").onclick = () => { box.innerHTML = ""; };
  const send = async action => {
    const note = box.querySelector("textarea").value.trim();
    if (action === "correct" && !note) return box.querySelector("textarea").focus();
    const buttons = box.querySelectorAll("button"); buttons.forEach(b => b.disabled = true);
    try {
      const result = await api(evidencePath(coach, source), { revision, action, criterion, ...(note ? { note } : {}) });
      await portfolioRevision(coach, result.revision);
      if (el.isConnected) openEvidence(coach, source, back);
    } catch (err) {
      if (el.isConnected) portfolioError(box, err, () => openEvidence(coach, source, back), coach, revision);
    } finally { buttons.forEach(b => b.disabled = false); }
  };
  box.querySelector("form").onsubmit = e => { e.preventDefault(); send("correct"); };
  box.querySelector("[data-withdraw]").onclick = () => {
    const confirm = box.querySelector("[data-confirm]");
    confirm.innerHTML = '<p>撤回后原作仍可回看，此范围不再作为依据。确认撤回？</p><button type="button">确认撤回</button>';
    confirm.querySelector("button").onclick = () => send("withdraw");
  };
  box.scrollIntoView({ block: "nearest" });
}
