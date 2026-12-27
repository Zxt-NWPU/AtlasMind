// A side exercise has its own receipt and draft. Leave the open lesson untouched.
function readingButton(file, i, j) {
  if (!s.plan || !/\.(txt|md|csv|pdf)$/i.test(file.name)) return "";
  return `<button class="readThis" aria-label="用这份资料考我" onclick="readPractice(${i},${j})">${icon("book",16)}考我</button>`;
}

function readingQuote(text, quote) {
  const start = quote ? text.indexOf(quote) : -1;
  return start < 0 ? esc(text) : esc(text.slice(0,start)) + "<mark>" + esc(quote) +
    "</mark>" + esc(text.slice(start + quote.length));
}

async function readPractice(i, index, focusId) {
  const ctx = studyContext(), turn = s.history[i]?.id;
  if (!turn || busy) return;
  const file = (s.history[i].materials || [s.history[i].media])[index];
  const path = ctx.path + "/reading", key = "practice:reading:" + JSON.stringify([account.name,cid,turn,index]);
  closeSheet();
  sheet("资料小测", '<div class="readingPage">正在打开资料…</div>');
  const panel = $(".sheet .readingPage");
  const active = () => ctx.current() && panel.isConnected;
  const options = (list, selected) => list.map(([id,text]) =>
    `<option value="${esc(id)}" ${id===selected?"selected":""}>${esc(text)}</option>`).join("");
  let data, target = "";
  async function load() {
    try {
      const pending = sessionStorage.getItem(key);
      if (pending) {
        const receipt = await api(path + "/requests/" + pending);
        if (!active()) return;
        if (receipt.status === "running") return recover("私教正在核对原文");
        if (receipt.status === "unknown") {
          recover("没查到上次的完整结果");
          const reset = document.createElement("button");
          reset.className = "lite";
          reset.textContent = "放弃等待，查看已保存的练习";
          reset.onclick = () => { sessionStorage.removeItem(key); load(); };
          panel.append(reset);
          return;
        }
        sessionStorage.removeItem(key);
      }
      const fresh = await api(path + "?turn=" + encodeURIComponent(turn) + "&index=" + index);
      if (!active()) return;
      if (fresh.revision !== s.revision) {
        const state = await api(ctx.path);
        if (!active()) return;
        studySync(ctx,state);
        if (!s.plan || fresh.revision !== s.revision) return recover("路线有更新");
      }
      data = fresh;
      show(focusId || data.items[0]?.id);
    } catch (e) { if (active()) recover(e.message); }
  }
  function recover(msg) {
    panel.innerHTML = `<p role="status">${esc(msg)}</p><button class="readGo">重新查看</button>`;
    panel.querySelector("button").onclick = load;
  }
  function show(id) {
    const q = data.items.find(row => row.id === id);
    const done = !!q?.answer, draft = key + ":" + id;
    if (q?.valid) target = q.node;
    if (target && !s.plan.nodes.some(n => n.id === target)) target = "";
    const result = {met:"符合标准",partial:"再补一步",missing:"换个思路",unknown:"还无法判断"};
    panel.innerHTML = `<div class="readFile">${icon("paper",18)}<b>${esc(file.name)}</b></div>
      ${data.items.length ? `<select aria-label="往期练习" id="readList">${options([...data.items.map((x,j) => [x.id, "第 "+(data.items.length-j)+" 题 · "+x.title]),["","换个练习"]],id||"")}</select>` : ""}
      ${q ? `<article><h3>${esc(q.prompt)}</h3><p>${esc(q.standard)}</p></article>` : ""}
      ${q && !q.valid ? "<p>原路线已调整，这道题仅供回看。</p>" : ""}
      ${done ? `<p class="readAnswer">${readingQuote(q.answer,q.answer_quote)}</p>
        <h3>${result[q.result]}${q.helped?" · 用过提示":""}</h3><p>${esc(q.feedback)}</p>
        <details class="readingExcerpt"><summary>查看原文片段（局部，不是全文）</summary>
          <blockquote><strong>原文位置 · ${esc(q.passage.location)}</strong>${readingQuote(q.passage.text,q.quote)}</blockquote>
        </details>
        <p>${esc(q.next_step)}</p>` : q?.valid ? `<textarea aria-label="我的回答" maxlength="2000" placeholder="写下你的判断和依据" rows="4"></textarea>
        <label><input type="checkbox" id="readHelp">用过提示或请人帮忙</label>
        <button class="readGo" id="readSubmit">提交回答</button>` : ""}
      ${!q && s.exercise ? '<button class="readLink" id="readResume">继续原题 '+icon("next",16)+'</button>' : ""}
      ${q && !done && q.valid ? '<button class="readLink" id="readNew">换一道题</button>' :
      `<label>练习目标<select id="readNode">${options([["","让私教选一个目标"],...s.plan.nodes.map(n=>[n.id,n.title])],target)}</select></label>
        <button class="readGo" id="readAsk">${q?"再练一道":"出一道题"}</button>`}`;
    panel.closest(".panel").scrollTop = 0;
    const bind = (selector, event, fn) => panel.querySelector(selector)?.addEventListener(event,fn);
    bind("#readList","change",e=>show(e.target.value));
    bind("#readNode","change",e=>{target=e.target.value;});
    bind("#readResume","click",()=>{closeSheet();openStudySession();});
    bind("#readNew","click",()=>show(""));
    bind("#readAsk","click",()=>send({action:"ask",node:target||s.current||s.plan.nodes[0].id,recommend:!target}));
    if (!q?.valid || done) {
      if (done) sessionStorage.removeItem(draft);
      return;
    }
    const input = panel.querySelector("textarea"), help = panel.querySelector("#readHelp");
    const save = () => sessionStorage.setItem(draft,JSON.stringify([input.value,help.checked]));
    [input.value, help.checked] = JSON.parse(sessionStorage.getItem(draft) || '["",false]');
    input.oninput = help.onchange = save;
    bind("#readSubmit","click",()=>{
      if (!input.value.trim()) return input.focus();
      send({action:"answer",node:q.node,question:q.id,text:input.value,helped:help.checked});
    });
  }
  async function send(body) {
    if (!active() || sessionStorage.getItem(key)) return;
    const request_id = launchId(), revision = data.revision;
    sessionStorage.setItem(key,request_id);
    panel.innerHTML = `<p role="status">${body.question?"正在对照原文…":"正在读资料，准备题目…"}</p>`;
    focusId = body.question;
    try {
      const fresh = await api(path,{...body,revision,request_id,turn,index});
      if (!ctx.current()) return;
      if (s.revision === revision) s.revision = fresh.revision;
      if (sessionStorage.getItem(key) === request_id) sessionStorage.removeItem(key);
      if (!active()) return;
      if (s.revision !== fresh.revision) return load();
      data = fresh;
      show(body.question || request_id);
    } catch(e) {
      if (active()) recover(e.status ? e.message : "连接中断，回答已留在本机");
    }
  }
  await load();
}

async function openReflection(selected) {
  const coaches = account.coaches.filter(c=>c.goal);
  const coach = coaches.find(c=>c.id===selected) || coaches[0];
  if (!coach) return;
  const owner = token, v = view;
  closeSheet();
  sheet("阶段回看", '<div class="readingPage"><div id="reflectBody">正在翻阅记录…</div></div>');
  const root = $("#reflectBody");
  const current = () => root.isConnected && owner===token && v===view;
  try {
    const report = await api("coaches/"+coach.id+"/reflection");
    if (!current()) return;
    const {recent,proof,gap,reading,next_step,recheck} = report;
    const line = (label,title,turn) => `<button class="readLine" data-turn="${esc(turn)}"><span><b>${esc(label)}</b>${esc(title)}</span>${icon("next",18)}</button>`;
    root.innerHTML = `<select aria-label="选择私教">${coaches.map(c=>`<option value="${esc(c.id)}" ${coach.id===c.id?"selected":""}>${esc(c.name)} · ${esc(c.goal)}</option>`).join("")}</select>
      ${report.stage ? `<h3>${esc(report.stage)}</h3>` : ""}
      ${proof.map(x=>line(x.review?"复验通过":"独立完成",x.title,x.source)).join("")}
      ${recent && !proof.some(x=>x.source===recent.source) ? line(recent.rehearsal?(recent.outcome==="assisted"?"原题重练 · 用过提示":"原题重练"):recent.outcome==="assisted"?"借助提示":"最近练习",recent.title,recent.source):""}
      ${gap?line("待补强",gap.title,gap.source):""}
      ${recheck.length?`<p>待复验 · ${esc(recheck.join("、"))}</p>`:""}
      ${reading?`<button class="readLine" id="reflectReading"><span><b>资料小测${reading.helped?" · 用过提示":""}</b>${esc(reading.prompt)}</span>${icon("next",18)}</button>`:""}
      ${!proof.length&&!recent&&!reading&&!recheck.length?"<p>还没有作答记录</p>":""}
      ${next_step?`<article><h3>${esc(next_step.reason)} · ${esc(next_step.title)}</h3><p>${esc(next_step.task)}</p></article><button class="readGo">${next_step.launch.kind==="warmup"?"开始热身":"继续练习"}</button>`:""}`;
    root.querySelector("select").onchange = e=>openReflection(e.target.value);
    root.querySelectorAll("[data-turn]").forEach(b=>b.onclick=()=>openEvidence(coach.id,b.dataset.turn,()=>openReflection(coach.id)));
    root.querySelector("#reflectReading")?.addEventListener("click",async()=>{
      try {
        await enter(coach.id);
        if (token===owner && cid===coach.id && view===v+1) readPractice(historyIndex(reading.turn),reading.index,reading.id);
      } catch(e) { if (current()) toast(e.message); }
    });
    root.querySelector(".readGo")?.addEventListener("click",()=>{
      closeSheet();
      openServerLaunch(next_step,{onBack:growth});
    });
  } catch(e) { if (current()) root.textContent=e.message; }
}
