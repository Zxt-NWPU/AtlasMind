function reviewEntries(row) {
  if (!row.kit) return "";
  const { cards, sessions } = row.kit;
  function entry(type, glyph, label) {
    return `<button class="file reviewEntry" data-record="${esc(row.id)}" onclick="reviewPreview(this.dataset.record,'${type}')">${icon(glyph)}<span>${label}</span>${icon("next",18)}</button>`;
  }
  return (cards ? entry("cards","book",cards.length+" 张复习卡") : "") +
    (sessions ? entry("sessions","calendar",sessions.length+" 次复习日程") : "");
}

async function reviewPreview(id, type) {
  const coach = cid, owner = token, screen = view;
  let fresh;
  try { fresh = await api("coaches/" + encodeURIComponent(coach)); }
  catch (error) { return toast(error.message || "无法刷新复习资料"); }
  if (token !== owner || cid !== coach || view !== screen) return;
  const row = fresh.history.find(r => r.id === id);
  // The service omits kits whose evidence is no longer current.
  s = fresh;
  const items = row?.kit?.[type];
  if (!items) return toast("请重新打开这条消息");
  const cards = type === "cards", session = owner, revision = s.revision;
  const clock = new Intl.DateTimeFormat("zh-CN", {
    timeZone: "Asia/Shanghai", month: "numeric", day: "numeric",
    weekday: "short", hour: "2-digit", minute: "2-digit", hourCycle: "h23",
  });
  let order = items.map((_, i) => i);
  const actions = cards
    ? '<button data-save="txt">导出文本</button><button data-save="anki">Anki 牌组</button>'
    : (window.AtlasDevice?.editReview ? '<button data-save="event">打开日历</button>' : '') +
      '<button data-save="calendar">保存日历文件</button>';
  closeSheet();
  const rowMarkup = i => {
    const item = items[i], expired = !cards && item.start * 1000 <= Date.now();
    const body = cards
      ? `<details><summary>${esc(item.front)}${icon("next",18)}</summary><p>${esc(item.back)}</p></details>`
      : `<label for="pick${i}"><time>${clock.format(item.start * 1000)} · ${expired ? "已过期" : (item.end-item.start)/60+" 分钟"}</time>${esc(item.title)}</label>`;
    return `<div class="reviewPick"><label><input type="checkbox" id="pick${i}" value="${i}" aria-label="选择第 ${i+1} 项" ${expired ? "disabled" : "checked"}></label>${body}</div>`;
  };
  sheet(cards ? "复习卡" : "复习日程 · 北京时间",
    `<div class="reviewBar">
      <button class="reviewAll" role="checkbox" aria-label="全选" aria-checked="false"><i>${icon("ok",17)}${icon("minus",17)}</i>全选</button>
      ${cards ? `<button type="button" class="reviewShuffle">${icon("refresh",17)}重新洗牌</button>` : ""}
    </div><div class="reviewList">${order.map(rowMarkup).join("")}</div><div class="reviewActions">${actions}</div>`);
  const panel = $(".sheet .panel");
  const buttons = panel.querySelectorAll("[data-save]");
  const selected = () => Array.from(panel.querySelectorAll("input:checked"), el => Number(el.value));
  const active = () => panel.isConnected && session === token && coach === cid && screen === view;
  let busy = false;
  const all=panel.querySelector(".reviewAll"), shuffle=panel.querySelector(".reviewShuffle");
  const valid=()=>[...panel.querySelectorAll(".reviewPick input:not([data-expired])")];
  all.onclick=()=>{
    if (busy) return;
    const checked=all.getAttribute("aria-checked")!=="true";
    valid().forEach(el=>el.checked=checked);
    update();
  };
  function update() {
    const count = selected().length;
    const size=valid().length;
    all.disabled=busy || !size;
    all.setAttribute("aria-checked",count===0?"false":count===size?"true":"mixed");
    if (shuffle) shuffle.disabled=busy || items.length<2;
    buttons.forEach(b => b.disabled = busy || !count);
    if (buttons[0].dataset.save === "event") buttons[0].hidden = count !== 1;
    const main = buttons[buttons.length-1];
    main.textContent = (cards ? "Anki 牌组" : "日历文件") + (count ? " ("+count+")" : "");
    panel.querySelectorAll("input:not([data-expired])").forEach(el => el.disabled = busy);
  }
  panel.querySelectorAll("input:disabled").forEach(el => el.dataset.expired = "1");
  panel.addEventListener("change", update);
  panel.querySelector(".reviewShuffle")?.addEventListener("click", () => {
    const rows=[...panel.querySelectorAll(".reviewPick")];
    const positions = new Map(rows.map(row=>[Number(row.querySelector("input").value),{row,y:row.getBoundingClientRect().top}]));
    const previous=order.slice();
    for (let i = order.length - 1; i > 0; i--) {
      const j = crypto.getRandomValues(new Uint32Array(1))[0] % (i + 1);
      [order[i], order[j]] = [order[j], order[i]];
    }
    const list = panel.querySelector(".reviewList");
    if (order.every((n,i)=>n===previous[i])) order.push(order.shift());
    order.forEach(i=>list.append(positions.get(i).row));
    if(!matchMedia("(prefers-reduced-motion: reduce)").matches){
      for(const {row,y} of positions.values()){
        const dy=y-row.getBoundingClientRect().top;
        if(dy)row.animate([{translate:"0 "+dy+"px"},{translate:"0 0"}],{duration:460,easing:"cubic-bezier(.22,.82,.22,1)"});
      }
    }
    update();
  });
  update();
  buttons.forEach(button => button.onclick = async () => {
    if (busy || !active()) return;
    const kind = button.dataset.save;
    const payload = { kind, revision, selected: selected() };
    busy = true;
    update();
    try {
      const blob = await api("coaches/"+coach+"/history/"+encodeURIComponent(id)+"/export", payload, true);
      if (!active()) return;
      if (kind === "event") {
        const event = JSON.parse(await blob.text());
        if (active()) window.AtlasDevice.editReview(event.title, event.start*1000, event.end*1000);
        return;
      }
      const ext = {anki:"apkg",txt:"txt",calendar:"ics"}[kind];
      const filename = cards
        ? (kind === "anki" ? "复习卡.apkg" : "复习卡.txt")
        : "复习日程.ics";
      if (window.AtlasDevice?.saveReviewNamed || window.AtlasDevice?.saveReview) {
        const bytes = new Uint8Array(await blob.arrayBuffer());
        let raw = "";
        for (const byte of bytes) raw += String.fromCharCode(byte);
        if (active()) {
          if (typeof window.AtlasDevice.saveReviewNamed === "function")
            window.AtlasDevice.saveReviewNamed(ext, btoa(raw), filename);
          else window.AtlasDevice.saveReview(ext, btoa(raw));
        }
      } else download(blob, filename);
    } catch (error) {
      if (active()) toast(error.message);
    } finally {
      busy = false;
      if (active()) update();
    }
  });
}
