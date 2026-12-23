// Hands-on previews are independent of assessment. Only the learner can send a draft.
const workshops = {
  uke: [1, "换弦跟练", () => beatLab(true)],
  pitch: [0, "一分钟答辩", () => pitchPractice(false)],
  speak: [8, "英语接话", () => pitchPractice(true)],
  data: [5, "数据找错", () => chartPractice(true)],
  paper: [3, "读图盲测", () => chartPractice(false)],
  lens: [6, "构图对照", photoPair],
};
function workshopLink(key) {
  const item = workshops[key];
  if (!item) return "";
  return `<button class="workLink" onclick="openWorkshop('${key}')">${sticker(item[0], 46)}<b>${item[1]}</b>${icon("next", 17)}</button>`;
}
function openWorkshop(key) {
  closeSheet();
  workshops[key][2]();
}
function pitchPractice(english) {
  const seconds = english ? 30 : 60;
  const cards = english
    ? [
        [
          "咖啡店",
          "We’ve run out of oat milk. Would you like something else?",
          "换一种牛奶，确认新价格。",
        ],
        [
          "换乘",
          "The next train is delayed by an hour. Where are you headed?",
          "说清目的地，问还有哪条路线。",
        ],
        [
          "小组讨论",
          "You mentioned a problem with the schedule. Could you tell us more?",
          "举一个冲突，提出新时间。",
        ],
        [
          "商店",
          "Would you like an exchange or a refund?",
          "说明问题，确认退款方式。",
        ],
      ]
    : [
        [
          "真实需求",
          "如果不用你的产品，用户原来怎么解决？",
          "说一个真实场景，交代原有做法和卡点。",
        ],
        [
          "实验设计",
          "你怎么证明改进来自产品本身？",
          "讲清对照条件，再说一个还没排除的因素。",
        ],
        [
          "现场演示",
          "如果只能演示一个动作，你会展示哪一步？",
          "先描述用户要完成什么，再说明怎样看出任务完成了。",
        ],
        [
          "失效场景",
          "产品遇到什么情况会判断错误？",
          "举一个具体失败例子，说明怎样让用户发现并纠正。",
        ],
      ];
  sheet(
    english ? "英语接话" : "一分钟答辩",
    `<section class="talkLab"><div class="cue"></div><div class="dial"><b></b></div><div class="nodeActions"><button class="lite" id="newCue">换一题</button><button class="primary" id="startCue">开始计时</button></div><details><summary>给我一点提示</summary><p></p></details>${$("#text") ? '<button class="choice" id="draftCue">带到对话里练</button>' : ""}</section>`,
  );
  const panel = $(".talkLab"),
    button = $("#startCue"),
    dial = panel.querySelector(".dial");
  let index = 0,
    interval,
    until,
    left = seconds;
  function paint() {
    const value = Math.ceil(left);
    dial.querySelector("b").textContent =
      (value >= 60 ? "1" : "0") + ":" + String(value % 60).padStart(2, "0");
    dial.style.setProperty("--fill", (100 * left) / seconds + "%");
  }
  function stop() {
    clearInterval(interval);
    until = 0;
  }
  function load() {
    stop();
    const [title, cue, tip] = cards[index];
    panel.querySelector(".cue").innerHTML =
      `<span>${title}</span><h3>${cue}</h3>`;
    panel.querySelector("details").open = false;
    panel.querySelector("details p").textContent = tip;
    button.textContent = "开始计时";
    left = seconds;
    paint();
  }
  function tick() {
    left = Math.max(0, (until - Date.now()) / 1000);
    paint();
    if (!left) {
      stop();
      button.textContent = "再练一次";
      toast("时间到");
    }
  }
  $("#newCue").onclick = () => {
    index = (index + 1) % cards.length;
    load();
  };
  button.onclick = () => {
    if (until) {
      tick();
      stop();
      if (left) button.textContent = "继续";
      return;
    }
    if (left <= 0) left = seconds;
    button.textContent = "暂停";
    until = Date.now() + left * 1000;
    interval = setInterval(tick, 150);
    paint();
  };
  if ($("#draftCue"))
    $("#draftCue").onclick = () => {
      closeSheet();
      chat();
      seedDraft(
        "请围绕这个问题和我做一轮情境对练，等我回答再追问。\n" +
          cards[index][1],
      );
    };
  whenClosed(panel, stop);
  load();
}
function chartPractice(data) {
  sheet(data ? "数据找错" : "读图盲测", `<section class="chartLab"></section>`);
  const box = $(".chartLab");
  let round = 0;
  function render() {
    const sample = round % 3;
    const [a, b, c, d] = data
      ? [
          [6, 4, 9, 8],
          [8, 3, 11, 5],
          [4, 6, 9, 7],
        ][sample]
      : [
          [4, 6, 9, 8],
          [3, 4, 10, 7],
          [5, 8, 11, 10],
        ][sample];
    const series = data ? ["新客", "老客"] : ["甲组", "乙组"];
    const unit = data ? "单" : "题";
    const titles = data ? ["上周", "本周"] : ["第 1 周", "第 4 周"];
    const axis = data ? "完成订单量（单）" : "人均答对题数（题）";
    const x = [68, 106, 206, 244];
    const bars = [a, b, c, d]
      .map(
        (v, i) =>
          `<g><rect x="${x[i]}" width="30" y="${160 - v * 11}" height="${v * 11}" rx="5" fill="${i % 2 ? "#fa9b51" : "#3874ef"}"/><text x="${x[i] + 15}" y="${152 - v * 11}">${v}</text></g>`,
      )
      .join("");
    const figure = `<figure><figcaption>${axis}</figcaption><div class="legends"><span>${series[0]}</span><span>${series[1]}</span></div>
 <svg viewBox="0 0 304 190" role="img" aria-label="${titles[0]}${series[0]}${a}${unit}，${series[1]}${b}${unit}。${titles[1]}${series[0]}${c}${unit}，${series[1]}${d}${unit}。">
 ${[0, 4, 8, 12].map((y) => `<text x="15" y="${164 - y * 11}">${y}</text><path stroke="#dbe6f7" d="M30 ${160 - y * 11}H298"/>`).join("")}
 ${bars}<text x="102" y="181">${titles[0]}</text><text x="240" y="181">${titles[1]}</text></svg></figure>`;
    const choices = data
      ? [
          ["两类订单总量增加 " + (c + d - a - b) + " 单", true],
          ["新客增加了 " + (c - a) + " 单", true],
          ["订单增加全是新客带来的", false],
        ]
      : [
          ["第 4 周甲组比乙组多答对 " + (c - d) + " 题", true],
          ["只要用甲组的练法就一定进步", false],
          ["第 4 周乙组平均答对 " + (d + 1) + " 题", false],
        ];
    const j = (round + 1) % 3;
    choices.push(...choices.splice(0, j));
    const right = choices.findIndex(([, truth]) => truth !== data);
    const reason = data
      ? `老客也增加了 ${d - b} 单。新客多 ${c - a} 单，合计多 ${c + d - a - b} 单。`
      : `第 4 周，甲组 ${c} 题，乙组 ${d} 题。两组起点不同，仅凭这张图不能把变化归因于练法。`;
    box.innerHTML =
      figure +
      `<h3>${data ? "哪一句和数据对不上？" : "哪一句能从图上读出来？"}</h3>
 <div class="tryQuiz">${choices.map(([answer]) => `<button class="choice">${answer}</button>`).join("")}</div><div class="chartReply" aria-live="polite"></div>`;
    const buttons = box.querySelectorAll(".choice");
    buttons.forEach(
      (btn, i) =>
        (btn.onclick = () => {
          buttons.forEach((el, k) => {
            el.disabled = true;
            el.classList.add(
              k === right ? "correct" : k === i ? "miss" : "other",
            );
          });
          box.querySelector(".chartReply").innerHTML =
            `<p>${reason}</p><div class="nodeActions"><button class="lite" id="moreChart">再来一张</button>${$("#text") ? '<button class="primary" id="discussChart">请私教追问</button>' : ""}</div>`;
          if ($("#discussChart"))
            $("#discussChart").onclick = () => {
              const description = box
                .querySelector("svg")
                .getAttribute("aria-label");
              closeSheet();
              chat();
              seedDraft(
                `读图练习：${axis}，${description}题目是“${data ? "哪一句和数据对不上" : "哪一句能从图上读出来"}？”我选了“${choices[i][0]}”。请换一个角度追问我。`,
              );
            };
          $("#moreChart").onclick = () => {
            round++;
            render();
            box.closest(".panel").scrollTop = 0;
          };
          box.querySelector(".chartReply").scrollIntoView({ block: "nearest" });
        }),
    );
  }
  render();
}
function photoPair() {
  const canSend = !!$("#text") && cfg.inputs.includes("image");
  sheet(
    "构图对照",
    `<section class="photoPair">
 <div class="pairFrame"><img alt="构图预览" src="/workshop.webp"><div class="lines"></div></div>
 <div class="durationList"><button id="gridMode" aria-pressed="true">三分线</button><button id="centerMode" aria-pressed="false">中心线</button><button id="noGrid" aria-pressed="false">原图</button></div>
 <div class="pairFiles">${[0, 1].map((i) => `<div><button class="slot">${icon("photo", 20)}看第 ${i + 1} 张</button><label>选第 ${i + 1} 张<input type="file" hidden accept=".jpg,.jpeg,.png,.webp"></label></div>`).join("")}</div>
 <p>固定焦段，左右移动半步再拍。切换两张照片，看看主体边缘少了什么干扰。</p>
 ${canSend ? '<button class="primary" id="addPair" disabled>附到对话草稿</button>' : ""}
 </section>`,
  );
  const panel = $(".photoPair"),
    preview = panel.querySelector("img"),
    files = [],
    urls = [];
  const slots = panel.querySelectorAll(".slot");
  const modes = panel.querySelectorAll(".durationList button");
  modes.forEach(
    (btn, i) =>
      (btn.onclick = () => {
        panel.querySelector(".lines").className = [
          "lines",
          "lines center",
          "lines none",
        ][i];
        modes.forEach((b, k) => b.setAttribute("aria-pressed", k === i));
      }),
  );
  function show(i) {
    if (!urls[i]) return;
    preview.src = urls[i];
    slots.forEach((b, k) => b.setAttribute("aria-pressed", i === k));
  }
  panel.querySelectorAll("input").forEach((el, i) => {
    slots[i].disabled = true;
    slots[i].onclick = () => show(i);
    el.onchange = async () => {
      const f = el.files[0];
      if (!f) return;
      if (!/\.(png|jpe?g|webp)$/i.test(f.name) || !f.size || f.size > 8388608)
        return toast("请选择 8 MB 以内的照片");
      const url = URL.createObjectURL(f);
      const image = new Image();
      image.src = url;
      try {
        await image.decode();
      } catch {
        URL.revokeObjectURL(url);
        toast("无法显示这张照片");
        return;
      }
      if (!panel.isConnected || el.files[0] !== f) {
        URL.revokeObjectURL(url);
        return;
      }
      if (urls[i]) URL.revokeObjectURL(urls[i]);
      urls[i] = url;
      files[i] = f;
      slots[i].disabled = false;
      slots[i].innerHTML = `<img src="${url}" alt="第 ${i + 1} 张">`;
      el.parentElement.firstChild.textContent = `换第 ${i + 1} 张`;
      show(i);
      if (canSend) $("#addPair").disabled = !files[0] || !files[1];
    };
  });
  if (canSend)
    $("#addPair").onclick = () => {
      const before = basket().length;
      attach(files);
      if (basket().length === before + 2) {
        closeSheet();
        seedDraft(
          "我移动机位拍了两张照片。请对照主体边缘和背景，给我一个下次可以试的动作。",
        );
      }
    };
  whenClosed(panel, () => urls.forEach((url) => URL.revokeObjectURL(url)));
}
