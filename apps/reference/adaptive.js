const methods = {
  clarify: "厘清细节",
  scaffold: "拆小一步",
  contrast: "对照辨析",
  transfer: "换个场景",
  reflect: "回顾复盘",
  demonstrate: "看示范",
};
function invite(previous) {
  return `<button class="inviteLive" onclick="startLive(${previous})"><span>${icon("chat", 20)}</span>${previous ? (s.history.at(-1)?.outcome === "assisted" ? "换个情境独立试" : "围绕这次回答追问") : "临场对练"}${icon("next", 16)}</button>`;
}
function startLive(previous) {
  closeSheet();
  act("interview", "", null, null, false, {
    anchor: previous ? s.history.at(-1).id : null,
  });
}
function liveSubmit(wrap = false) {
  act("submit", undefined, null, null, false, { wrap });
}
function historyButton(i) {
  return `<button class="playBack" onclick="dialogueLog(${i})">${icon("book", 16)}回看整轮问答</button>`;
}
function continueCard(x) {
  return `<button class="continueLive" onclick="exercise()"><span>${icon("chat", 17)} 继续对练 · 第 ${(x.path?.length || 0) + 1} 问</span><b>${esc(x.prompt)}</b>${icon("next", 17)}</button>`;
}
function strategyView(r, i) {
  const a = r.adjustment,
    bridge = r.bridge;
  const replay = r.exercise?.kind === "dialogue" ? historyButton(i) : "";
  if (!a || r.follow) return replay;
  const linked =
    bridge &&
    node(bridge.id) &&
    node(bridge.target)?.requires.includes(bridge.id);
  return `<section class="coachMove">
 <strong>${icon("lamp", 18)}${methods[a.strategy]}</strong>
 <p>${esc(a.next_step)}</p>
 <details><summary>为什么这样练</summary><p>${esc(a.why)}</p></details>
 ${linked ? `<button onclick="nodeLesson('${bridge.id}')">${icon("map", 18)}<span>补练 · ${esc(node(bridge.id).title)}</span>${icon("next", 17)}</button>` : ""}
 </section>${replay}`;
}
function dialogueLog(i) {
  const last = Number.isInteger(i) ? s.history[i] : null;
  const list = [...((last ? last.exercise : s.exercise).path || [])];
  if (last)
    list.push({
      question: last.exercise.prompt,
      answer: last.user || last.media?.transcript || "已提交附件",
      hint: last.exercise.hint,
      hint_detail: last.exercise.hint_detail,
      feedback: last.reply,
      turn: last.id,
    });
  closeSheet();
  sheet(
    "对练回看",
    `<ol class="roundLog">${list
      .map((r, j) => {
        const k = s.history.findIndex((x) => x.id === r.turn);
        const row = s.history[k];
        return `<li><b>${j + 1}. ${esc(r.question)}</b>${r.hint ? `<div class="replayHint">线索 · ${esc(r.hint)}</div>` : ""}${r.hint_detail ? `<div class="replayHint">具体做法 · ${esc(r.hint_detail)}</div>` : ""}<p>${esc(r.answer)}</p>
 ${(row?.materials || (row?.media ? [row.media] : [])).map((f, h) => `<button class="file" onclick="original(${k},${h})">${icon("paper", 15)}${esc(f.name)}</button>`).join("")}
 <div>${esc(r.feedback)}</div></li>`;
      })
      .join("")}</ol>`,
  );
}
function hintButton(level) {
  return `<button type="button" class="askClue" onclick="act('hint','',null,null,false,{hintLevel:${level}})">${icon("lamp", 16)}${level === 1 ? "给我提示" : "再提示一点"}</button>`;
}
function questionHints(x) {
  if (!x.hint) return "";
  return `<div class="questionHints" id="questionHints" tabindex="-1" aria-label="练习提示">
    <div class="clueText">${icon("lamp", 18)}<div><strong>线索</strong><p>${esc(x.hint)}</p></div></div>
    ${x.hint_detail ? `<div class="clueText">${icon("lamp", 18)}<div><strong>具体做法</strong><p>${esc(x.hint_detail)}</p></div></div>` : hintButton(2)}
  </div>`;
}
function comparisonView(x) {
  const chart = x.comparison;
  if (!chart || !Array.isArray(chart.values) || chart.values.length !== 2 ||
      !chart.values.every(n => Number.isFinite(n) && n >= 0 && n <= 100) ||
      typeof chart.metric !== "string" || !chart.metric.trim() ||
      typeof x.prompt !== "string" || typeof chart.prefix !== "string" ||
      !x.prompt.startsWith(chart.prefix)) return "";
  return `<figure class="caseChart">
    <figcaption>模拟数据 · 同一批次的${esc(chart.metric)}</figcaption>
    ${chart.values.map((v, i) => `<div><span>${i ? "乙" : "甲"}组</span>
      <i aria-hidden="true"><b style="width:${v}%"></b></i><strong>${v}%</strong></div>`).join("")}
  </figure>`;
}
// Dialogue cards may include a frozen list of input choices. Older cards do
// not include one; keep the text field available without inventing choices.
function skillChoices(x) {
  const options = Array.isArray(x?.input_options) ? x.input_options : x?.items;
  if (!x?.case_kind || !x.id || !Array.isArray(options) || options.length > 10 ||
      !options.every(v => typeof v === "string" && v.trim() && v.length <= 100)) return [];
  return [...new Set(options)];
}
function livePractice(x) {
  const chart = comparisonView(x);
  const path = Array.isArray(x.path) ? x.path : [],
    last = path.at(-1),
    round = path.length + 1;
  const helped = x.assisted || attempt.helped;
  const numeric = ["points", "relative"].includes(x.case_kind);
  const rhythm = x.case_kind === "rhythm";
  const quick = skillChoices(x);
  page(
    head(
      x.case_kind ? "专项练习" : "临场对练",
      "chat()",
      last
        ? `${ic("history","回看","dialogueLog()")}`
        : "",
    ) +
      `<main class="livePage">
 <div class="liveTitle">${esc(x.case_kind ? x.title || "专项练习" : node(x.node)?.title || x.title || "临场对练")}</div>
 <div class="livePaper">
 ${
   last
     ? `<div class="replyLead">${methods[last.strategy] ? `<span>${esc(methods[last.strategy])}</span>` : ""}${last.anchor ? `<q>${esc(last.anchor)}</q>` : ""}</div>
 <p class="coachAnswer">${esc(last.feedback)}</p>`
     : ""
 }
 <div class="askIndex"><span>第 ${round} 问</span><i></i>${x.hint ? "" : hintButton(1)}</div>
 ${chart}<h2>${esc(chart ? x.prompt.slice(x.comparison.prefix.length) : x.prompt)}</h2>
 ${questionHints(x)}<textarea id="answer" aria-label="对练回答" rows="${quick.length ? 2 : 4}" maxlength="2000" placeholder="${numeric ? "数值和单位" : "说说你的想法…"}" oninput="attempt.text=this.value;saveAttempt()">${esc(attempt.text)}</textarea>
 <div id="attached"></div>
 <div class="answerExtras ${quick.length ? "caseChoices" : ""}">${quick.length ? quick.map((value, i) => `<button type="button" data-exercise="${esc(x.id)}" data-skill-choice="${i}" onclick="skillInput(this)">${esc(value)}</button>`).join("") : numeric || rhythm ? "" : '<button type="button" aria-label="附件" onclick="choose()">' + icon('paper',17) + '</button><button type="button" aria-label="录音" onclick="recordVoice()">' + icon('mic',17) + '</button>'}
 <label><input type="checkbox" id="helped" ${helped ? "checked" : ""} ${x.assisted ? "disabled" : ""} onchange="attempt.helped=this.checked;saveAttempt()">借助了提示</label></div>
 <button class="primary" onclick="liveSubmit(${round >= 5})">${round >= 5 ? "提交并点评" : "回答"}</button>
 <div class="liveMore">${round < 5 && !numeric && !rhythm ? '<button onclick="liveSubmit(true)">答完这问就点评</button>' : ""}<button onclick="leaveLive()">${x.case_kind ? "结束练习" : "结束对练"}</button></div>
 </div></main>`,
  );
  showFile();
}
function skillInput(button) {
  const field = $("#answer");
  const x = s?.exercise, choices = skillChoices(x);
  const value = choices[Number(button.dataset.skillChoice)];
  if (!field || !value || button.dataset.exercise !== x?.id || attempt.id !== x.id) return;
  let text = field.value.trim();
  if (["points", "relative"].includes(x.case_kind)) {
    const suffix = [...choices].sort((a, b) => b.length - a.length).find(v => text.endsWith(v));
    if (suffix) text = text.slice(0, -suffix.length).trimEnd();
    field.value = text + value;
  } else field.value = value;
  field.dispatchEvent(new Event("input", { bubbles:true }));
  if (["points", "relative"].includes(x.case_kind) && !text) {
    field.focus();
    field.setSelectionRange(0, 0);
  } else field.blur();
}
function leaveLive() {
  sheet(
    "结束这次对练？",
    `<p>已提交的回答会保留，未提交的草稿不会写入记录。</p><div class="nodeActions"><button class="lite" onclick="closeSheet()">继续练</button><button class="primary" onclick="closeSheet();act('end_dialogue')">确认结束</button></div>`,
  );
}
function identityPanel() {
  if (!s.plan) return "";
  if (!s.personality && !s.teaching && s.pending) return "";
  return `<details class="coachIdentity"><summary>${icon("lamp",21)}<strong>教学风格</strong>${icon("next",16)}</summary>
    <div>${s.personality ? `<b>${esc(s.personality)}</b>` : ""}
    ${s.teaching && s.teaching!==s.personality ? `<p>${esc(s.teaching)}</p>` : ""}
    ${!s.pending ? `<button onclick="closeSheet();seedDraft('我希望你以后这样带我：')">${icon("pen",18)}调整教学风格</button>` : ""}</div>
  </details>`;
}
function portraitDesign() {
  return `<div class="paintStyles">
 <div class="artHeader">${portraitOf(s, 68)}<div><b>${esc(s.name || "新私教")}</b><p>${esc(s.personality || s.teaching || s.plan?.goal || "一起探索新的目标")}</p></div></div>
 <input id="artIdea" aria-label="形象灵感" placeholder="形象灵感（可选）" maxlength="100">
 <button class="primary autoArt" onclick="drawPortrait(3)">${icon("spark", 19)}让私教设计头像</button>
 <div class="artChoices">${["暖光", "冷光", "柔光"].map((k, i) => `<button onclick="drawPortrait(${i})">${k}</button>`).join("")}</div>
 </div>`;
}

function adjustmentOffers(state) {
  const result = [], seen = new Set();
  for (const row of state?.history || []) {
    const list = Array.isArray(row.adjustment_offers) ? row.adjustment_offers :
      row.adjustment_offer ? [{ ...row.adjustment_offer,
        id: row.adjustment_offer.id || row.id,
        status: row.adjustment_offer.status || (row.adjustment_revoked ? "revoked" :
          row.adjustment_expired ? "expired" : row.adjustment_confirmed ? "confirmed" : "legacy")
      }] : [];
    for (const offer of list) {
      if (!offer?.id || seen.has(offer.id)) continue;
      seen.add(offer.id);
      result.push(offer);
    }
  }
  // Older responses expose a single offer on the history row.
  const latest = new Map();
  for (const offer of result) latest.set(offer.kind, offer.id);
  const today = new Intl.DateTimeFormat("sv-SE", { timeZone: "Asia/Shanghai",
    year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date());
  for (const offer of result) {
    if (offer.status !== "legacy") continue;
    offer.status = !offer.starts_on || !offer.ends_on ? "unknown" :
      today < offer.starts_on || today > offer.ends_on || latest.get(offer.kind) !== offer.id
        ? "expired" : "confirmable";
  }
  return result.reverse();
}
function adjustmentLink(row) {
  const hasOffers = row?.id && adjustmentOffers(s).some(o => adjustmentSource(o.id) === row.id);
  return hasOffers ? '<button type="button" class="adjustmentLink" data-turn="' + esc(row.id) +
    '" onclick="openAdjustments(undefined,this.dataset.turn)">' +
    icon("clock", 16) + '查看调整</button>' : "";
}
function adjustmentSource(id) {
  return [...(s?.history || [])].reverse().find(row =>
    (row.adjustment_offers || []).some(o => o.id === id) ||
    (!row.adjustment_offers && row.adjustment_offer &&
      (row.adjustment_offer.id || row.id) === id))?.id;
}
function adjustmentDescription(o) {
  const names = { minutes: "今日时限", focus: "周内重点", reminder: "单次来信" };
  const scope = o.applies_to === "account_today" || o.kind === "minutes" ?
    "账号今日安排" : o.applies_to === "coach" ? "此私教" : "范围未提供";
  const period = [o.starts_on, o.ends_on].filter(Boolean);
  const dates = period.length === 2 && period[0] === period[1] ? period[0] : period.join(" 至 ");
  let value = o.kind === "minutes" && Number.isFinite(o.minutes) ?
    (o.minutes ? o.minutes + " 分钟" : "今天暂停安排") :
    o.kind === "focus" ? (o.title || o.node || "目标未提供") :
    o.kind === "reminder" ? (o.clock || "时间未提供") : "内容未提供";
  return '<strong>' + esc(names[o.kind] || o.kind || "学习调整") + '</strong><p>' +
    esc(value) + '</p><small>' + esc(scope) + (dates ? " · " + esc(dates) + " 北京时间" : "") +
    '</small>';
}
let adjustmentSending = false;
function openAdjustments(notice = "", source = null) {
  if (!cid || !s) return;
  closeSheet();
  const coach = cid, version = view;
  const offers = adjustmentOffers(s).filter(o => !source || adjustmentSource(o.id) === source);
  const confirmLabels = { minutes: "确认限时", focus: "确认重点", reminder: "确认来信" };
  const labels = { confirmable: "待确认", confirmed: "已生效", expired: "已过期", revoked: "已撤销" };
  sheet("学习调整", '<div class="adjustmentSheet"><details class="moreInfo"><summary>调整范围</summary><p>限时影响账号今日安排，重点和来信仅影响' + esc(s.name) + '。</p></details>' +
    (notice ? '<p role="status">' + esc(notice) + '</p>' : "") +
    (offers.length ? offers.map((o, i) => '<section class="adjustmentEntry">' +
      adjustmentDescription(o) + '<span class="adjustmentStatus">' + esc(labels[o.status] || "状态未知") + '</span>' +
      (adjustmentSource(o.id) ? '<button type="button" data-adjustment-source="' + i + '">查看原消息</button>' : "") +
      (o.status === "confirmable" && !s.pending ? '<button type="button" class="primary" data-change="' + i + '">' +
       esc(confirmLabels[o.kind] || "确认此项") + '</button>' :
       o.status === "confirmed" ? '<button type="button" data-change="' + i + '">撤销此项</button>' : "") +
      '</section>').join("") : '<p>暂无学习调整。</p>') +
    (source ? '<button type="button" data-adjustment-back>返回原消息</button>' : "") +
    '<div class="adjustmentError" role="alert"></div></div>');
  const panel = $(".sheet");
  const current = () => cid === coach && view === version;
  const back = panel.querySelector("[data-adjustment-back]");
  if (back) back.onclick = () => historyVisit(source);
  panel.querySelectorAll("[data-adjustment-source]").forEach(button => {
    button.onclick = () => {
      const id = adjustmentSource(offers[Number(button.dataset.adjustmentSource)].id);
      const index = historyIndex(id);
      if (index < 0) return toast("原消息已不可用");
      historyVisit(id);
    };
  });
  panel.querySelectorAll("[data-change]").forEach(button => {
    button.onclick = async () => {
      if (adjustmentSending || busy || !current()) return;
      if (historyPending(coach).length) return historyOpenPending();
      const offer = offers[Number(button.dataset.change)];
      if (!offer || !["confirmable", "confirmed"].includes(offer.status)) return;
      adjustmentSending = true;
      busy = true;
      panel.querySelectorAll("[data-change]").forEach(b => b.disabled = true);
      const revision = s.revision;
      const request_id = crypto.randomUUID().replaceAll("-", "");
      const payload = offer.status === "confirmable" ? { revision, request_id, offer: offer.id } :
        { revision, request_id, undo: offer.id };
      try {
        const result = await postRecoverable(coach, "adjustment", payload, { command: "adjustment", source });
        if (!current()) return;
        applyAdjustmentState(result);
        const visible = panel.isConnected, anchor = historyAnchor();
        if ($(".conversation")) { chat(); historyRestoreAnchor(anchor); }
        if (visible) openAdjustments(offer.status === "confirmable" ? "已确认此项。" : "已撤销此项。", source);
        refreshAdjustmentSummary();
      } catch (e) {
        if (!current()) return;
        if (e.recovery) {
          showRequestRecovery(e.recovery.entry, e.recovery);
          return;
        }
        // A conflict or an uncertain network result needs a read before another action.
        try {
          const latest = e.latest || await api("coaches/" + coach);
          if (!current()) return;
          applyAdjustmentState(latest);
          const visible = panel.isConnected, anchor = historyAnchor();
          if ($(".conversation")) { chat(); historyRestoreAnchor(anchor); }
          if (visible) openAdjustments(e.code === "request_conflict" ? "请求编号冲突，请重新选择。" :
            e.status === 409 ? "状态已变化，请重新选择。" :
            "操作结果需要核对，请查看最新状态后再决定。", source);
          refreshAdjustmentSummary();
        } catch {
          if (current() && panel.isConnected) {
            const error = panel.querySelector(".adjustmentError");
            error.textContent = "无法核对最新状态，请重新读取。";
            const retry = document.createElement("button");
            retry.textContent = "重新读取";
            retry.onclick = () => reloadAdjustments(coach, version);
            error.append(retry);
          }
        }
      } finally {
        adjustmentSending = false;
        busy = false;
      }
    };
  });
}
function applyAdjustmentState(result) {
  if (result.revision < s.revision) return;
  s = { ...result, letter: result.letter || s.letter, mail: result.mail || s.mail };
}
async function refreshAdjustmentSummary() {
  const owner = account?.name;
  try {
    const latest = await api("coaches");
    if (account?.name === owner) account = latest;
  } catch {}
}
async function reloadAdjustments(coach, version) {
  try {
    const latest = await api("coaches/" + coach);
    if (cid !== coach || view !== version) return;
    applyAdjustmentState(latest);
    if ($(".conversation")) chat();
    openAdjustments("已重新读取，请重新选择。");
  } catch (e) { toast(e.message || "读取失败"); }
}
