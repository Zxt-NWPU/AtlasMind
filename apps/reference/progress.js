let agendaRequest = 0;
function dayPlan() {
  return `<h2 class="dayHeading">今天练什么<button class="ic" type="button" aria-label="刷新安排" onclick="refreshDayPlan(this)">${icon("refresh",19)}</button></h2><section class="schedule">
 <div class="durationList" aria-label="可用时间">${[5, 10, 20, 30].map((n) => `<button onclick="loadAgenda(${n})" data-budget="${n}">${n} 分钟</button>`).join("")}</div>
 <div id="agenda" aria-live="polite"></div></section>`;
}
async function loadAgenda(minutes) {
  const box = $("#agenda");
  if (!box) return;
  if (![5, 10, 20, 30].includes(minutes)) minutes = 10;
  const owner = account.name, request = ++agendaRequest, v = view;
  localStorage.setItem("daily:" + owner, minutes);
  box.parentElement
    .querySelectorAll("[data-budget]")
    .forEach((b) =>
      b.setAttribute("aria-pressed", Number(b.dataset.budget) === minutes),
    );
  // Keep the next controls from jumping under a tap as the budget changes.
  box.style.minHeight = (box.offsetHeight || (account.coaches.length ? 242 : 96)) + "px";
  box.setAttribute("aria-busy", "true");
  box.innerHTML = '<div class="sk sk-skel" role="status" aria-label="正在安排"><div class="sk-row"><i class="av"></i><div class="ln"><i></i><i></i></div></div><i class="pic"></i></div>';
  const current = (expectedView = v) => request === agendaRequest && view === expectedView && box.isConnected && account?.name === owner;
  try {
    const items = await api("today?minutes=" + minutes);
    if (!current()) return;
    if (!Array.isArray(items)) throw new Error("安排不可用");
    let tasks = items.filter(t => t && typeof t.coach === "string" &&
      typeof t.node === "string" && typeof t.title === "string" &&
      Number.isInteger(t.revision) && Number.isFinite(t.minutes) && t.minutes > 0 &&
      account.coaches.some(c => c.id === t.coach));
    if (tasks.length !== items.length) throw new Error("安排不完整");
    // The budget can exclude an ongoing challenge. Keep the server's order for
    // other tasks and offer the existing challenge first when it is absent.
    const active = tasks.some(t => t.launch) ? [] : account.coaches.filter(c => c.challenge);
    const ongoing = active.map(c => {
      const task = tasks.find(t => t.coach === c.id);
      return task ? { ...task, reason: "接着完成", warmup: false } :
        { coach: c.id, revision: c.revision, name: c.name, title: c.challenge,
          reason: "接着完成", resume: true };
    });
    tasks = [...ongoing, ...tasks.filter(t => !active.some(c => c.id === t.coach))];
    if (!tasks.length) return agendaEmpty(box, minutes);
    const card = (t, first) => {
      const coach = account.coaches.find(c => c.id === t.coach);
      const time = t.launch?.minutes || t.minutes;
      const criterion = t.basis?.criterion || t.focus;
      const reason = t.reason || (t.basis?.reason === "repeat_gap" ? "同一标准多次未满足" : "");
      const basis = [reason, criterion].filter((v,i,items) =>
        v && !["下一步","接着完成","按当前路线安排","短时热身"].includes(v) &&
        v !== t.title && v !== t.task && items.indexOf(v) === i);
      const show = basis.length || (t.node && (t.basis?.source || t.source));
      return `<section class="agendaTask">
 <div class="agendaHeading">${portraitOf(coach, 42)}<span><b>${esc(t.title)}</b>
 <span class="taskOwner">${esc(t.name || coach.name)}${time ? ` · ${time} 分钟` : ""}</span></span></div>
 ${t.task && t.task !== t.title ? `<p>${esc(t.task)}</p>` : ""}
 ${show ? `<details class="agendaBasis"><summary aria-label="为什么安排这项">${icon("info",21)}</summary>
 <div class="agendaRationale">${basis.map(text=>`<p>${esc(text)}</p>`).join("")}<div class="agendaEvidence"></div></div></details>` : ""}
 <button class="agendaItem ${first ? "primary" : "lite"}" type="button">${t.launch ? ({resume:"继续练习", warmup:"开始热身", review:"开始复习", practice:"开始练习", lesson:"查看练法", letter:"回答原题"}[t.launch.kind] || "查看练习") : t.reason === "接着完成" ? "继续练习" : t.warmup ? "开始短热身" : t.review ? "开始复习" : "查看练习"} ${icon("next", 16)}</button></section>`;
    };
    box.innerHTML = card(tasks[0], true) + (tasks.length > 1 ?
      `<details class="agendaMore"><summary>其他任务 · ${tasks.length - 1}${icon("next",18)}</summary><div class="otherTasks">${tasks.slice(1).map(t => card(t, false)).join("")}</div></details>` : "");
    box.querySelectorAll(".agendaTask").forEach((el, i) => {
      const t = tasks[i];
      el.querySelector(".agendaItem").onclick = () => openAgendaTask(t, box, current);
      const details = el.querySelector(".agendaBasis");
      if (!details) return;
      details.ontoggle = () => {
        if (details.open) agendaEvidence(t, el.querySelector(".agendaEvidence"), current);
      };
    });
  } catch {
    if (current()) agendaRefresh(box, "暂时无法读取安排。");
  } finally {
    if (current()) {
      box.style.minHeight = "";
      box.removeAttribute("aria-busy");
    }
  }
}
function agendaProof(t, data, authorized = null) {
  const scope = data.scopes?.[t.node];
  if (!scope || (t.scope && t.scope !== scope)) return null;
  const criterion = t.basis?.criterion || t.focus;
  const source = t.basis?.source || t.source;
  if (!source) return null;
  // The reference endpoint omits the permission object for an allowed excerpt.
  // A limited reference contains only a mark and never exposes the answer.
  if (authorized) {
    if (authorized.source !== source || authorized.node !== t.node || authorized.scope !== scope ||
        (criterion && authorized.criterion && authorized.criterion !== criterion)) return null;
    return { criterion: authorized.mark?.title || authorized.criterion || criterion,
      answer: authorized.reference ? "" : authorized.excerpt || "" };
  }
  const row = data.history?.findLast(r => r.id === source &&
    r.node === t.node && r.scope === scope && r.outcome && !r.exercise?.rehearsal &&
    (!criterion || r.marks?.some(m => m.title === criterion &&
      ["missing", "partial"].includes(m.result))));
  if (!row || t.launch || row.reference?.quotable !== true) return null;
  return { criterion, answer: row.user || row.media?.transcript || "" };
}
async function agendaEvidence(t, el, current) {
  if (el.dataset.loaded || el.dataset.loading || !t.node) return;
  el.dataset.loading = "1";
  try {
    const data = await api("coaches/" + encodeURIComponent(t.coach));
    if (!current() || !el.isConnected) return;
    if (data.revision !== t.revision) {
      el.textContent = "路线已更新，请重新安排。";
      return;
    }
    let reference = null;
    const source = t.basis?.source || t.source, scope = data.scopes?.[t.node];
    if (t.launch && source && scope) {
      const query = new URLSearchParams({ node: t.node, scope, revision: t.revision });
      const criterion = t.basis?.criterion || t.focus;
      if (criterion) query.set("criterion", criterion);
      if (criterion) {
        const detail = await api("coaches/" + encodeURIComponent(t.coach) + "/evidence/" + encodeURIComponent(source));
        if (!current() || !el.isConnected) return;
        const mark = detail.criteria?.find(c => c.title === criterion && c.status === "active");
        if (mark) query.set("criterion_index", mark.index);
      }
      reference = await api("coaches/" + encodeURIComponent(t.coach) + "/evidence/" +
        encodeURIComponent(source) + "/reference?" + query);
      if (!current() || !el.isConnected) return;
    }
    const proof = agendaProof(t, data, reference);
    el.textContent = proof?.answer ? "上次回答：" + proof.answer : "";
    if (!el.textContent && !el.previousElementSibling) {
      el.closest("details").remove();
      return;
    }
    el.dataset.loaded = "1";
  } catch {
    if (current() && el.isConnected) el.textContent = "暂时无法查看依据，收起后可重试。";
  } finally {
    delete el.dataset.loading;
  }
}
function agendaEmpty(box, minutes) {
  const coaches = account.coaches;
  box.innerHTML = coaches.length ? `<p>暂无待练任务</p>
 ${coaches.map((c, i) => `<button class="agendaItem lite" data-coach-index="${i}">${esc(c.name || "创建私教")} · ${esc(c.goal ? c.current || "查看阶段与路线" : "继续探索目标")} ${icon("next", 16)}</button>`).join("")}` :
    `<button class="agendaItem primary" type="button">创建第一位私教</button>`;
  if (!coaches.length) box.querySelector(".agendaItem").onclick = () => newCoach();
  else box.querySelectorAll("[data-coach-index]").forEach(b => {
    const c = coaches[Number(b.dataset.coachIndex)];
    b.onclick = () => openAgendaTask({ coach: c.id, revision: c.revision }, box,
      () => box.isConnected && account.coaches === coaches);
  });
}
function agendaRefresh(box, message) {
  box.textContent = message + " ";
  const button = document.createElement("button");
  button.className = "lite";
  button.textContent = "重新安排";
  button.onclick = () => refreshDayPlan(button);
  box.append(button);
}
async function refreshDayPlan(button) {
  if (button.disabled) return;
  button.disabled = true;
  button.setAttribute("aria-busy","true");
  try {
    await growth();
  } catch {
    toast("连接失败，请稍后刷新");
  } finally {
    button.disabled = false;
    button.removeAttribute("aria-busy");
  }
}
// Legacy daily actions still use /turn. Bound their network waits so a stalled
// connection cannot keep the shared busy flag set indefinitely.
async function agendaFetch(path, data, current = null) {
  if (current && !current()) throw new DOMException("页面已变化", "AbortError");
  const owner = token;
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), data ? 120000 : 10000);
  const watch = current ? setInterval(() => { if (!current()) controller.abort(); }, 250) : null;
  try {
    const response = await fetch("/api/" + path, {
      method: data ? "POST" : "GET", signal: controller.signal,
      headers: { Authorization: "Bearer " + (owner || ""), "Content-Type": "application/json" },
      body: data ? JSON.stringify(data) : undefined,
    });
    const body = await response.json().catch(error => {
      if (response.ok) throw error;
      return {};
    });
    if (!response.ok) {
      if (response.status === 401 && owner && token === owner) { clearSession(); login(); }
      const detail = body.detail;
      const error = new Error(typeof detail === "string" ? detail : detail?.message || "连接失败，请稍后重试");
      error.status = response.status;
      error.code = detail?.code;
      error.prerequisites = detail?.prerequisites;
      throw error;
    }
    if (data && owner === token) window.lessonNotices?.changed(path);
    return body;
  } finally { clearTimeout(timer); if (watch !== null) clearInterval(watch); }
}
async function agendaLegacyTalk(coach, revision, text, reviewNode, v) {
  const owner = token, current = () => token === owner && cid === coach && view === v;
  if (busy || !current()) return;
  const payload = { command: "talk", text, revision, request_id: launchId(),
    search: online ? null : false, thinking: deep };
  if (reviewNode) payload.review_node = reviewNode;
  let entry, acquired = false, stopProgress = () => {};
  try {
    entry = await recoverySave(coach, payload, { command: "talk", input: text, typing: false, suffix: "turn" });
    if (!current() || busy) { recoveryRemove(entry.key); return; }
    busy = acquired = true;
    stopProgress = liveProgress("talk", payload.request_id, v, coach);
    let fresh;
    try {
      fresh = await agendaFetch("coaches/" + encodeURIComponent(coach) + "/turn", payload, current);
      if (!Number.isInteger(fresh?.revision)) throw new Error("练习响应不完整");
    }
    catch (error) {
      if (!current()) return;
      const base = "coaches/" + encodeURIComponent(coach);
      const [receipt, state] = await Promise.allSettled([
        agendaFetch(base + "/turns/" + payload.request_id, null, current), agendaFetch(base, null, current)
      ]);
      if (!current()) return;
      const check = { status: receipt.status === "fulfilled" ? receipt.value.status : "unknown",
        state: state.status === "fulfilled" ? state.value : null };
      if (error.status && error.status < 500) {
        recoveryRemove(entry.key);
        if (check.state && check.state.revision >= s.revision) { s = check.state; chat(); }
        historyShowError(error, coach);
      } else if (check.status === "completed" && check.state) {
        recoveryRemove(entry.key);
        historyApplyRecovered(entry, check.state);
      } else await showRequestRecovery(entry, check);
      return;
    }
    recoveryRemove(entry.key);
    if (current()) { s = fresh; chat(); }
  } catch (error) {
    if (current()) toast(error.message || "连接失败，请稍后重试");
  } finally { stopProgress(); if (acquired) busy = false; }
}
async function openAgendaTask(t, box, current) {
  if (busy || box.dataset.opening || !current()) return;
  box.dataset.opening = "1";
  if (t.launch) {
    try {
      await openServerLaunch(t, { onBack: () => growth() });
    } finally {
      delete box.dataset.opening;
    }
    return;
  }
  const v = ++view, owner = account.name;
  try {
    const data = await agendaFetch("coaches/" + encodeURIComponent(t.coach), null, () => view === v && current(v));
    if (v !== view || !current(v) || account?.name !== owner) return;
    const target = data.plan?.nodes?.find(n => n.id === t.node);
    const valid = data.revision === t.revision &&
      (t.reason !== "接着完成" || !!data.exercise) && (t.resume ?
      data.exercise?.title === t.title && data.route?.includes(data.exercise.node) : !t.node ||
      (target && data.route?.includes(t.node) && !data.pending &&
        (data.exercise ? data.exercise.node === t.node :
          t.review ? data.done?.includes(t.node) : data.current === t.node)));
    if (!valid || (t.scope && data.scopes?.[t.node] !== t.scope)) {
      agendaRefresh(box, "路线已更新，请重新查看。");
      return;
    }
    const proof = agendaProof(t, data);
    // Match enter() only after the requested coach and route have been checked.
    s = data;
    cid = t.coach;
    quoteId = null;
    attempt = {};
    attachment = [];
    chat();
    if (data.pending) return;
    if (data.exercise) return exercise();
    if (!t.node) return;
    if ((t.targeted || t.basis?.reason === "repeat_gap") && proof?.criterion) return await agendaLegacyTalk(t.coach, data.revision,
      `这次只练「${proof.criterion}」，给我一道${t.minutes}分钟以内的短题。`,
      t.review ? t.node : null, v);
    if (t.review) return await agendaLegacyTalk(t.coach, data.revision,
      `请用一个新情境带我复习「${t.title}」，控制在${t.minutes}分钟。`, t.node, v);
    if (t.warmup) return await agendaLegacyTalk(t.coach, data.revision,
      `我只有${t.minutes}分钟，围绕「${t.title}」给我一个短热身。`, null, v);
    nodeLesson(t.node);
  } catch (e) {
    if (v === view && current(v)) agendaRefresh(box, "连接失败，请重新查看。");
  } finally {
    delete box.dataset.opening;
  }
}
function pairs() {
  const groups = new Map();
  for (const e of events) {
    if (!e.coach || !e.node || !e.scope || !e.outcome || e.rehearsal || e.skill_result) continue;
    const key = JSON.stringify([e.coach, e.node, e.scope]);
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(e);
  }
  return [...groups.values()];
}
function pairSection() {
  const list = pairs();
  if (!list.length) return "";
  return `<h2>前后对照</h2>${list.slice(0, 3).map(([e, ...prior], i) =>
    `<div class="growthNodePair"><button class="trialLine compareLine" onclick="compareAttempts(${i})">${sticker(3, 47)}<span><b>${esc(e.title)}</b><small>${esc(account.coaches.find(c => c.id === e.coach)?.name || "")} · ${prior.length + 1} 次作答</small></span>${icon("next", 17)}</button>
      ${mapLink(e.coach, e.node, null, e.scope).replace("在地图中查看", "回到对应节点")}</div>`
  ).join("")}`;
}
async function compareAttempts(i) {
  const list = pairs()[i];
  if (!list?.length) return;
  const key = list[0].coach, v = ++view;
  try {
    const data = await api("coaches/" + key);
    if (v !== view) return;
    const indexes = list.map(e => data.history.findIndex(r =>
      r.id === e.turn && r.node === e.node && r.scope === e.scope && r.outcome && !r.exercise?.rehearsal && !r.skill_result
    ));
    if (indexes.some(j => j < 0)) {
      await growth();
      return toast("记录已更新，请重新查看");
    }
    cid = key;
    s = data;
    showComparison(indexes, data.name, "growth()");
  } catch (e) {
    if (v === view) toast(e.message || "读取失败，请重试");
  }
}
function comparePractice(i) {
  const r = s.history[i], key = practiceId(r?.exercise);
  if (!key || !r.node) return toast("缺少原题标识，无法对照");
  const indexes = s.history.flatMap((row, j) =>
    repeatable(row) && row.node === r.node && practiceId(row.exercise) === key &&
    (!row.scope || !r.scope || row.scope === r.scope) &&
    JSON.stringify([row.exercise.prompt, row.exercise.criteria, row.exercise.items || []]) ===
      JSON.stringify([r.exercise.prompt, r.exercise.criteria, r.exercise.items || []]) ? [j] : []
  ).reverse();
  if (indexes.length < 2) return toast("至少完成两次同题作答才能对照");
  const back = $(".practiceDetail") ? `chat();practiceDetail(${i})` : `visitTurn(${i})`;
  showComparison(indexes, r.exercise.title, back, true);
}
function comparisonMarks(r) {
  const criteria = r.exercise?.criteria;
  if (!Array.isArray(criteria) || !Array.isArray(r.marks)) return new Map();
  return new Map(r.marks.filter(m => criteria.filter(c => c === m.title).length === 1 &&
    r.marks.filter(x => x.title === m.title).length === 1 &&
    ["met", "partial", "missing"].includes(m.result)).map(m => [m.title, m]));
}
function comparisonSummary(old, recent) {
  const a = comparisonMarks(old), b = comparisonMarks(recent);
  const improved = [], remaining = [], kept = [];
  for (const [title, mark] of b) {
    const previous = a.get(title);
    if (!previous) continue;
    if (previous.result !== "met" && mark.result === "met") improved.push(title);
    if (mark.result !== "met") remaining.push(title);
    else if (previous.result === "met") kept.push(title);
  }
  const help = recent.helped || recent.outcome === "assisted";
  const samePrompt = old.exercise?.prompt && old.exercise.prompt === recent.exercise?.prompt;
  const changes = [
    improved.length && `<p><b>从待补到达标</b> · ${improved.map(esc).join("、")}</p>`,
    remaining.length && `<p><b>还要再练</b> · ${remaining.map(esc).join("、")}</p>`,
    kept.length && `<p><b>两次都做到了</b> · ${kept.map(esc).join("、")}</p>`,
  ].filter(Boolean);
  if (!changes.length) {
    const ordered = samePrompt && recent.exercise.kind === "order" &&
      old.exercise.kind === "order" && old.outcome === "retry" &&
      ["pass", "assisted"].includes(recent.outcome) && old.user && recent.user &&
      JSON.stringify(old.exercise.items) === JSON.stringify(recent.exercise.items);
    changes.push(ordered
      ? `<p>上次的顺序是「${esc(old.user)}」。这次按「${esc(recent.user)}」完成，顺序正确。</p>`
      : "<p>暂无逐项对照结果</p>");
  }
  return `<section class="compareSummary"><h3>这次的变化</h3>
    ${!samePrompt && (improved.length || kept.length || remaining.length) ? "<p>题目不同，仅对照相同标准。</p>" : ""}
    ${changes.join("")}
    ${help ? "<p>本次使用了提示</p>" : ""}
    ${old.helped || old.outcome === "assisted" ? "<p>上次使用了提示。</p>" : ""}
  </section>`;
}
async function showComparison(indexes, title, back, fixed = false) {
  const state = s, coach = cid, owner = token, v = view;
  const rows = indexes.map(i => state.history[i]);
  try {
    let ready = rows.every(r => r?.id && r.reference?.status === "active");
    if (ready && fixed) {
      const fresh = await api("coaches/" + encodeURIComponent(coach));
      ready = fresh.revision === state.revision && rows.every(r =>
        fresh.history.some(x => x.id === r.id && x.node === r.node && x.scope === r.scope &&
          x.reference?.status === "active"));
    }
    const allowed = ready ? await Promise.all(rows.map(async row => {
      // A fixed rehearsal can be compared as a historical exercise only.
      if (fixed && row.reference.quotable !== true) return true;
      return !!(await authorizedEvidence(coach, { ...row, source: row.id }, state.revision));
    })) : [];
    if (cid !== coach || token !== owner || view !== v) return;
    if (s.revision !== state.revision || indexes.some((index, i) => s.history[index]?.id !== rows[i]?.id)) {
      return toast("记录已变化，请重新查看");
    }
    if (ready && allowed.every(Boolean)) return renderComparison(indexes, title, back, fixed);
    page(head("前后对照", back) + '<main class="comparisons"><p>部分依据已更正、撤回或过期，不能作为改善证明。</p>' +
      rows.map((r, i) => '<button class="lite" data-old-source="' + i + '">查看历史记录 ' + (i + 1) + '</button>').join("") + '</main>');
    document.querySelectorAll("[data-old-source]").forEach(b => b.onclick = () => {
      const r = rows[Number(b.dataset.oldSource)];
      if (r?.id) openEvidence(coach, r.id, () => showComparison(indexes, title, back, fixed));
    });
  } catch {
    if (cid === coach && token === owner && view === v)
      toast("无法核对依据，请重新读取后对照");
  }
}
function renderComparison(indexes, title, back, fixed = false) {
  function originalTask(ex) {
    const items = ex.kind === "scenario" ? [] : ex.items || [];
    return `<details class="${fixed ? "sameTask" : ""}"><summary>原题与练习标准</summary>
      <p>${esc(ex.prompt || "原题未保存")}</p>
      ${items.length ? `<ol>${items.map(t => `<li>${esc(t)}</li>`).join("")}</ol>` : ""}
      <ul>${(ex.criteria || []).map(c => `<li>${esc(c)}</li>`).join("")}</ul></details>`;
  }
  function panel(n, label) {
    const j = indexes[n], r = s.history[j], ex = r.exercise || {};
    const files = r.materials || (r.media ? [r.media] : []);
    return `<article><div class="line"><b>${label}</b><em class="${r.outcome}">${esc(attemptVerdict(r) || "结果未知")}</em></div>
      ${fixed ? "" : originalTask(ex)}
      ${r.helped || r.outcome === "assisted" ? '<small class="comparisonHelp">使用了提示</small>' : ""}
      ${ex.hint || ex.hint_detail ? `<details class="moreInfo"><summary>当时的提示</summary>${[ex.hint, ex.hint_detail].filter(Boolean).map(h => `<p class="replayHint">${esc(h)}</p>`).join("")}</details>` : ""}
      ${r.responses?.length ? r.responses.map((answer, k) =>
        `<p><b>${esc(ex.items?.[k] || "第 " + (k + 1) + " 问")}</b><br>${esc(answer)}</p>`).join("") :
        `<p>${esc(r.user || r.media?.transcript || (files.length ? "" : "未保存文字回答"))}</p>`}
      ${files.map((f, x) => `<button class="file" onclick="original(${j},${x})">${icon("paper", 16)}${esc(f.name)}</button>`).join("")}
      ${ex.path?.length ? historyButton(j) : ""}${markList(r)}
      ${r.reply && !r.marks?.some(mark => mark.reason === r.reply) ? `<div class="feedback">${esc(r.reply)}</div>` : ""}
      <button class="revisit" onclick="visitTurn(${j})">查看原对话 ${icon("next", 14)}</button></article>`;
  }
  const selector = indexes.length > 2 ? `<label class="comparePicker">选一次对照<select id="oldTurn">${indexes.slice(1).map((_, j) =>
    `<option value="${j + 1}">第 ${indexes.length - j - 1} 次</option>`
  ).reverse().join("")}</select></label>` : "";
  const task = s.history[indexes[0]].exercise;
  page(head("前后对照", back) + `<main class="comparisons"><h2>${esc(fixed ? title : s.history[indexes[0]].exercise?.title || title)}</h2>
    <p>${fixed ? "固定练习" : esc(title) + " · 主线节点"}${!fixed && s.scopes?.[s.history[indexes[0]].node] !== s.history[indexes[0]].scope ? " · 历史版本" : ""}</p>
    ${!fixed && s.scopes?.[s.history[indexes[0]].node] === s.history[indexes[0]].scope
      ? mapLink(cid, s.history[indexes[0]].node, null, s.history[indexes[0]].scope).replace("在地图中查看", "回到对应节点") : ""}
    ${fixed ? originalTask(task) : ""}
    ${selector}<div id="twoAttempts"></div>
    ${fixed ? `<button class="primary" onclick="repeatPractice(${indexes[0]})">再练这段</button>` : ""}</main>`);
  function update(n) {
    if (indexes.length === 1) {
      const r = s.history[indexes[0]];
      const current = s.scopes?.[r.node] === r.scope && s.route?.includes(r.node);
      $("#twoAttempts").innerHTML = "<p>只有一次作答，暂时无法判断变化。</p>" + panel(0, "最近作答") +
        (current ? `<button class="primary" onclick="nodeLesson('${r.node}')">查看下次练习</button>` :
          "<p>此记录的路线版本已变化，请返回地图查看当前任务。</p>");
      return;
    }
    $("#twoAttempts").innerHTML = comparisonSummary(s.history[indexes[n]], s.history[indexes[0]]) +
      panel(n, n === indexes.length - 1 ? "首次作答" : "第 " + (indexes.length - n) + " 次") + panel(0, "最近作答");
  }
  update(indexes.length > 1 ? 1 : 0);
  if ($("#oldTurn")) {
    $("#oldTurn").value = "1";
    $("#oldTurn").onchange = e => update(Number(e.target.value));
  }
}
function milestones() {
  const days = new Set(
    events.filter((e) => e.at).map((e) => dayKey(new Date(e.at * 1000))),
  ).size;
  const groups = pairs(), owner = token, v = view;
  // Journal rows do not carry evidence permissions. Check the coach snapshots
  // before awarding a badge for a change in performance.
  if (groups.length) queueMicrotask(async () => {
    const coaches = [...new Set(groups.map(g => g[0].coach))];
    const states = await Promise.all(coaches.map(c => api("coaches/" + encodeURIComponent(c)).catch(() => null)));
    if (token !== owner || view !== v) return;
    const byCoach = new Map(coaches.map((c, i) => [c, states[i]]));
    const improved = groups.filter(group => {
      const data = byCoach.get(group[0].coach);
      const valid = group.filter(e => data?.history.some(r => r.id === e.turn && r.node === e.node &&
        r.scope === e.scope && !r.skill_result && r.reference?.quotable === true));
      return valid.some((e, i) => e.outcome === "pass" && valid.slice(i + 1).some(x => ["retry", "assisted"].includes(x.outcome)));
    }).length;
    const badge = $("[data-verified-badge]");
    if (badge && improved) {
      badge.classList.add("earned");
      badge.onclick = () => showBadge(1, improved, 1);
    }
  });
  const count = events.filter((e) => e.work).length;
  return `<section class="milestones">${[
    [7, days, "首次启程", 1],
    [4, 0, "突破难关", 1],
    [3, count, "作品成册", 3],
  ]
    .map(
      ([i, n, label, goal], j) =>
        `<button ${j === 1 ? "data-verified-badge" : ""} class="${n >= goal ? "earned" : ""}" onclick="showBadge(${j},${n},${goal})">${sticker(i, 56)}<small>${label}</small></button>`,
    )
    .join("")}</section>`;
}
function showBadge(i, n, goal) {
  const [title, rule, action, label] = [
    ["首次启程", "跟私教完成首次对话", "archive('all','me')", "查看学习记录"],
    [
      "突破难关",
      "在未通过或借助提示后，独立通过同一节点的练习",
      "growth()",
      "查看成长",
    ],
    ["作品成册", "积累三份作品或资料", "archive('work','me')", "我的作品"],
  ][i];
  sheet(
    title,
    `<div class="badgeDetail">${sticker([7, 4, 3][i], 90)}<h3>${n >= goal ? "已获得" : n + " / " + goal}</h3><p>${rule}</p><button class="primary" onclick="closeSheet();${action}">${label}</button></div>`,
  );
}
function nextStage() {
  const last = s.done.at(-1);
  return `<section class="stageEnd">${sticker(4, 72)}<h3>${esc(s.plan.stage)} · 阶段完成</h3>
 <p>已通过 ${s.done.length} 项练习</p>
 ${s.route.length < 80 ? `<button class="primary" onclick="act('talk','请根据我的练习表现，保留原来的学习成果，帮我把路线延伸到下一个阶段。',null,null,true)">拓展下一阶段</button>` : ""}
 <button class="quiet" onclick="nodeLesson('${last}')">换个场景再练</button></section>`;
}
