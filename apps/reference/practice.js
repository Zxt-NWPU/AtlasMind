function markList(r) {
  if (!r.marks?.length) return "";
  return `<div class="rubric">${r.marks.map((m) => `<div><b class="${m.result}">${{ met: "达标", partial: "再完善", missing: "待补充" }[m.result]}</b>${esc(m.title)}<p>${esc(m.reason)}</p></div>`).join("")}</div>`;
}
function lessonSteps(l) {
  return `<div class="lessonSteps"><p>${esc(l.objective)}</p>
 <h3>这样练</h3><ol>${l.steps.map((line) => `<li>${esc(line)}</li>`).join("")}</ol>
 ${l.example ? `<blockquote><b>示范</b>${esc(l.example)}</blockquote>` : ""}
 <h3>达标标准</h3>${l.criteria.map((line) => `<div class="criterion">${icon("ok", 17)}${esc(line)}</div>`).join("")}
 ${l.pitfall ? `<div class="pitfall">${icon("lamp", 19)}<span>${esc(l.pitfall)}</span></div>` : ""}</div>`;
}
function nodeLesson(id) {
  const n = node(id),
    l = n.lesson;
  const focus = s.current === id,
    done = s.done.includes(id);
  const missing = n.requires.filter((k) => !s.done.includes(k));
  const before = missing.length ? missing : n.requires;
  const history = s.history
    .map((r, i) => ({ ...r, i }))
    .filter((r) => r.node === id || r.focus === id)
    .reverse();
  const main = focus
    ? "开始练习"
    : done
      ? "换题复习"
      : missing.length
        ? "先练前置任务"
        : "问私教";
  closeSheet();
  sheet(
    esc(n.title),
    `<div class="lessonPane"><div class="lessonMeta">${icon("map", 16)} 第 ${s.route.indexOf(id) + 1} 步 · ${statusOf(id)} ${l ? "· " + l.minutes + " 分钟" : ""}</div>
 ${before.length ? `<div class="reqLine">先修 ${before.map((k) => `<button onclick="nodeLesson('${k}')">${esc(node(k).title)}</button>`).join("")}</div>` : ""}
 ${s.guide === "uke" && id === "uke_2" && /\bC\b/.test(n.title) && /\bAm\b/.test(n.title) ? `<button class="chordLink" onclick="closeSheet();beatLab(true)">${sticker(1, 43)}C 和 Am 换弦跟练 ${icon("next", 16)}</button>` : ""}
 ${s.guide && s.guide !== "uke" ? workshopLink(s.guide) : ""}
 ${l ? lessonSteps(l) : `<p>${esc(s.plan.goal)}</p><button class="choice" onclick="enrichNode('${id}',this)">${icon("spark", 20)}请私教补全练法</button>`}
 ${nodeMaterials(id, history)}
 ${history.length ? `<details class="nodePast"><summary>练习与对话 · ${history.length}</summary>${history.map((r) => `<button onclick="visitTurn(${r.i})"><b>${esc(r.exercise?.title || r.user.slice(0, 50) || "学习记录")}${(r.node || r.focus) && r.scope !== s.scopes?.[id] ? " · 旧版" : ""}</b><span>${esc(r.reply.slice(0, 100))}</span></button>`).join("")}</details>` : ""}
 ${s.pending ? "" : `<div class="nodeActions"><button class="lite" onclick="lab()">训练室</button><button class="primary" onclick="workNode('${id}')">${main}</button></div>`}</div>`,
  );
}
async function enrichNode(id, b) {
  if (busy) return;
  const v = view,
    old = cid;
  busy = true;
  b.disabled = true;
  b.textContent = "正在准备练习…";
  try {
    const data = await api("coaches/" + old + "/lesson", {
      node: id,
      revision: s.revision,
    });
    if (v !== view || cid !== old) return;
    s = data;
    if (b.isConnected) {
      if ($(".atlasMap")) mapView(id);
      nodeLesson(id);
    }
  } finally {
    busy = false;
    b.disabled = false;
    b.textContent = "请私教补全练法";
  }
}
function visitTurn(i) {
  closeSheet();
  chat();
  const target = $("main").querySelectorAll(".response")[i];
  if (target) {
    target.scrollIntoView({ block: "center" });
    target.classList.add("litReply");
  }
}
async function workNode(id) {
  const n = node(id);
  const missing = n.requires.find((k) => !s.done.includes(k));
  if (missing) return nodeLesson(missing);
  closeSheet();
  chat();
  if (s.exercise) {
    if (s.exercise.node === id) exercise();
    else toast("请先完成手上的练习");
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
 <div class="nodeActions"><button class="lite" id="resetClock">重置</button><button class="primary" id="startClock">开始计时</button></div></div>`,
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
      btn.textContent = "再练一次";
      toast("本轮计时结束");
    }
  }
  function reset() {
    clearInterval(interval);
    until = 0;
    remaining = mins * 60000;
    btn.textContent = "开始计时";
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
      btn.textContent = "继续";
      draw();
      return;
    }
    if (remaining <= 0) reset();
    until = Date.now() + remaining;
    btn.textContent = "暂停";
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
 <small>${caption}</small></article>`;
}
function beatLab(chords = false) {
  sheet(
    chords ? "换弦跟练" : "节拍器",
    `<div class="clockLab beatLab">${chords ? `<div class="chordCards">${chordChart("C", [0, 0, 0, 3], "A 弦 3 品")}${chordChart("Am", [2, 0, 0, 0], "G 弦 2 品")}</div><h3 id="measure">预备四拍，交替八小节</h3>` : sticker(1, 77)}
 <strong><span id="speed">60</span> <small>BPM</small></strong>
 <div class="beatDots"></div>
 <div class="bpmRow"><button aria-label="减速">−</button><input aria-label="节拍速度" type="range" min="35" max="200" value="60"><button aria-label="加速">＋</button></div>
 <div class="durationList">${chords ? [45, 60, 75].map((v) => `<button data-bpm="${v}">${v} BPM</button>`).join("") : [2, 3, 4, 6].map((n) => `<button data-beats="${n}">${n} 拍</button>`).join("")}</div>
 <button id="playBeat" class="primary">开始跟拍</button></div>`,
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
    play = $("#playBeat");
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
            play.textContent = "再练一次";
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
          [...dots.children].forEach((d, i) =>
            d.classList.toggle("pulse", i === position),
          );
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
    context?.close();
    context = null;
    sequence = 0;
    if (chords) {
      measure(-1);
      panel.querySelector("#measure").textContent = "预备四拍，交替八小节";
    }
    play.textContent = "开始跟拍";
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
      play.textContent = "停止跟拍";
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
function chooseDeck() {
  const options = account.coaches
    .filter((c) => c.goal && c.id !== cid)
    .map((c) => ({ key: c.id, label: c.goal }));
  if (s?.plan && cid) options.unshift({ key: cid, label: s.plan.goal });
  sheet(
    "翻卡复习",
    options
      .map(
        (c) =>
          `<button class="choice" onclick="deck('${c.key}')">${icon("book", 20)}${esc(c.label)}</button>`,
      )
      .join("") +
      `<h3>体验卡组</h3>${guides
        .slice(0, 3)
        .map(
          (g) =>
            `<button class="choice" onclick="deck(null,'${g.id}')">${av(g.avatar, 32)}${g.topic}</button>`,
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
  if (!cards.length) return toast("这条路线还没有练习详情，请先在地图里补全");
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
  const n = events.filter((e) => e.outcome === "pass").length;
  return `<button class="growthHighlight" onclick="${n ? "achievements('growth')" : "lab()"}">${sticker(n ? 4 : 8, 58)}<span><b>${n ? "通过 " + n + " 次挑战" : "去训练室热身"}</b><small>${n ? "查看历次作品与反馈" : "专注计时、节拍器、翻卡练习"}</small></span>${icon("next", 17)}</button>`;
}
function nodeMaterials(id, history) {
  const scope = s.scopes?.[id],
    note = s.notes?.[scope];
  const refs = new Map();
  for (const row of history) {
    if (!scope || scope !== row.scope) continue;
    row.sources?.forEach((x, k) => {
      if (!refs.has(x.url)) refs.set(x.url, { title: x.title, i: row.i, k });
    });
  }
  return `<div class="studyKit">
 ${note ? `<button class="myNote" onclick="editNote('${id}')"><b>${icon("pen", 16)}我的笔记</b><span>${esc(note.text)}</span></button>` : ""}
 ${refs.size ? `<details class="nodePast"><summary>学习资料 · ${refs.size}</summary>${[...refs.values()].map((x) => `<button onclick="closeSheet();sources(${x.i},${x.k})">${esc(x.title)}</button>`).join("")}</details>` : ""}
 <div class="studyTools">
 ${!note ? `<button onclick="editNote('${id}')">${icon("pen", 16)}写笔记</button>` : ""}
 ${!s.pending && online ? `<button onclick="findMaterials('${id}')">${icon("globe", 16)}找学习资料</button>` : ""}</div></div>`;
}
function findMaterials(id) {
  closeSheet();
  chat();
  act(
    "talk",
    "请为「" + node(id).title + "」联网找两份可靠的学习资料，并给出具体练法。",
    null,
    id,
  );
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
  try {
    const result = await api("coaches/" + old + "/note", {
      ...data,
      revision: s.revision,
    });
    if (v !== view || old !== cid) return;
    s = result;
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
    head("逐题挑战", "chat()") +
      `<main class="casePage">
 <section class="caseScene"><div>${portraitOf(s, 50)}<span><small>${esc(s.name)}</small><b>${esc(x.title)}</b></span></div>
 <p>${esc(x.prompt)}</p></section>
 <div class="caseProgress">${x.items.map((_, j) => `<i class="${j < i ? "past" : j === i ? "now" : ""}"></i>`).join("")}</div>
 <article class="caseCard"><div class="caseNumber">第 ${i + 1} 问 · 共 ${count} 问</div><h2>${esc(x.items[i])}</h2>
 <p>${icon("target", 16)}${esc(x.criteria[i])}</p>
 <textarea id="answer" aria-label="本轮回答" maxlength="1200" rows="5" placeholder="你会怎样回答？">${esc(attempt.responses[i])}</textarea>
 </article>
 <div class="nodeActions">
 ${i ? `<button id="backRound" class="lite">上一问</button>` : ""}
 <button id="nextRound" class="primary">${i === count - 1 ? "提交全部回答" : "揭开下一问"}</button></div>
 <div id="attached"></div>
 <label class="caseHelp"><input id="helped" type="checkbox" ${attempt.helped ? "checked" : ""}>我借助了提示</label>
 <button class="quiet" onclick="act('${x.review ? "end_review" : "skip"}')">${x.review ? "结束复习" : "暂时跳过"}</button></main>`,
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
