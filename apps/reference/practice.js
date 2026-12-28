function markList(r) {
  if (!r.marks?.length) return "";
  const labels = r.skill_result?.case === "rhythm"
    ? { met: "已记录", partial: "再完善", missing: "待补充" }
    : { met: "达标", partial: "再完善", missing: "待补充" };
  const rows = r.marks.map((mark) => {
    const reason = mark.reason || "";
    return `<div><b class="${mark.result}">${labels[mark.result]}</b>${esc(mark.title)}
      ${reason ? `<p>${esc(reason)}</p>` : ""}</div>`;
  });
  return `<div class="rubric">${rows.join("")}</div>`;
}
function skillRecordLabel(row) {
  if (row.skill_result?.scope !== "case_only") return attemptVerdict(row);
  if (row.skill_result.case === "rhythm")
    return row.outcome === "retry" ? "自述待补充" : row.outcome === "assisted" ? "受助自述" : "已记录自述";
  if (row.outcome === "assisted" || (row.outcome === "pass" && row.helped)) return "本题受助完成";
  if (row.outcome === "pass") return "本题独立完成";
  return attemptVerdict(row);
}
function skillRecordNote(row) {
  if (row.skill_result?.scope !== "case_only" || row.skill_result.case === "rhythm") return "";
  return '<details class="moreInfo"><summary>记录范围</summary><p>仅记录本题，不改变路线进度。</p></details>';
}
function practiceId(x) {
  return x?.practice_id || x?.id;
}
function practiceRecords() {
  closeSheet();
  const rows = s.history.flatMap((row, index) => row.outcome ? [{ row, index }] : []).reverse();
  const list = rows.map(({ row, index }) => {
    const title = row.exercise?.title || node(row.node)?.title || "练习记录";
    const date = row.at ? new Date(row.at * 1000).toLocaleDateString("zh-CN", {
      month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit",
    }) : "";
    return `<button class="practiceRecordRow" onclick="practiceDetail(${index})">
      <span><strong>${esc(title)}</strong><small>${esc(date)}</small></span>
      <em>${esc(row.reference && row.reference.status !== "active" ? "历史点评已变化" : skillRecordLabel(row) || "查看点评")}</em>${icon("next", 16)}</button>`;
  }).join("");
  sheet("练习记录", `<div class="practiceRecordList">${list || "<p>暂无练习记录</p>"}</div>`);
}
function practiceDetail(i) {
  const row = s.history[i];
  if (!row?.outcome) return toast("这条练习记录已不可用");
  closeSheet();
  sheet("练习详情", `<div class="practiceDetail">
    <button class="practiceRecordBack" onclick="practiceRecords()">${icon("back", 16)}全部练习记录</button>
    ${row.reference && row.reference.status !== "active" ? '<p role="status">此记录的依据已变化，原作仅供历史回看。</p>' : ""}
    ${skillRecordNote(row)}
    <div class="nodeActions">${row.skill_result?.scope === "case_only" ? "" : `<button class="lite" onclick="openEvidenceFromPractice(${i})">查看作答依据</button>`}
    ${row.project_offer ? `<button class="lite" onclick="openPracticeProject(${i})">查看实战提议</button>` : ""}</div>
    ${lesson(row, i)}
  </div>`);
  whenClosed($(".sheet"), stopAudio);
}
function openEvidenceFromPractice(i) {
  const row = s?.history?.[i];
  if (row?.outcome && row.id) openEvidence(cid, row.id, () => practiceDetail(i));
}
function openPracticeProject(i) {
  const row = s?.history?.[i];
  if (row?.project_offer && row.id) openProjects(cid, row.id, () => practiceDetail(i));
}
function repeatable(r) {
  return r?.outcome && r.exercise && r.exercise.kind !== "dialogue" &&
    (!r.reference || r.reference.status === "active");
}
function practiceActions(r, i) {
  if (!repeatable(r)) return "";
  const key = practiceId(r.exercise);
  const sameTask = s.history.some(
    (other) => other !== r && repeatable(other) && practiceId(other.exercise) === key,
  );
  const again = s.plan && !s.pending;
  if (!sameTask && !again) return "";
  return `<div class="actions rehearsalActions">
    ${again ? `<button onclick="repeatPractice(${i})">${icon("target", 16)}再练这段</button>` : ""}
    ${sameTask ? `<button onclick="comparePractice(${i})">${icon("book", 16)}前后对照</button>` : ""}
  </div>`;
}
function rehearsalMenu() {
  const recent = [];
  const seen = new Set();
  for (let i = s.history.length - 1; i >= 0 && recent.length < 5; i--) {
    const r = s.history[i];
    if (!repeatable(r) || seen.has(practiceId(r.exercise))) continue;
    seen.add(practiceId(r.exercise));
    recent.push(`<button class="choice" onclick="repeatPractice(${i})">
      ${icon("book", 18)}<span>${esc(r.exercise.title)}</span>${icon("next", 16)}</button>`);
  }
  closeSheet();
  sheet(
    "反复练习",
    `${s.exercise
      ? '<button class="primary" onclick="exercise()">继续当前练习</button>'
      : '<button class="primary" onclick="rehearsalForm()">自定练习</button>'}
      ${recent.length ? `<div class="rehearsalList"><h3>最近练过</h3>${recent.join("")}</div>` : ""}`,
  );
}
function rehearsalForm() {
  closeSheet();
  sheet(
    "自定练习",
    `<form class="prefForm rehearsalForm" onsubmit="saveRehearsal(event)">
      <label>练习名称<input class="field" name="title" required maxlength="100" placeholder="例如，副歌前四小节"></label>
      <label>练习内容<textarea class="answer" name="prompt" required maxlength="1800" rows="3" placeholder="例如，用 60 BPM 弹这四小节，录下来回听。"></textarea></label>
      <label>练习标准<textarea class="answer" name="criteria" required maxlength="504" rows="2" placeholder="例如，换弦时拍子不断。每行写一项。"></textarea></label>
      <button class="primary" type="submit">开始练习</button>
    </form>`,
  );
  $(".rehearsalForm input").focus();
}
function saveRehearsal(event) {
  event.preventDefault();
  const data = new FormData(event.currentTarget);
  const title = data.get("title").trim();
  const prompt = data.get("prompt").trim();
  const criteria = data.get("criteria")
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter(Boolean);
  if (!title || !prompt || !criteria.length) return toast("请填好内容和练习标准");
  if (criteria.length > 5 || criteria.some((line) => line.length > 100))
    return toast("请写 1–5 项练习标准，每项最多 100 字");
  act("rehearse", "", null, null, false, {
    rehearsal: { task: { title, prompt, criteria } },
  });
}
function repeatPractice(i) {
  if (busy) return toast("请等待上一轮完成");
  const r = s.history[i];
  if (!repeatable(r)) return toast("此题依据已变化，请查看当前练习");
  if (s.exercise) {
    if (practiceId(s.exercise) === practiceId(r.exercise)) return exercise();
    return toast("请先完成或结束手上的练习");
  }
  act("rehearse", "", null, null, false, { rehearsal: { attempt_id: r.id } });
}
function lessonSteps(l, nodeDetail = false) {
  const steps = Array.isArray(l?.steps) ? l.steps : [];
  const criteria = Array.isArray(l?.criteria) ? l.criteria : [];
  return `<div class="lessonSteps">
 ${steps.length ? `<h3>练习步骤</h3><ol>${steps.map((line) => `<li>${esc(line)}</li>`).join("")}</ol>` : ""}
 ${l.example ? `<blockquote><b>示范</b>${esc(l.example)}</blockquote>` : ""}
 ${criteria.length ? `<h3>达标标准</h3>${nodeDetail
    ? `<ul class="ndCriteria">${criteria.map(line => `<li>${esc(line)}</li>`).join("")}</ul>`
    : criteria.map((line) => `<div class="criterion">${icon("ok", 17)}${esc(line)}</div>`).join("")}` : ""}
 ${l.pitfall ? `<div class="pitfall">${icon("lamp", 19)}<span>${nodeDetail ? "容易出错 · " : ""}${esc(l.pitfall)}</span></div>` : ""}</div>`;
}
// A detail sheet is a read-only snapshot. Actions resolve against the same
// account, coach, revision and node scope before doing anything.
function nodeDetailState(id) {
  const n = s?.plan?.nodes?.find(item => item.id === id);
  if (!n || !s.route?.includes(id) || !cid || !token) return null;
  const done = Array.isArray(s.done) ? s.done : [];
  const requires = Array.isArray(n.requires) ? n.requires : null;
  const missing = requires?.filter(key => !done.includes(key)) || [];
  const status = s.current === id ? "正在练" : done.includes(id) ? "已通过" :
    s.skipped?.includes(id) ? "暂跳" : !requires ? "先修待确认" : !missing.length ? "可开始" : "待解锁";
  return { n, id, status, requires, missing, scope: s.scopes?.[id], coach: cid,
    owner: token, revision: s.revision, view };
}
function nodeDetailValid(ctx) {
  const now = nodeDetailState(ctx.id);
  // Returning from a conversation can restore the same sheet DOM with a new view.
  return !!now && ctx.owner === token && ctx.coach === cid &&
    (ctx.view === view || ctx.overlay?.isConnected) &&
    ctx.revision === s.revision && ctx.scope === now.scope;
}
function nodeDetailButton(action, label, key = "", primary = false) {
  return `<button type="button" class="${primary ? "primary" : "ndRow"}" data-nd="${action}" data-key="${esc(key)}">${esc(label)}</button>`;
}
function nodeDetailPendingKey(ctx) {
  return "nodeLessonPending:" + ctx.coach + ":" + ctx.id;
}
function nodeDetailMain(ctx) {
  if (!Number.isInteger(ctx.revision)) return ["refresh", "重新读取节点", ""];
  if (s.pending) return ["pending", "查看待确认路线", ""];
  if (s.exercise?.node === ctx.id) return ["work", "继续原练习", ""];
  if (ctx.missing.length && !["已通过", "正在练"].includes(ctx.status)) {
    const first = ctx.missing.find(k => nodeDetailState(k));
    return first ? ["node", "查看前置任务", first] : ["refresh", "重新读取节点", ""];
  }
  if (s.exercise) return ["resume", "继续手上的练习", ""];
  // Older plans may not expose a scope. Keep the editable question and read
  // paths available without starting a scoped write against an unknown version.
  if (!ctx.scope) return ["ask", "就此节点问私教", ""];
  if (ctx.status === "已通过") return ["work", "换题复习", ""];
  if (ctx.status === "正在练") return ["work", "开始练习", ""];
  return ["ask", "就此节点问私教", ""];
}
function nodeLesson(id) {
  const ctx = nodeDetailState(id);
  if (!ctx) return toast("节点已不可用，请返回当前路线");
  const { n, status, requires, missing } = ctx, l = n.lesson;
  const history = (s.history || []).map((r, i) => ({ ...r, i }))
    .filter(r => r.node === id || (!r.node && r.focus === id)).reverse();
  const [action, label, key] = nodeDetailMain(ctx);
  const oldSheet = $(".nodeDetailSheet");
  const opener = oldSheet?.nodeDetailOpener || document.activeElement;
  closeSheet();
  const prereqs = (requires || []).map(k => {
    const related = nodeDetailState(k);
    return related ? nodeDetailButton("node", related.n.title + " · " + related.status, k) :
      '<p class="ndMuted">前置节点已不可用</p>';
  }).join("");
  const gaps = (s.learning?.[id]?.gaps || []).map((gap, i) => gap.source && ctx.scope
    ? nodeDetailButton("gap", "待巩固 · " + gap.title, String(i))
    : `<p class="ndMuted">待巩固 · ${esc(gap.title)}</p>`).join("");
  const rows = history.map(r => {
    const old = !ctx.scope || r.scope !== ctx.scope;
    const visibility = ({withdrawn:"已撤回", limited:"部分依据已更正", stale:"依据已过期"})[r.reference?.status];
    return `<button type="button" class="ndRow" data-nd="visit" data-key="${esc(r.id || "")}" ${r.id ? "" : "disabled"}>
      <span>${esc(r.exercise?.title || r.user?.slice(0, 50) || "学习记录")}${r.exercise?.rehearsal ? " · 固定练习" : ""}${old ? (r.scope ? " · 旧版" : " · 范围未确认") : ""}${visibility ? " · " + visibility : ""}</span>
      ${r.id ? icon("next", 17) : ""}</button>`;
  }).join("");
  const hasNotes = !!s.notes?.[ctx.scope];
  const materialHistory = history.filter(r => !r.exercise?.rehearsal &&
    (!r.reference || r.reference.status === "active"));
  const hasSources = !!ctx.scope && materialHistory.some(r => r.scope === ctx.scope && r.sources?.length);
  sheet(esc(n.title), `<div class="nodeDetailBody">
    <p class="ndStatus">${esc(status)}${Number.isFinite(l?.minutes) ? " · " + l.minutes + " 分钟" : ""}${!l ? " · 暂无练法" : ""}${status === "待解锁" && missing.length ? " · 缺 " + missing.length + " 项先修" : ""}</p>
    ${l?.objective && l.objective.trim() !== n.title.trim() ? `<p class="ndGoal">${esc(l.objective)}</p>` : ""}
    ${!ctx.scope ? '<p class="ndMuted">版本范围未确认</p>' : ""}
    ${s.exercise && s.exercise.node !== id ? '<p class="ndMuted">另有练习进行中</p>' : ""}
    ${nodeDetailButton(action, label, key, true)}
    ${nodeReadings(id)}
    ${ctx.scope ? `<details class="nodeRecent"><summary>最近复测</summary><div class="nodeRecentBody"></div></details>` : ""}
    <div class="ndSections">
      ${l && (l.steps?.length || l.criteria?.length || l.example || l.pitfall) ? `<details><summary>步骤与达标条件</summary>${lessonSteps(l, true)}</details>` : ""}
      ${prereqs || gaps ? `<details><summary>先修与待巩固</summary>${prereqs}${gaps}</details>` : ""}
      ${ctx.scope && (hasNotes || hasSources || !s.pending) ? `<details><summary>资料与笔记</summary>${nodeMaterials(id, materialHistory)}</details>` : ""}
      ${rows ? `<details><summary>练习与对话 · ${history.length}</summary>${rows}</details>` : ""}
      <details><summary>其他操作</summary>
        ${action !== "ask" && !s.pending ? nodeDetailButton("ask", "就此节点问私教") : ""}
        ${nodeDetailButton("refresh", "重新读取节点")}
        ${ctx.scope && !l && !s.pending ? (sessionStorage.getItem(nodeDetailPendingKey(ctx))
          ? nodeDetailButton("refresh", "检查上次准备结果")
          : nodeDetailButton("enrich", "请私教补全练法")) : ""}
        ${ctx.scope && status === "正在练" && !s.pending && !s.exercise ? nodeDetailButton("skip", "暂跳此节点") : ""}
        ${!$(".atlasMap") ? practiceMapLink(id) : ""}
        ${nodeDetailButton("lab", "训练室")}
        ${s.guide === "uke" && id === "uke_2" && /\bC\b/.test(n.title) && /\bAm\b/.test(n.title) ? `<button class="chordLink" onclick="closeSheet();beatLab(true)">${sticker(1, 43)}C 和 Am 换弦跟练</button>` : ""}
        ${s.guide && s.guide !== "uke" ? workshopLink(s.guide) : ""}
      </details>
    </div>
  </div>`);
  const overlay = $(".sheet"), panel = overlay.querySelector(".panel");
  overlay.classList.add("nodeDetailSheet");
  ctx.overlay = overlay;
  const recent = panel.querySelector(".nodeRecent");
  if (recent) recent.ontoggle = () => {
    if (recent.open) void loadNodeRecent(ctx, recent);
  };
  overlay.nodeDetailOpener = opener;
  panel.setAttribute("aria-modal", "true");
  overlay.addEventListener("click", e => {
    if (e.target !== overlay) return;
    e.stopPropagation();
    panel.querySelector(":scope > .ic")?.click();
  }, true);
  panel.addEventListener("keydown", e => {
    if (e.key === "Escape") { e.preventDefault(); panel.querySelector(":scope > .ic")?.click(); return; }
    if (e.key !== "Tab") return;
    const controls = [...panel.querySelectorAll("button:not([disabled]), a[href], summary")]
      .filter(el => el.getClientRects().length && !el.closest("[hidden]") &&
        (!el.closest("details:not([open])") || el.tagName === "SUMMARY"));
    if (!controls.length) { e.preventDefault(); return; }
    if (e.shiftKey && (document.activeElement === controls[0] || document.activeElement === panel)) {
      e.preventDefault(); controls.at(-1).focus();
    } else if (!e.shiftKey && document.activeElement === controls.at(-1)) {
      e.preventDefault(); controls[0].focus();
    }
  });
  panel.addEventListener("click", e => {
    if (e.target.closest('[aria-label="关闭"], [data-nd-refresh]')) return;
    if (!nodeDetailValid(ctx)) {
      e.preventDefault();
      e.stopImmediatePropagation();
      nodeDetailChanged(panel, ctx);
    }
  }, true);
  panel.querySelectorAll("[data-nd]").forEach(button => button.onclick = async () => {
    if (!nodeDetailValid(ctx)) return nodeDetailChanged(panel, ctx);
    if (["work", "resume", "ask", "skip", "gap", "visit", "pending"].includes(button.dataset.nd) &&
        !(await nodeDetailReady(ctx, button))) return;
    if (!nodeDetailValid(ctx)) return;
    const k = button.dataset.key;
    switch (button.dataset.nd) {
      case "node": if (k) nodeLesson(k); else toast("前置节点已不可用"); break;
      case "refresh": refreshNodeDetail(ctx, button); break;
      case "work": workNode(id); break;
      case "resume": mapCommit(); closeSheet(); chat(); exercise(); break;
      case "ask": askNode(id); break;
      case "pending": mapCommit(); closeSheet(); chat(); break;
      case "gap": nodeGapEvidence(id, Number(k)); break;
      case "visit": { const i = s.history.findIndex(r => r.id === k); if (i >= 0) visitTurn(i, k); else toast("原记录已不可用"); break; }
      case "enrich": enrichNode(id, button); break;
      case "skip": confirmMapSkip(id); break;
      case "lab": lab(); break;
    }
  });
  panel.tabIndex = -1;
  panel.focus({ preventScroll: true });
  whenClosed(overlay, () => { if (!$(".sheet") && opener?.isConnected) opener.focus({ preventScroll: true }); });
}
// Before leaving the detail, verify the server still has the displayed node.
// A changed route is shown for a new choice. The original action is never replayed.
async function nodeDetailReady(ctx, button) {
  const overlay = ctx.overlay, readingView = view;
  if (busy || !overlay?.isConnected || overlay.dataset.checking) return false;
  overlay.dataset.checking = "1";
  button.disabled = true;
  const here = () => overlay.isConnected && token === ctx.owner && cid === ctx.coach && view === readingView;
  try {
    const fresh = await api("coaches/" + encodeURIComponent(ctx.coach));
    if (!here() || !nodeDetailValid(ctx)) return false;
    const exists = fresh.plan?.nodes?.some(n => n.id === ctx.id) && fresh.route?.includes(ctx.id);
    if (!exists || fresh.revision !== ctx.revision || fresh.scopes?.[ctx.id] !== ctx.scope ||
        fresh.exercise?.id !== s.exercise?.id) {
      const previous = s.revision;
      s = { ...fresh, mail: s.mail, letter: s.letter };
      if (typeof mapSyncState === "function") mapSyncState(previous);
      if (nodeDetailSyncMap(ctx.id, previous === s.revision ? null : previous)) return false;
      closeSheet();
      if (exists && nodeDetailState(ctx.id)) nodeLesson(ctx.id);
      toast("节点状态已变化，请核对后重新选择");
      return false;
    }
    return true;
  } catch (err) {
    if (!err.status && here() && button.dataset.nd === "visit" && nodeDetailValid(ctx)) {
      toast("离线查看已加载的历史记录");
      return true;
    }
    const resume = button.dataset.nd === "resume" && s.exercise ||
      button.dataset.nd === "work" && s.exercise?.node === ctx.id;
    if (!err.status && here() && resume && nodeDetailValid(ctx)) {
      toast("离线打开已加载的原题，联网后再提交");
      return true;
    }
    if (here()) toast("无法核对节点，请检查网络后重试");
    return false;
  } finally {
    delete overlay.dataset.checking;
    button.disabled = false;
  }
}
function nodeDetailChanged(panel, ctx) {
  toast("节点状态已变化，请重新查看");
  if (panel.querySelector("[data-nd-refresh]")) return;
  const b = document.createElement("button");
  b.type = "button"; b.className = "ndRow"; b.dataset.ndRefresh = ""; b.textContent = "重新查看节点";
  b.onclick = () => refreshNodeDetail(ctx, b);
  panel.append(b);
}
function nodeDetailSyncMap(id, previous) {
  if (previous === s.revision || !$(".atlasMap") || typeof mapView !== "function") return false;
  closeSheet();
  if (!s.plan || !s.route?.length) { mapBack(); return true; }
  const focus = node(id) ? id : s.current || s.route.at(-1);
  mapView(focus, typeof mapMode === "string" ? mapMode : "near");
  return false;
}
async function refreshNodeDetail(ctx, button) {
  if (busy || token !== ctx.owner || cid !== ctx.coach) return;
  const readingView = view;
  button.disabled = true;
  try {
    const fresh = await api("coaches/" + encodeURIComponent(ctx.coach));
    if (!button.isConnected || token !== ctx.owner || cid !== ctx.coach || view !== readingView || fresh.revision < s.revision) return;
    const previous = s.revision;
    s = { ...fresh, mail: s.mail, letter: s.letter };
    sessionStorage.removeItem(nodeDetailPendingKey(ctx));
    if (typeof mapSyncState === "function") mapSyncState(previous);
    if (nodeDetailSyncMap(ctx.id, previous)) return;
    if (!nodeDetailState(ctx.id)) { closeSheet(); return toast("节点已移除，请返回当前路线"); }
    nodeLesson(ctx.id);
  } catch { if (button.isConnected) toast("无法刷新，请检查网络后重试"); }
  finally { button.disabled = false; }
}
async function nodeGapEvidence(id, index) {
  const ctx = nodeDetailState(id), gap = s?.learning?.[id]?.gaps?.[index];
  if (!ctx?.scope || !Number.isInteger(ctx.revision) || !gap?.source) return;
  const overlay = $(".nodeDetailSheet"), readingView = view;
  const stillHere = () => overlay?.isConnected && token === ctx.owner && cid === ctx.coach &&
    view === readingView && s.revision === ctx.revision && s.scopes?.[id] === ctx.scope;
  try {
    const row = await api(evidencePath(ctx.coach, gap.source));
    if (!stillHere() || row.node !== id || row.scope !== ctx.scope) return;
    const ref = await authorizedEvidence(ctx.coach, row, ctx.revision);
    if (!stillHere()) return;
    if (!ref || row.reference?.quotable !== true) return toast("此记录不能作为当前依据");
    const i = (s.history || []).findIndex(r => r.id === gap.source && r.node === id && r.scope === ctx.scope);
    if (i >= 0) visitTurn(i, gap.source);
    else openEvidence(ctx.coach, gap.source, () => {
      if (token === ctx.owner && cid === ctx.coach && nodeDetailState(id)) nodeLesson(id);
    });
  } catch { if (stillHere()) toast("依据已更新或无法读取，请重新查看节点"); }
}
async function enrichNode(id, b) {
  const ctx = nodeDetailState(id);
  if (busy || !ctx?.scope || !Number.isInteger(ctx.revision) || s.pending) return;
  const pendingKey = nodeDetailPendingKey(ctx);
  if (sessionStorage.getItem(pendingKey)) return refreshNodeDetail(ctx, b);
  const current = () => token === ctx.owner && cid === ctx.coach && view === ctx.view;
  sessionStorage.setItem(pendingKey, String(ctx.revision));
  busy = true;
  b.disabled = true;
  b.textContent = "正在准备练习…";
  let uncertain = false;
  try {
    const data = await api("coaches/" + encodeURIComponent(ctx.coach) + "/lesson", {
      node: id, revision: ctx.revision,
    });
    if (token === ctx.owner && data?.plan) sessionStorage.removeItem(pendingKey);
    if (!current() || s.revision !== ctx.revision) return;
    if (!data?.plan) throw new Error("准备结果缺少路线");
    s = data;
    if (typeof mapSyncState === "function") mapSyncState(ctx.revision);
    if (b.isConnected) {
      if (nodeDetailSyncMap(id, ctx.revision)) return;
      if (nodeDetailState(id)) nodeLesson(id);
    }
  } catch (err) {
    // The request may have reached the service. Read state once, never resend it.
    if (!current()) return;
    try {
      const fresh = await api("coaches/" + encodeURIComponent(ctx.coach));
      if (!current() || fresh.revision < s.revision) return;
      const previous = s.revision;
      s = { ...fresh, mail: s.mail, letter: s.letter };
      sessionStorage.removeItem(pendingKey);
      if (typeof mapSyncState === "function") mapSyncState(previous);
      if (b.isConnected) {
        if (nodeDetailSyncMap(id, previous)) return;
        if (nodeDetailState(id)) nodeLesson(id);
      }
      toast(err.status === 409 ? "节点已更新，请核对后重试" : "已重新读取节点，请核对结果后再决定是否重试");
    } catch {
      uncertain = true;
      if (current()) {
        toast("无法确认准备结果，请联网后重新读取节点");
        const panel = b.closest(".panel");
        if (panel) nodeDetailChanged(panel, ctx);
      }
    }
  } finally {
    busy = false;
    b.disabled = uncertain;
    b.textContent = uncertain ? "准备结果待确认" : "请私教补全练法";
  }
}
function visitTurn(i, expectedId = null) {
  if (expectedId) i = s?.history?.findIndex(r => r.id === expectedId) ?? -1;
  const id = s?.history?.[i]?.id;
  if (!id) return toast("原记录已不可用");
  if (typeof historyReveal === "function" && !historyReveal(id)) return toast("原记录已不可用");
  mapCommit();
  closeSheet();
  chat();
  const target = $(".conversation")?.querySelector('[data-message-index="' + i + '"]');
  if (target) {
    (target.closest(".chatMessage") || target).scrollIntoView({ block: "center" });
    target.classList.add("litReply");
  }
}
async function workNode(id) {
  const ctx = nodeDetailState(id);
  if (!ctx || busy || s.pending) return toast("请先确认当前路线");
  const { n, missing, scope, revision } = ctx;
  if ((!scope && s.exercise?.node !== id) || !Number.isInteger(revision)) return toast("请先重新读取节点");
  if (s.exercise && s.exercise.node !== id) return toast("请先完成手上的练习");
  const parent = missing.find(k => nodeDetailState(k));
  if (!s.exercise && !s.done.includes(id) && missing.length)
    return parent ? nodeLesson(parent) : toast("前置节点已不可用，请重新读取");
  mapCommit();
  closeSheet();
  chat();
  if (s.exercise) {
    exercise();
  } else if (s.done.includes(id))
    await act("talk", "请用新的场景复习「" + n.title + "」。", id);
  else if (id === s.current)
    await act(
      "talk",
      "请按「" + n.title + "」的达标标准，给我一项可以提交的练习。",
    );
  else askNode(id);
}
function toolRail() {
  return `<div class="toolRail">${["专注计时", "节拍器", "翻卡复习"].map((x, i) => `<button onclick="openLab(${i})">${sticker(i, 46)}${x}</button>`).join("")}</div>`;
}
function lab() {
  closeSheet();
  sheet(
    "训练室",
    toolRail() +
      `<button class="choice" onclick="closeSheet();discover()">${icon("compass")}去教练广场</button>`,
  );
}
function openLab(i) {
  closeSheet();
  if (i === 0) focusClock();
  else if (i === 1) beatLab();
  else chooseDeck();
}
function whenClosed(panel, fn) {
  const observer = new MutationObserver(() => {
    if (!panel.isConnected) {
      observer.disconnect();
      fn();
    }
  });
  observer.observe(app, { childList: true });
}
function focusClock() {
  sheet(
    "专注计时",
    `<div class="clockLab">${sticker(0, 75)}<strong id="elapsed" role="timer">05:00</strong>
 <div class="durationList">${[1, 5, 10, 25].map((x) => `<button data-mins="${x}">${x} 分钟</button>`).join("")}</div>
 <div class="nodeActions"><button class="lite" id="resetClock">${icon("refresh",20)}重置</button><button class="primary" id="startClock">开始计时</button></div></div>`,
  );
  let mins = 5,
    remaining = 300000,
    until = 0,
    interval;
  const label = $("#elapsed"),
    btn = $("#startClock"),
    panel = $(".clockLab");
  function draw() {
    const seconds = Math.max(0, Math.ceil(remaining / 1000));
    label.textContent =
      String(Math.floor(seconds / 60)).padStart(2, "0") +
      ":" +
      String(seconds % 60).padStart(2, "0");
    if (seconds === 0) {
      clearInterval(interval);
      until = 0;
      btn.innerHTML = icon("refresh",20) + "再练一次";
      toast("本轮计时结束");
    }
  }
  function reset() {
    clearInterval(interval);
    until = 0;
    remaining = mins * 60000;
    btn.innerHTML = icon("play",20) + "开始计时";
    draw();
    panel
      .querySelectorAll("[data-mins]")
      .forEach((b) =>
        b.setAttribute("aria-pressed", Number(b.dataset.mins) === mins),
      );
  }
  panel.querySelectorAll("[data-mins]").forEach(
    (b) =>
      (b.onclick = () => {
        mins = Number(b.dataset.mins);
        reset();
      }),
  );
  $("#resetClock").onclick = reset;
  btn.onclick = () => {
    if (until) {
      remaining = until - Date.now();
      until = 0;
      clearInterval(interval);
      btn.innerHTML = icon("play",20) + "继续";
      draw();
      return;
    }
    if (remaining <= 0) reset();
    until = Date.now() + remaining;
    btn.innerHTML = icon("pause",20) + "暂停";
    interval = setInterval(() => {
      remaining = until - Date.now();
      draw();
    }, 200);
  };
  reset();
  whenClosed(panel, () => clearInterval(interval));
}
function chordChart(chord, frets, caption) {
  return `<article><b>${chord}</b><svg viewBox="0 0 100 94" width="100" height="94" aria-hidden="true"><g stroke="currentColor" fill="none">
 <path d="M20 22H80M20 40H80M20 58H80M20 76H80M20 22V76M40 22V76M60 22V76M80 22V76"/>
 <path d="M20 22H80" stroke-width="3"/></g>
 ${frets.map((f, i) => `<text x="${20 + i * 20}" y="14" text-anchor="middle" font-size="12" fill="currentColor">${"GCEA"[i]}</text>${f ? `<circle cx="${20 + i * 20}" cy="${13 + 18 * f}" r="7" fill="currentColor"/>` : ""}`).join("")}</svg>
 <details class="moreInfo"><summary>指法</summary><p>${caption}</p></details></article>`;
}
function beatLab(chords = false) {
  sheet(
    chords ? "换弦跟练" : "节拍器",
    `<div class="clockLab beatLab">${chords ? `<div class="chordCards">${chordChart("C", [0, 0, 0, 3], "A 弦 3 品")}${chordChart("Am", [2, 0, 0, 0], "G 弦 2 品")}</div><h3 id="measure">预备四拍，交替八小节</h3>` : sticker(1, 77)}
 <strong><span id="speed">60</span> <small>BPM</small></strong>
 <div class="beatDots"></div>
 <div class="bpmRow"><button aria-label="减速">${icon("minus",20)}</button><input aria-label="节拍速度" type="range" min="35" max="200" value="60"><button aria-label="加速">${icon("add",20)}</button></div>
 <div class="durationList">${chords ? [45, 60, 75].map((v) => `<button data-bpm="${v}">${v} BPM</button>`).join("") : [2, 3, 4, 6].map((n) => `<button data-beats="${n}">${n} 拍</button>`).join("")}</div>
 ${typeof navigator.vibrate === "function" ? '<button type="button" id="beatHaptic" aria-pressed="false">开启触觉节拍</button>' : ""}
 <button id="playBeat" class="primary">${icon("play",20)}开始跟拍</button></div>`,
  );
  let context,
    sequence = 0,
    n = 4,
    tick = 0,
    next = 0,
    job,
    stopped = true;
  const dots = $(".beatDots"),
    speed = $(".bpmRow input"),
    panel = $(".beatLab"),
    play = $("#playBeat"),
    haptic = $("#beatHaptic");
  let hapticEnabled = false;
  if (haptic) haptic.onclick = () => {
    hapticEnabled = !hapticEnabled;
    haptic.setAttribute("aria-pressed", String(hapticEnabled));
    haptic.textContent = hapticEnabled ? "关闭触觉节拍" : "开启触觉节拍";
  };
  const flashes = new Set();
  function beats() {
    tick = 0;
    dots.innerHTML = "<i></i>".repeat(n);
    panel
      .querySelectorAll("[data-beats]")
      .forEach((b) =>
        b.setAttribute("aria-pressed", Number(b.dataset.beats) === n),
      );
  }
  beats();
  panel.querySelectorAll("[data-beats]").forEach(
    (b) =>
      (b.onclick = () => {
        n = Number(b.dataset.beats);
        beats();
      }),
  );
  speed.oninput = () => ($("#speed").textContent = speed.value);
  panel.querySelectorAll("[data-bpm]").forEach(
    (b) =>
      (b.onclick = () => {
        speed.value = b.dataset.bpm;
        speed.oninput();
      }),
  );
  function measure(bar) {
    const cards = panel.querySelectorAll(".chordCards article");
    cards.forEach((el, i) =>
      el.classList.toggle("now", bar >= 0 && bar % 2 === i),
    );
    panel.querySelector("#measure").textContent =
      bar < 0
        ? "准备 · 先弹 C"
        : `第 ${bar + 1} / 8 小节 · ${bar % 2 ? "Am" : "C"}`;
  }
  panel.querySelectorAll(".bpmRow button").forEach(
    (b, i) =>
      (b.onclick = () => {
        speed.value = Number(speed.value) + (i ? 1 : -1);
        speed.oninput();
      }),
  );
  function schedule() {
    if (stopped) return;
    if (next < context.currentTime - 0.05) next = context.currentTime + 0.01;
    while (next < context.currentTime + 0.1) {
      if (chords && sequence >= 36) {
        clearInterval(job);
        const end = setTimeout(
          () => {
            flashes.delete(end);
            stop();
            panel.querySelector("#measure").textContent =
              "八小节结束，换弦时有没有停拍？";
            play.innerHTML = icon("refresh",20) + "再练一次";
          },
          Math.max(0, (next - context.currentTime) * 1000),
        );
        flashes.add(end);
        return;
      }
      const bar = Math.floor(sequence++ / 4) - 1;
      const osc = context.createOscillator(),
        vol = context.createGain(),
        position = tick;
      osc.frequency.value = tick === 0 ? 1100 : 720;
      vol.gain.setValueAtTime(0.0001, next);
      vol.gain.exponentialRampToValueAtTime(0.13, next + 0.003);
      vol.gain.exponentialRampToValueAtTime(0.0001, next + 0.057);
      osc.connect(vol);
      vol.connect(context.destination);
      osc.start(next);
      osc.stop(next + 0.06);
      const pulse = setTimeout(
        () => {
          flashes.delete(pulse);
          if (chords && position === 0) measure(bar);
          const reduced = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
          const lowResource = (navigator.hardwareConcurrency > 0 && navigator.hardwareConcurrency <= 2) ||
            (navigator.deviceMemory > 0 && navigator.deviceMemory <= 2);
          [...dots.children].forEach((d, i) => {
            const active = i === position;
            d.classList.toggle("pulse", active);
            if (reduced || lowResource) d.style.transform = "none";
            else d.style.removeProperty("transform");
          });
          if (hapticEnabled && typeof navigator.vibrate === "function")
            navigator.vibrate(position === 0 ? 28 : 14);
        },
        Math.max(0, (next - context.currentTime) * 1000),
      );
      flashes.add(pulse);
      tick = (tick + 1) % n;
      next += 60 / Number(speed.value);
    }
  }
  function stop() {
    stopped = true;
    clearInterval(job);
    flashes.forEach(clearTimeout);
    flashes.clear();
    if (hapticEnabled && typeof navigator.vibrate === "function") navigator.vibrate(0);
    context?.close();
    context = null;
    sequence = 0;
    if (chords) {
      measure(-1);
      panel.querySelector("#measure").textContent = "预备四拍，交替八小节";
    }
    play.innerHTML = icon("play",20) + "开始跟拍";
    beats();
  }
  play.onclick = async () => {
    if (!stopped) return stop();
    stopped = false;
    try {
      const current = new AudioContext();
      context = current;
      await current.resume();
      if (stopped || context !== current || !panel.isConnected) return;
      next = context.currentTime + 0.025;
      schedule();
      job = setInterval(schedule, 25);
      play.innerHTML = icon("stop",20) + "停止跟拍";
    } catch {
      stop();
      toast("无法播放节拍");
    }
  };
  const onHide = () => {
    if (document.hidden) stop();
  };
  document.addEventListener("visibilitychange", onHide);
  whenClosed(panel, () => {
    stop();
    document.removeEventListener("visibilitychange", onHide);
  });
}
async function chooseDeck() {
  const options = account.coaches
    .filter((c) => c.goal && c.id !== cid)
    .map((c) => ({ key: c.id, label: c.goal }));
  if (s?.plan && cid) options.unshift({ key: cid, label: s.plan.goal });
  if (!options.length && !guides.length) {
    const v = view;
    try { await loadGuides(); }
    catch {
      if (v === view) toast("体验卡组暂不可用，请稍后重试");
      return;
    }
    if (v !== view || $(".sheet")) return;
  }
  sheet(
    "翻卡复习",
    options
      .map(
        (c) =>
          `<button class="choice" onclick="deck('${c.key}')">${icon("book", 20)}${esc(c.label)}</button>`,
      )
      .join("") +
      `${guides.length ? "<h3>体验卡组</h3>" : ""}${guides
        .slice(0, 3)
        .map(
          (g) =>
            `<button class="choice" onclick="deck(null,'${g.id}')">${av(g.avatar, 32)}${esc(g.topic)}</button>`,
        )
        .join("")}`,
  );
}
async function deck(key, guide) {
  const panel = $(".sheet");
  const state = key
    ? key === cid
      ? s
      : await api("coaches/" + key)
    : guideBy(guide);
  if (!panel.isConnected) return;
  const cards = (state.plan?.nodes || []).filter((n) => n.lesson);
  if (!cards.length) return toast("请先在地图补全练习");
  let i = 0,
    flipped = false;
  function render() {
    const n = cards[i];
    closeSheet();
    sheet(
      "翻卡复习",
      `<div class="practiceDeck"><span>${i + 1} / ${cards.length}</span>
 <button class="flashFace" id="flip">${sticker(flipped ? 3 : 2, 67)}<h2>${esc(n.title)}</h2>${flipped ? `<p>${esc(n.lesson.example || n.lesson.steps.join(" "))}</p><b>${esc(n.lesson.criteria.join(" · "))}</b>` : `<p>${esc(n.lesson.objective)}</p>`}
 <em>${flipped ? "看正面" : "翻看示范"}</em></button>
 <div class="nodeActions"><button id="prevCard" class="lite">上一张</button><button class="primary" id="nextCard">${i === cards.length - 1 ? "完成翻卡" : "下一张"}</button></div></div>`,
    );
    $("#flip").onclick = () => {
      flipped = !flipped;
      render();
    };
    $("#prevCard").disabled = !i;
    $("#prevCard").onclick = () => {
      i--;
      flipped = false;
      render();
    };
    $("#nextCard").onclick = () => {
      if (++i === cards.length) return closeSheet();
      flipped = false;
      render();
    };
  }
  render();
}
function growthLab() {
  const n = passedChallenges().length;
  return `<button class="growthHighlight" onclick="${n ? "achievements('growth')" : "lab()"}">${sticker(n ? 4 : 8, 38)}<span><b>${n ? "通过 " + n + " 次挑战" : "去训练室热身"}</b></span>${icon("next", 17)}</button>`;
}
// The endpoint filters by node and current scope. Never infer a pairing from
// titles, timestamps or numerical differences in the browser.
async function loadNodeRecent(ctx, details) {
  const body = details.querySelector(".nodeRecentBody");
  if (!body || body.dataset.loading || body.dataset.loaded) return;
  const here = () => details.isConnected && nodeDetailValid(ctx) &&
    ctx.overlay?.contains(details);
  const render = items => {
    const rows = items.filter(x => x && typeof x.turn_id === "string" && Array.isArray(x.readings));
    body.innerHTML = rows.map(item => `<article class="nodeReadingRound">
      ${item.readings.map(r => `<div><strong>${esc(r.title || "读数")}</strong>
        <p>本次 ${esc(r.value ?? "")}</p>
        ${r.pair && r.pair.previous != null && r.pair.current != null && r.pair.unit
          ? `<p>上次 ${esc(r.pair.previous)} ${esc(r.pair.unit)} · 本次 ${esc(r.pair.current)} ${esc(r.pair.unit)}</p>` : ""}
        ${r.method || r.boundary || r.record || r.pair?.previous_record || r.pair?.caution
          ? `<details><summary>读数依据</summary>
              ${r.record ? `<p>本次原始输入 · ${esc(r.record)}</p>` : ""}
              ${r.pair?.previous_record ? `<p>上次原始输入 · ${esc(r.pair.previous_record)}</p>` : ""}
              ${[r.method, r.boundary, r.pair?.caution].filter(Boolean).map(x => `<p>${esc(x)}</p>`).join("")}
            </details>` : ""}
      </div>`).join("")}
      <button type="button" class="ndRow" data-reading-turn="${esc(item.turn_id)}">查看原消息 ${icon("next",17)}</button>
    </article>`).join("") || "<p>暂无复测记录</p>";
    body.querySelectorAll("[data-reading-turn]").forEach(b => b.onclick = () => {
      if (!here()) return;
      const i = s.history.findIndex(r => r.id === b.dataset.readingTurn && r.focus === ctx.id && r.scope === ctx.scope);
      if (i >= 0) visitTurn(i, b.dataset.readingTurn);
      else toast("原消息尚未载入，请返回对话查找");
    });
    body.dataset.loaded = "1";
  };
  body.dataset.loading = "1";
  body.textContent = "正在读取复测…";
  try {
    const data = await api("coaches/" + encodeURIComponent(ctx.coach) +
      "/nodes/" + encodeURIComponent(ctx.id) + "/readings?limit=3");
    if (!here()) return;
    if (data.node !== ctx.id || data.revision !== ctx.revision || !Array.isArray(data.items)) {
      body.textContent = "节点版本已变化，请重新查看节点。";
      const retry = document.createElement("button");
      retry.className = "ndRow"; retry.textContent = "重新查看节点";
      retry.onclick = () => refreshNodeDetail(ctx, retry);
      body.append(retry);
      return;
    }
    render(data.items);
  } catch (err) {
    if (!here()) return;
    if (err.status === 404) {
      // Older servers may lack the route. Use only public, already loaded
      // records with the exact node and scope. Never synthesize a pair.
      const cached = (s.history || []).filter(r => r.focus === ctx.id && r.scope === ctx.scope &&
        (!r.reference || r.reference.status === "active") && Array.isArray(r.readings) && r.readings.length)
        .slice(-3).reverse().map(r => ({turn_id:r.id, readings:r.readings}));
      if (cached.length) { render(cached); return; }
    }
    body.textContent = err.status === 404 ? "此版本暂无可读取的复测" : "无法读取复测，请检查网络。";
    const retry = document.createElement("button");
    retry.className = "ndRow"; retry.textContent = "重试读取";
    retry.onclick = () => void loadNodeRecent(ctx, details);
    body.append(retry);
  } finally { delete body.dataset.loading; }
}
function nodeResourceUrl(r) {
  if (!r || typeof r.title !== "string" || typeof r.url !== "string" ||
      /[\s\\\u0000-\u001f\u007f]/.test(r.url)) return null;
  try {
    const url = new URL(r.url);
    if (url.protocol !== "https:" || url.username || url.password || url.port ||
        !/^(?:[a-z0-9-]+\.)+[a-z]{2,63}$/i.test(url.hostname) ||
        /\.(local|internal|localhost)$/i.test(url.hostname) ||
        (r.host && r.host.toLowerCase() !== url.hostname.toLowerCase())) return null;
    return url.href;
  } catch { return null; }
}
function nodeReadings(id) {
  const rows = (Array.isArray(s.node_resources?.[id]) ? s.node_resources[id] : [])
    .filter(r => nodeResourceUrl(r));
  if (!rows.length) return !s.pending ? `<section class="nodeReadings" aria-label="节点资料">
    <button type="button" class="ndRow" onclick="findMaterials('${id}')">${icon("globe",18)}找学习资料</button></section>` : "";
  const link = (r) => {
    const label = esc(r.title) + " · " + esc(r.host || new URL(r.url).hostname);
    return `<a href="${esc(nodeResourceUrl(r))}" target="_blank" rel="noopener noreferrer" aria-label="${label}（在新窗口打开）"><span><b>${esc(r.title)}</b><span>${esc(r.host || new URL(r.url).hostname)}</span></span>${icon("external", 19)}</a>`;
  };
  const hasTask = rows.some((r) => r.focus);
  const practice = !s.pending && !s.exercise;
  const title = rows.length > 1 ? "更多资料 · " + (rows.length - 1) : "阅读任务";
  return `<section class="nodeReadings" aria-label="节点资料">
    ${link(rows[0])}
    <div class="readActions">
      ${hasTask || rows.length > 1 || practice ? `<details><summary>${title}</summary>
        ${rows[0].focus ? `<p>${esc(rows[0].focus)}</p>` : ""}
        ${rows.slice(1).map((r,i) => link(r) + (r.focus && r.focus !== rows[i].focus ? `<p>${esc(r.focus)}</p>` : "")).join("")}
        ${practice ? `<button type="button" onclick="findMaterials('${id}')">${icon("globe", 18)}查找更多资料</button>` : ""}
      </details>` : ""}
      ${practice ? `<button onclick="askNode('${id}',true)">${icon("play", 18)}跟着练</button>` : ""}
    </div></section>`;
}
function nodeMaterials(id, history) {
  const scope = s.scopes?.[id],
    note = s.notes?.[scope];
  const links = s.node_resources?.[id], refs = new Map();
  const pinned = new Set(Array.isArray(links) ? links.map(r => r.url) : []);
  for (const row of history) {
    if (!scope || scope !== row.scope || row.created || row.proposal || row.changes) continue;
    row.sources?.forEach((x, k) => {
      if (!pinned.has(x.url) && !refs.has(x.url)) refs.set(x.url, { title: x.title, i: row.i, k });
    });
  }
  return `<div class="studyKit">
 ${note ? `<button class="myNote" onclick="editNote('${id}')"><b>${icon("pen", 16)}我的笔记</b><span>${esc(note.text)}</span></button>` : ""}
 ${refs.size ? `<details class="nodePast"><summary>学习资料 · ${refs.size}</summary>${[...refs.values()].map((x) => `<button onclick="closeSheet();sources(${x.i},${x.k})">${esc(x.title)}</button>`).join("")}</details>` : ""}
 <div class="studyTools">
 ${!note ? `<button onclick="editNote('${id}')">${icon("pen", 16)}写笔记</button>` : ""}
 </div></div>`;
}
function findMaterials(id) {
  if (!online) return toast("请先打开联网，当前草稿仍保留");
  return askNode(id, "materials");
}
function editNote(id) {
  const previous = s.notes?.[s.scopes?.[id]]?.text || "";
  closeSheet();
  sheet(
    "我的笔记",
    `<form class="noteForm">
 <label for="noteField">${esc(node(id).title)}</label>
 <textarea id="noteField" rows="7" maxlength="2000" placeholder="记下这次的发现">${esc(previous)}</textarea>
 <div class="nodeActions"><button type="button" class="lite" onclick="nodeLesson('${id}')">取消</button><button class="primary">保存笔记</button></div>
 ${previous ? `<button type="button" id="dropNote" class="quiet danger">删除笔记</button>` : ""}
 </form>`,
  );
  const field = $("#noteField");
  field.focus();
  field.setSelectionRange(previous.length, previous.length);
  $(".noteForm").onsubmit = (e) => {
    e.preventDefault();
    if (!field.value.trim()) return toast("请先写点内容");
    return storeNote({ node: id, text: field.value }, field);
  };
  if ($("#dropNote")) $("#dropNote").onclick = () => confirmDrop(id);
}
function confirmDrop(id, scope) {
  const b = $("#dropNote");
  b.textContent = "确认删除";
  b.onclick = () =>
    storeNote(scope ? { archive: scope, text: "" } : { node: id, text: "" }, b);
}
async function storeNote(data, el) {
  if (busy) return;
  const v = view,
    old = cid;
  busy = true;
  el.disabled = true;
  const previousRevision = s.revision;
  try {
    const result = await api("coaches/" + old + "/note", {
      ...data,
      revision: s.revision,
    });
    if (v !== view || old !== cid) return;
    s = result;
    mapSyncState(previousRevision);
    if (el.isConnected) {
      if (data.node) {
        nodeLesson(data.node);
        $(".myNote")?.scrollIntoView({ block: "center" });
      } else notebook();
    }
    toast(data.text ? "笔记已保存" : "笔记已删除");
  } finally {
    busy = false;
    el.disabled = false;
  }
}
function notebook() {
  const notes = Object.entries(s.notes || {}).sort((a, b) => b[1].at - a[1].at);
  closeSheet();
  if (!notes.length) return memory();
  sheet(
    "我的笔记",
    `<div class="bookList">${notes.map(([scope, n]) => `<button class="myNote"><b>${esc(n.title)}${Object.values(s.scopes).includes(scope) ? "" : " · 旧版"}</b><span>${esc(n.text)}</span></button>`).join("")}</div>`,
  );
  $(".bookList")
    .querySelectorAll("button")
    .forEach(
      (b, i) =>
        (b.onclick = () => {
          const [scope, n] = notes[i];
          const id = s.route.find((k) => s.scopes[k] === scope);
          if (id) return nodeLesson(id);
          closeSheet();
          sheet(
            esc(n.title),
            `<p class="pastNote">${esc(n.text)}</p><button class="lite" onclick="notebook()">返回笔记</button><button class="quiet danger" id="dropNote">删除笔记</button>`,
          );
          $("#dropNote").onclick = () => confirmDrop(null, scope);
        }),
    );
}
function caseChallenge(x) {
  const count = x.items.length;
  attempt.responses ??= Array(count).fill("");
  attempt.round ??= 0;
  const i = attempt.round;
  page(
    head(x.rehearsal ? "固定练习" : "逐题挑战", "chat()") +
      `<main class="casePage">
 <section class="caseScene"><div>${portraitOf(s, 50)}<span><small>${esc(s.name)}</small><b>${esc(x.title)}</b></span></div>
 <p>${esc(x.prompt)}</p></section>
 <div class="caseProgress">${x.items.map((_, j) => `<i class="${j < i ? "past" : j === i ? "now" : ""}"></i>`).join("")}</div>
 <article class="caseCard"><div class="caseNumber">第 ${i + 1} 问 · 共 ${count} 问</div><h2>${esc(x.items[i])}</h2>
 <p>${icon("target", 16)}${esc(x.criteria[i])}</p>
 <textarea id="answer" aria-label="本轮回答" maxlength="1200" rows="5" placeholder="你会怎样回答？">${esc(attempt.responses[i])}</textarea>
 </article>
 ${practiceMapLink(x.node)}
 <div class="nodeActions">
 ${i ? `<button id="backRound" class="lite">上一问</button>` : ""}
 <button id="nextRound" class="primary">${i === count - 1 ? "提交全部回答" : "揭开下一问"}</button></div>
 <div id="attached"></div>
 <label class="caseHelp"><input id="helped" type="checkbox" ${attempt.helped ? "checked" : ""}>我借助了提示</label>
 <button class="quiet" onclick="act('${x.review ? "end_review" : "skip"}')">${x.rehearsal ? "结束练习" : x.review ? "结束复习" : "暂时跳过"}</button></main>`,
  );
  const field = $("#answer");
  showFile();
  field.oninput = () => {
    attempt.responses[i] = field.value;
    saveAttempt();
  };
  $("#helped").onchange = (e) => {
    attempt.helped = e.target.checked;
    saveAttempt();
  };
  if (i)
    $("#backRound").onclick = () => {
      attempt.round--;
      saveAttempt();
      caseChallenge(x);
    };
  $("#nextRound").onclick = () => {
    if (!field.value.trim()) {
      toast("先回答这一问");
      field.focus();
      return;
    }
    attempt.responses[i] = field.value;
    if (i === count - 1) return act("submit");
    attempt.round++;
    saveAttempt();
    caseChallenge(x);
  };
}
function caseHistory(r) {
  return `<details class="caseReview"><summary>${esc(r.exercise.title)} · ${r.responses.length} 问</summary><p>${esc(r.exercise.prompt)}</p>${r.responses.map((a, i) => `<b>${i + 1}. ${esc(r.exercise.items[i])}</b><p>${esc(a)}</p>`).join("")}</details>`;
}
