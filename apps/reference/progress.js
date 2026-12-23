function dayPlan() {
  if (!account.coaches.some((c) => c.goal)) return "";
  return `<h2>今天</h2><section class="schedule">
 <div class="durationList">${[5, 10, 20, 30].map((n) => `<button onclick="loadAgenda(${n})" data-budget="${n}">${n} 分钟</button>`).join("")}</div>
 <div id="agenda" aria-live="polite"></div></section>`;
}
async function loadAgenda(minutes) {
  const box = $("#agenda");
  if (!box) return;
  if (![5, 10, 20, 30].includes(minutes)) minutes = 10;
  localStorage.setItem("daily:" + account.name, minutes);
  box.dataset.active = minutes;
  box.parentElement
    .querySelectorAll("[data-budget]")
    .forEach((b) =>
      b.setAttribute("aria-pressed", Number(b.dataset.budget) === minutes),
    );
  box.textContent = "正在安排…";
  try {
    const items = await api("today?minutes=" + minutes);
    if (box.dataset.active !== String(minutes) || !box.isConnected) return;
    box.innerHTML =
      items
        .map(
          (t, i) =>
            `<button class="agendaItem">${portraitOf(
              account.coaches.find((c) => c.id === t.coach),
              44,
            )}<span><b>${esc(t.title)}</b><small>${esc(t.name)} · ${t.minutes} 分钟</small>${t.title === t.task ? "" : `<span>${esc(t.task)}</span>`}</span>${icon("next", 16)}</button>`,
        )
        .join("") ||
      `<button class="choice" onclick="chooseDeck()">${sticker(2, 40)}挑一组卡片复习</button>`;
    box.querySelectorAll(".agendaItem").forEach(
      (b, i) =>
        (b.onclick = async () => {
          const item = items[i];
          await enter(item.coach);
          if (
            cid !== item.coach ||
            s.revision !== item.revision ||
            !node(item.node)
          )
            return toast("路线已更新，请重新查看");
          if (s.exercise) return exercise();
          if (item.targeted)
            return act(
              "talk",
              `这次只练「${item.focus}」，给我一道五分钟以内的短题。`,
              item.review ? item.node : null,
            );
          if (item.review)
            return act(
              "talk",
              `请用一个新情境带我复习「${item.title}」，控制在${item.minutes}分钟。`,
              item.node,
            );
          if (item.warmup) {
            seedDraft(
              "我只有" +
                minutes +
                "分钟，围绕「" +
                item.title +
                "」给我一个短热身。",
            );
            return;
          }
          nodeLesson(item.node);
        }),
    );
  } catch {
    if (box.dataset.active === String(minutes))
      box.innerHTML = `<button class="lite" onclick="loadAgenda(${minutes})">重新安排</button>`;
  }
}
function pairs() {
  const groups = new Map();
  for (const e of events) {
    if (!e.node || !e.scope || !e.outcome) continue;
    const key = e.coach + ":" + e.node + ":" + e.scope;
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(e);
  }
  return [...groups.values()].filter((g) => g.length > 1);
}
function pairSection() {
  const list = pairs();
  if (!list.length) return "";
  return `<h2>前后对照</h2>${list
    .slice(0, 3)
    .map(
      ([e, ...prior], i) =>
        `<button class="trialLine compareLine" onclick="compareAttempts(${i})">${sticker(3, 47)}<span><b>${esc(e.title)}</b><small>${esc(account.coaches.find((c) => c.id === e.coach)?.name || "")} · ${prior.length + 1} 次作答</small></span>${icon("next", 17)}</button>`,
    )
    .join("")}`;
}
async function compareAttempts(i) {
  const list = pairs()[i],
    key = list[0].coach,
    v = ++view;
  const data = await api("coaches/" + key);
  if (v !== view) return;
  cid = key;
  s = data;
  const indexes = list.map((e) =>
    s.history.findIndex(
      (r) => r.id === e.turn && r.node === e.node && r.scope === e.scope,
    ),
  );
  if (indexes.includes(-1)) {
    await growth();
    return toast("记录已更新");
  }
  function panel(n, label) {
    const j = indexes[n],
      r = s.history[j];
    return `<article><div class="line"><b>${label}</b><em class="${r.outcome}">${verdict[r.outcome]}</em></div>
 <details><summary>${esc(r.exercise.title)}</summary>${esc(r.exercise.prompt)}</details>
 <p>${esc(r.user)}</p>
 ${(r.materials || (r.media ? [r.media] : [])).map((f, x) => `<button class="file" onclick="original(${j},${x})">${icon("paper", 16)}${esc(f.name)}</button>`).join("")}
 ${r.exercise.path?.length ? historyButton(j) : ""}${markList(r)}<div class="feedback">${esc(r.reply)}</div>
 <button class="revisit" onclick="visitTurn(${j})">查看原对话 ${icon("next", 14)}</button></article>`;
  }
  page(
    head("前后对照", "growth()") +
      `<main class="comparisons"><h2>${esc(s.name)}</h2><div id="twoAttempts"></div>${
        list.length > 2
          ? `<label>选一次对照<select id="oldTurn">${list
              .slice(1)
              .map(
                (e, j) =>
                  `<option value="${j + 1}">第 ${list.length - j - 1} 次 · ${esc(e.title.slice(0, 20))}</option>`,
              )
              .reverse()
              .join("")}</select></label>`
          : ""
      }</main>`,
  );
  function update(n) {
    $("#twoAttempts").innerHTML =
      panel(
        n,
        n === list.length - 1 ? "首次作答" : "第 " + (list.length - n) + " 次",
      ) + panel(0, "最近作答");
  }
  update(list.length - 1);
  if ($("#oldTurn"))
    $("#oldTurn").onchange = (e) => update(Number(e.target.value));
}
function milestones() {
  const days = new Set(
    events.filter((e) => e.at).map((e) => dayKey(new Date(e.at * 1000))),
  ).size;
  const improved = pairs().filter((group) =>
    group.some(
      (e, i) =>
        e.outcome === "pass" &&
        group.slice(i + 1).some((x) => x.outcome !== "pass"),
    ),
  ).length;
  const count = events.filter((e) => e.work).length;
  return `<section class="milestones">${[
    [7, days, "首次启程", 1],
    [4, improved, "突破难关", 1],
    [3, count, "作品成册", 3],
  ]
    .map(
      ([i, n, label, goal], j) =>
        `<button class="${n >= goal ? "earned" : ""}" onclick="showBadge(${j},${n},${goal})">${sticker(i, 56)}<small>${label}</small></button>`,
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
