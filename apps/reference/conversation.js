// A single, live shortcut to the real current node. Browsing does not change it.
function lessonBookmark() {
  if (!s.plan || !s.route.length) return "";
  const title = esc(node()?.title || "阶段完成");
  const done = s.done.length, count = s.route.length;
  return `<button class="stage lessonBookmark" type="button" onclick="openCurrentMap()"
    aria-label="知识地图 · ${title}，${done}/${count}">
    <i aria-hidden="true">${icon("map", 20)}</i><span>${title}</span>
    <b>${done} / ${count}</b>${icon("next", 17)}</button>`;
}

function replyContext(r) {
  // Only show work actually performed. Keep timing and older logs in the message menu.
  const count = r.sources?.length || 0;
  const readings = r.readings || [];
  const performed = [...new Set([...(r.steps || []), ...(r.changes || [])])]
    .filter(step => !readings.some(x => step === x.title + " · " + x.value));
  if (!performed.length && !count && !readings.length) return "";
  const label = readings.length ? "查看复算" : count ? count + " 份资料" : r.changes?.length ? "路线调整" : "本次依据";
  return `<details class="replyContext"><summary>${icon(count ? "book" : "list", 17)}
    ${label}${icon("next", 16)}</summary><div>
    ${readings.map(x => `<section class="readingProof"><b>${esc(x.title)}</b>
      ${x.pair ? `<p>上次 ${esc(x.pair.previous_record)}<strong>${esc(x.pair.previous+x.pair.unit)}</strong></p>` : ""}
      <p>${x.pair ? "本次 " : ""}${esc(x.record)}<strong>${esc(x.value)}</strong></p>
      <p>${esc(x.method)}</p><p>${esc(x.boundary)}</p></section>`).join("")}
    ${performed.map(step=>`<p>${esc(step)}</p>`).join("")}
    ${r.approach ? `<p>${esc(r.approach)}</p>` : ""}
    ${count ? `<button type="button" data-ref="${esc(r.id)}" onclick="sources(historyIndex(this.dataset.ref))">查看资料 ${icon("next",17)}</button>` : ""}
  </div></details>`;
}

function practiceNotebook(r) {
  if (r.id !== s.history.at(-1)?.id || !r.lab || s.pending || s.exercise) return "";
  const {kind, title, fields} = r.lab;
  const pictogram = {paper:"bars", pitch:"mic", uke:"music", general:"pen"}[kind];
  if (!pictogram || fields?.length !== 2) return "";
  const entry = "lab:" + JSON.stringify([account.name, cid, r.id]);
  return `<details class="notebook" open data-entry="${esc(entry)}" data-id="${esc(r.id)}">
    <summary>${icon(pictogram, 21)}${esc(title)}${icon("next", 19)}</summary>
    <form>${fields.map((caption, i)=>`<label><span>${esc(caption)}</span>
      <textarea rows="1" required maxlength="900" aria-label="${esc(caption)}" name="part${i}"></textarea></label>`).join("")}
      <button type="submit">${icon("pen",17)}放入消息</button>
    </form></details>`;
}

function bindNotebook() {
  const book = $(".notebook");
  if (!book) return;
  const key = book.dataset.entry;
  const fields = [...book.querySelectorAll("textarea")];
  const fit = field => {
    field.style.height = "auto";
    field.style.height = Math.min(field.scrollHeight + 2, 125) + "px";
  };
  let values = [];
  try { values = JSON.parse(sessionStorage.getItem(key) || "[]"); } catch {}
  fields.forEach((field,i) => {
    field.value = values?.[i] || "";
    fit(field);
    field.oninput = () => {
      fit(field);
      sessionStorage.setItem(key,JSON.stringify(fields.map(f=>f.value)));
    };
  });
  book.ontoggle = () => { if (book.open) fields.forEach(fit); };
  book.querySelector("form").onsubmit = event => {
    event.preventDefault();
    const row = s.history.at(-1);
    if (busy || row?.id !== book.dataset.id || !row.lab) return;
    const empty = fields.find(f=>!f.value.trim());
    if (empty) return empty.focus();
    const message = row.lab.fields.map((label,i) => label + "：" + fields[i].value.trim()).join("\n");
    const input = $("#text");
    if (!input) return;
    const next = input.value.includes(message) ? input.value : [input.value,message].filter(Boolean).join("\n");
    if (next.length > input.maxLength) return toast("草稿太长了，请先精简几句");
    input.value=next;
    draftText(input);
    book.open=false;
    input.focus();
    input.setSelectionRange(next.length,next.length);
  };
}

function revealReply(id) {
  if (mapStill()) return;
  const last = [...document.querySelectorAll(".conversation .response")].at(-1);
  if (last?.dataset.messageId !== id) return;
  last.closest(".fromCoach")?.animate(
    [{opacity:.4,transform:"translateY(7px)"},{opacity:1,transform:"none"}],
    {duration:230,easing:"cubic-bezier(.2,.75,.28,1)"}
  );
}
