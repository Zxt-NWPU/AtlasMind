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
function livePractice(x) {
  const path = x.path || [],
    last = path.at(-1),
    round = path.length + 1;
  const helped = x.assisted || attempt.helped;
  page(
    head(
      "临场对练",
      "chat()",
      last
        ? `<button class="textbtn" onclick="dialogueLog()">回看</button>`
        : "",
    ) +
      `<main class="livePage">
 <div class="liveSky"><span>${portraitOf(s, 68)}<i></i></span><div><h2>${esc(s.name)}</h2><p>${esc(node(x.node).title)}</p></div></div>
 <div class="livePaper">
 ${
   last
     ? `<div class="replyLead"><span>${esc(methods[last.strategy])}</span>${last.anchor ? `<q>${esc(last.anchor)}</q>` : ""}</div>
 <p class="coachAnswer">${esc(last.feedback)}</p>`
     : ""
 }
 <div class="askIndex"><span>第 ${round} 问</span><i></i>${x.hint ? "" : hintButton(1)}</div>
 <h2>${esc(x.prompt)}</h2>
 ${questionHints(x)}<textarea id="answer" aria-label="对练回答" rows="4" maxlength="2000" placeholder="说说你的想法…" oninput="attempt.text=this.value;saveAttempt()">${esc(attempt.text)}</textarea>
 <div id="attached"></div>
 <div class="answerExtras"><button onclick="choose()">${icon("paper", 17)}附件</button><button onclick="recordVoice()">${icon("mic", 17)}录音</button>
 <label><input type="checkbox" id="helped" ${helped ? "checked" : ""} ${x.assisted ? "disabled" : ""} onchange="attempt.helped=this.checked;saveAttempt()">借助了提示</label></div>
 <button class="primary" onclick="liveSubmit(${round >= 5})">${round >= 5 ? "提交并点评" : "回答"}</button>
 <div class="liveMore">${round < 5 ? '<button onclick="liveSubmit(true)">答完这问就点评</button>' : ""}<button onclick="leaveLive()">结束对练</button></div>
 </div></main>`,
  );
  showFile();
}
function leaveLive() {
  sheet(
    "结束这次对练？",
    `<p>已提交的回答会保留，本轮不计通过。</p><div class="nodeActions"><button class="lite" onclick="closeSheet()">继续练</button><button class="primary" onclick="closeSheet();act('end_dialogue')">确认结束</button></div>`,
  );
}
function identityPanel() {
  if (!s.plan) return "";
  return `<div class="coachIdentity">${s.personality ? `<b>${esc(s.personality)}</b>` : ""}${s.teaching ? `<p>${esc(s.teaching)}</p>` : ""}${!s.pending ? `<button onclick="closeSheet();seedDraft('我希望你以后这样带我：')">${icon("pen", 15)}调整教学风格</button>` : ""}</div>`;
}
function portraitDesign() {
  return `<div class="paintStyles">
 <div class="artHeader">${portraitOf(s, 68)}<div><b>${esc(s.name || "新私教")}</b><p>${esc(s.personality || s.teaching || s.plan?.goal || "一起探索新的目标")}</p></div></div>
 <input id="artIdea" aria-label="形象灵感" placeholder="形象灵感（可选）" maxlength="100">
 <button class="primary autoArt" onclick="drawPortrait(3)">${icon("spark", 19)}让私教设计头像</button>
 <div class="artChoices">${["彩铅", "黏土", "复古"].map((k, i) => `<button onclick="drawPortrait(${i})">${k}</button>`).join("")}</div>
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
function adjustmentLink() {
  const pending = adjustmentOffers(s).find(o => o.status === "confirmable");
  return pending && !s.pending ? '<button type="button" class="adjustmentLink" onclick="openAdjustments()">' +
    icon("clock", 16) + '查看调整</button>' : "";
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
function openAdjustments(notice = "") {
  if (!cid || !s) return;
  closeSheet();
  const coach = cid, version = view;
  const offers = adjustmentOffers(s);
  const labels = { confirmable: "待确认", confirmed: "已生效", expired: "已过期", revoked: "已撤销" };
  sheet("学习调整", '<div class="adjustmentSheet"><p>' + esc(s.name) +
    ' · 各项调整分别确认。限时影响账号今日安排，重点和来信仅影响此私教。</p>' +
    (notice ? '<p role="status">' + esc(notice) + '</p>' : "") +
    (offers.length ? offers.map((o, i) => '<section class="adjustmentEntry">' +
      adjustmentDescription(o) + '<span class="adjustmentStatus">' + esc(labels[o.status] || "状态未知") + '</span>' +
      (o.status === "confirmable" && !s.pending ? '<button type="button" class="primary" data-change="' + i + '">确认此项</button>' :
       o.status === "confirmed" ? '<button type="button" data-change="' + i + '">撤销此项</button>' : "") +
      '</section>').join("") : '<p>暂无学习调整。</p>') +
    '<div class="adjustmentError" role="alert"></div></div>');
  const panel = $(".sheet");
  const current = () => cid === coach && view === version;
  panel.querySelectorAll("[data-change]").forEach(button => {
    button.onclick = async () => {
      if (adjustmentSending || busy || !current()) return;
      const offer = offers[Number(button.dataset.change)];
      if (!offer || !["confirmable", "confirmed"].includes(offer.status)) return;
      adjustmentSending = true;
      busy = true;
      panel.querySelectorAll("[data-change]").forEach(b => b.disabled = true);
      const revision = s.revision;
      const payload = offer.status === "confirmable" ? { revision, offer: offer.id } :
        { revision, undo: offer.id };
      try {
        const result = await api("coaches/" + coach + "/adjustment", payload);
        if (!current()) return;
        applyAdjustmentState(result);
        const visible = panel.isConnected;
        if ($(".conversation")) chat();
        if (visible) openAdjustments(offer.status === "confirmable" ? "已确认此项。" : "已撤销此项。");
        refreshAdjustmentSummary();
      } catch (e) {
        if (!current()) return;
        // A conflict or an uncertain network result needs a read before another action.
        try {
          const latest = await api("coaches/" + coach);
          if (!current()) return;
          applyAdjustmentState(latest);
          const visible = panel.isConnected;
          if ($(".conversation")) chat();
          if (visible) openAdjustments(e.status === 409 ? "状态已变化，请重新选择。" :
            "操作结果需要核对，请查看最新状态后再决定。");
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
