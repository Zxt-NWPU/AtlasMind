let player, audioUrl;
function speechLabel(button) {
  return button.classList.contains("messageSpeech")
    ? icon("speaker", 18) + "朗读"
    : icon("speaker", 18);
}
function stopAudio() {
  if (player) player.pause();
  if (audioUrl) URL.revokeObjectURL(audioUrl);
  player = null;
  document.querySelectorAll("[data-playing]").forEach((b) => {
    b.innerHTML = speechLabel(b);
    if (b.closest(".replyActions")) b.setAttribute("aria-label","朗读回复");
    delete b.dataset.playing;
  });
}
async function speak(i, b) {
  const stop = b.dataset.playing;
  stopAudio();
  if (stop) return;
  b.disabled = true;
  b.setAttribute("aria-busy","true");
  const compact = b.closest(".replyActions");
  if (compact) {
    b.setAttribute("aria-label", "正在准备朗读");
    b.innerHTML = icon("clock",19);
  } else b.textContent = "合成中…";
  try {
    const blob = await api(
      "coaches/" + cid + "/speech/" + s.history[i].id,
      {},
      true,
    );
    if (!b.isConnected) return;
    stopAudio();
    audioUrl = URL.createObjectURL(blob);
    player = new Audio(audioUrl);
    if (compact) {
      b.setAttribute("aria-label", "停止朗读");
      b.innerHTML = icon("pause",19);
    } else b.textContent = "停止";
    b.dataset.playing = "yes";
    player.onended = stopAudio;
    await player.play();
  } catch (e) {
    if (!b.isConnected) return;
    stopAudio();
    b.innerHTML = speechLabel(b);
    if (compact) b.setAttribute("aria-label","朗读回复");
    toast(e.message);
  } finally {
    b.disabled = false;
    b.removeAttribute("aria-busy");
  }
}
function download(blob, name) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 60000);
}
async function original(i, index = 0) {
  const r = s.history[i],
    v = view;
  const info = r.materials?.[index] || r.media;
  const blob = await api(
    "coaches/" + cid + "/assets/" + r.id + "?index=" + index,
    null,
    true,
  );
  if (v === view && s?.history[i] === r) previewBlob(blob, info.name, null);
}
function showDoc(i) {
  const f = s.history[i].artifact;
  const back = $(".journalPost") ? "openEntry(lastEntry)" : "chat()";
  page(
    head(esc(f.title), back, ic("more", "保存文件", "saveDoc(" + i + ")")) +
      "<main>" +
      (f.kind === "html"
        ? '<iframe sandbox="" referrerpolicy="no-referrer" title="学习作品"></iframe>'
        : '<article class="doc">' + esc(f.content) + "</article>") +
      "</main>",
  );
  if (f.kind === "html") $("iframe").srcdoc = f.content;
}
function saveDoc(i) {
  const f = s.history[i].artifact;
  download(
    new Blob([f.content], {
      type: f.kind === "html" ? "text/html" : "text/plain",
    }),
    f.title + "." + f.kind,
  );
}
function basket() {
  if ($("#answer")) return (attempt.uploads ??= []);
  return attachment;
}
function fileSize(bytes) {
  if (bytes < 1024) return bytes + " B";
  return bytes < 1048576
    ? Math.ceil(bytes / 1024) + " KB"
    : (bytes / 1048576).toFixed(1) + " MB";
}
function fileType(name) {
  const ext = name.split(".").pop().toLowerCase();
  return ["png", "webp", "jpg", "jpeg"].includes(ext)
    ? "photo"
    : ["mp3", "wav"].includes(ext)
      ? "wave"
      : ext === "mp4"
        ? "film"
        : "paper";
}
function fileBadge(f) {
  const type = fileType(f.name);
  return `<i class="badgeFile ${type}">${icon(type, 20)}</i><span>${esc(f.name)}<small>${esc(f.name.split(".").pop().toUpperCase())} · ${fileSize(f.size)}</small></span>`;
}
function sourceBoundary(source) {
  const kind = ({ directory_entry: "资料目录", directory: "资料目录",
    document_excerpt: "文档摘录", "official-document": "官方资料",
    original_page: "原始网页", "source-page": "原始页面",
    metadata_record: "出版或发行记录" })[source.kind];
  const status = ({ listing_only: "仅目录信息", excerpt_only: "局部摘录，非全文",
    metadata_only: "仅元数据", full_text: "完整正文" })[source.read_status];
  return [kind, status].filter(Boolean).join(" · ");
}
function materialFacts(file) {
  const report = file.practice_result;
  if (!report || typeof report !== "object") return "";
  const count = value => Number.isInteger(value) && value >= 0 ? String(value) : "—";
  const number = value => typeof value === "number" && Number.isFinite(value) ||
    typeof value === "string" && /^\d+(?:\.\d+|\/[1-9]\d*)?$/.test(value) ? String(value) : "—";
  const positions = (rows, render) => Array.isArray(rows) && rows.length
    ? `<ul>${rows.slice(0, 8).map(row => `<li>${render(row)}</li>`).join("")}</ul>` : "";
  const truncated = value => Number.isInteger(value) && value > 0
    ? `<p>另有 ${value} 项，位置示例已截断。</p>` : "";
  let title, body;
  if (report.kind === "recording") {
    title = "查看点标签核对";
    body = `<p>${count(report.points)} 个点标签；最短间隔 ${number(report.shortest_ms)} 毫秒，最长间隔 ${number(report.longest_ms)} 毫秒。</p>` +
      positions(report.longest_pairs, row => `最长间隔：第 ${count(row.from_point)} 点 → 第 ${count(row.to_point)} 点`) +
      truncated(report.longest_truncated) + "<p>此结果来自点标签时间，不代表已分析录音或演奏表现。</p>";
  } else if (report.kind === "meter") {
    title = "查看小节时值核对";
    body = `<p>已核对 ${count(report.checked)} 小节；跳过 ${count(report.skipped)} 小节；时值差异 ${count(report.differences)} 处。时值单位为四分音符。</p>` +
      positions(report.examples, row => `第 ${count(row.part)} 分谱，第 ${count(row.bar_index)} 小节：预期 ${number(row.expected)}，记录 ${number(row.observed)}`) +
      truncated(report.examples_truncated) +
      positions(report.skipped_examples, row => `跳过第 ${count(row.part)} 分谱，第 ${count(row.bar_index)} 小节：${esc(String(row.reason || "无法判定").slice(0, 180))}`) +
      truncated(report.skipped_examples_truncated);
  } else if (report.kind === "bibliography") {
    title = "查看题录核对";
    body = `<p>${count(report.count)} 条题录；重复 DOI ${count(report.duplicate_occurrences)} 处；缺 DOI ${count(report.missing_doi)} 条；格式待核对 ${count(report.invalid_doi)} 条。</p>` +
      positions(report.duplicate_examples, row => `第 ${count(row.duplicate_index)} 条与第 ${count(row.first_index)} 条 DOI 相同`) +
      truncated(report.duplicate_examples_truncated) +
      positions(report.missing_examples, row => `第 ${count(row.index)} 条缺少 DOI`) +
      truncated(report.missing_examples_truncated) +
      positions(report.invalid_examples, row => `第 ${count(row.index)} 条 DOI 格式待核对`) +
      truncated(report.invalid_examples_truncated) + "<p>请核对版本与出版信息；没有合并或删除原条目。</p>";
  } else return "";
  return `<details class="materialFacts" data-material-kind="${esc(report.kind)}"><summary>${title}</summary>${body}</details>`;
}
function showFileErrors(errors, submitted) {
  const bar = $("#attached");
  if (!bar) return;
  let first;
  for (const error of errors) {
    if (!Number.isInteger(error.index) || error.index < 1 || error.index > submitted.length) continue;
    const file = submitted[error.index - 1], current = basket().indexOf(file);
    if (current < 0) continue;
    const row = bar.querySelector(`[data-file-index="${current}"]`);
    if (!row) continue;
    row.classList.add("uploadInvalid");
    row.querySelector(".uploadError")?.remove();
    const message = document.createElement("p");
    message.className = "uploadError"; message.setAttribute("role", "alert"); message.tabIndex = -1;
    message.textContent = `${error.index}. ${file.name}：${String(error.message || "此文件无法读取").slice(0, 240)}`;
    row.append(message);
    first ??= message;
  }
  first?.scrollIntoView({ block: "nearest" });
  first?.focus({ preventScroll: true });
}
function showFile() {
  const bar = $("#attached");
  if (!bar) return;
  const groups = new Map(), labels = {photo:"图片", paper:"文档", wave:"音视频", film:"音视频"};
  basket().forEach((f, i) => {
    const label = labels[fileType(f.name)];
    if (!groups.has(label)) groups.set(label, []);
    groups.get(label).push(`<div class="upload" data-file-index="${i}"><button type="button" aria-label="${esc((i+1)+". "+f.name+"，"+fileSize(f.size))}" onclick="previewDraft(${i})"><b class="uploadOrder">${i+1}</b>${fileBadge(f)}</button>${ic("close", "移除 " + (i+1) + " " + esc(f.name), "removeFile(" + i + ")")}</div>`);
  });
  // Group by category and retain insertion ordinals so the send order stays clear.
  bar.innerHTML = [...groups].map(([label, rows]) => `<section class="uploadGroup" aria-label="${label}"><b>${label}</b>${rows.join("")}</section>`).join("");
  basket().forEach((f, i) => {
    if (fileType(f.name) !== "photo") return;
    const img = new Image();
    img.alt = "";
    const url = URL.createObjectURL(f);
    img.onload = img.onerror = () => URL.revokeObjectURL(url);
    img.src = url;
    bar.querySelector(`[data-file-index="${i}"] i`).replaceChildren(img);
  });
  bar.scrollLeft = bar.scrollWidth;
}
function choosePracticeRecord() {
  const coach = cid, owner = token;
  const rows = (s?.history || []).filter(r => r.outcome && conversationQuoteAllowed(r)).reverse();
  closeSheet();
  sheet("引用练习记录", `<div class="practiceRecordList">${rows.map(r =>
    `<button type="button" class="practiceRecordRow" data-record-id="${esc(r.id)}"><span><strong>${esc(r.exercise?.title || "练习记录")}</strong><small>${r.at ? esc(new Date(r.at*1000).toLocaleString("zh-CN")) : ""}</small></span>${icon("next",16)}</button>`
  ).join("") || "<p>暂无可引用的练习点评</p>"}</div>`);
  $(".practiceRecordList").querySelectorAll("[data-record-id]").forEach(b => b.onclick = () => {
    if (cid !== coach || token !== owner) return;
    const i = s.history.findIndex(r => r.id === b.dataset.recordId && r.outcome && conversationQuoteAllowed(r));
    if (i < 0) return toast("此练习记录已不可引用");
    closeSheet();
    setQuote(i);
  });
}
function removeFile(i) {
  basket().splice(i, 1);
  showFile();
}
function previewDraft(i) {
  const f = basket()[i];
  previewBlob(f, f.name, i);
}
async function previewBlob(blob, name, index) {
  const type = fileType(name);
  const url = URL.createObjectURL(blob);
  const content =
    type === "photo"
      ? `<div class="imagePreview"><div class="imageViewport"><img src="${url}" alt="图片预览"></div>
        <div class="imageZoom"><button type="button" data-zoom="out" aria-label="缩小图片">−</button><output>100%</output><button type="button" data-zoom="in" aria-label="放大图片">＋</button></div></div>`
      : type === "wave"
        ? `<audio controls src="${url}"></audio>`
        : type === "film"
          ? `<video controls playsinline src="${url}"></video>`
          : /\.pdf$/i.test(name)
            ? `<button class="choice" id="previewPdf">${icon("book")}提取 PDF 文字预览</button>`
            : "<pre>正在读取…</pre>";
  closeSheet();
  sheet(
    "附件预览",
    `<div class="filePreview">${content}<div class="fileMeta">${fileBadge({ name, size: blob.size })}</div>${index == null && $("#text") ? '<button class="choice" id="attachAgain">' + icon("paper") + "再次附上</button>" : ""}<button class="choice" id="handleFile">${index == null ? "保存到设备" : "移除附件"}</button></div>`,
  );
  const panel = $(".filePreview");
  const observer = new MutationObserver(() => {
    if (!panel.isConnected) {
      URL.revokeObjectURL(url);
      observer.disconnect();
    }
  });
  observer.observe(app, { childList: true });
  const image = panel.querySelector(".imagePreview");
  if (image) {
    let zoom = 1;
    image.querySelectorAll("[data-zoom]").forEach(b => b.onclick = () => {
      zoom = Math.max(1, Math.min(3, zoom + (b.dataset.zoom === "in" ? .5 : -.5)));
      image.querySelector("img").style.width = (zoom * 100) + "%";
      image.querySelector("output").textContent = Math.round(zoom * 100) + "%";
      image.querySelector('[data-zoom="out"]').disabled = zoom === 1;
      image.querySelector('[data-zoom="in"]').disabled = zoom === 3;
    });
    image.querySelector('[data-zoom="out"]').disabled = true;
  }
  $("#handleFile").onclick = () => {
    if (index == null) download(blob, name);
    else {
      removeFile(index);
      closeSheet();
    }
  };
  const again = panel.querySelector("#attachAgain");
  if (again)
    again.onclick = () => {
      closeSheet();
      attach([new File([blob], name, { type: blob.type, lastModified: 0 })]);
      $("#text")?.focus();
    };
  const pdf = panel.querySelector("#previewPdf");
  if (pdf)
    pdf.onclick = async () => {
      const file = new File([blob], name, { type: "application/pdf" });
      pdf.disabled = true;
      try {
        const payload = await encodeUpload(file);
        if (!panel.isConnected) return;
        const result = await api("preview", payload);
        const content = document.createElement("div");
        pdf.replaceWith(content);
        await renderFileText(content, result.text + (result.truncated ? "\n（预览已截断）" : ""), blob);
      } finally {
        pdf.disabled = false;
      }
    };
  const pre = panel.querySelector("pre");
  if (pre) {
    const bytes = new Uint8Array(await blob.slice(0, 65536).arrayBuffer());
    let encoding =
      bytes[0] === 255 && bytes[1] === 254
        ? "utf-16le"
        : bytes[0] === 254 && bytes[1] === 255
          ? "utf-16be"
          : "utf-8";
    const full = blob.size > bytes.length ? new Uint8Array(await blob.arrayBuffer()) : bytes;
    let text;
    try { text = new TextDecoder(encoding, { fatal: true }).decode(full); }
    catch { text = new TextDecoder("gb18030").decode(full); }
    if (!pre.isConnected) return;
    const content = document.createElement("div");
    pre.replaceWith(content);
    await renderFileText(content, text, blob);
  }
}
async function renderFileText(root, text, blob) {
  const paragraphs = text.split(/\r?\n/).flatMap(line => {
    if (!line) return [];
    const chunks = [];
    for (let i = 0; i < line.length; i += 800) chunks.push(line.slice(i, i+800));
    return chunks;
  });
  root.className = "fileReading";
  root.innerHTML = '<div class="fileReadingScroll" tabindex="0" aria-label="文档正文"></div><div class="fileReadingPages"><button type="button" data-prev>上一段</button><output></output><button type="button" data-next>下一段</button></div>';
  const scroll = root.querySelector(".fileReadingScroll"), size = 80;
  const pages = Math.max(1, Math.ceil(paragraphs.length / size));
  let page = 0, key = null, touched = false;
  const save = () => {
    if (!key) return;
    const top = scroll.getBoundingClientRect().top;
    const index = [...scroll.children].findIndex(p => p.getBoundingClientRect().bottom > top + 1);
    try { sessionStorage.setItem(key, JSON.stringify({page, index:Math.max(0,index),
      offset: index >= 0 ? scroll.children[index].getBoundingClientRect().top - top : 0})); } catch {}
  };
  function show(n) {
    page = Math.max(0, Math.min(pages-1, n));
    scroll.replaceChildren(...paragraphs.slice(page*size,(page+1)*size).map(line => {
      const p = document.createElement("p"); p.textContent = line; return p;
    }));
    scroll.scrollTop = 0;
    root.querySelector("output").textContent = (page+1) + " / " + pages;
    root.querySelector("[data-prev]").disabled = page === 0;
    root.querySelector("[data-next]").disabled = page === pages-1;
    save();
  }
  root.querySelector("[data-prev]").onclick = () => { touched = true; show(page-1); };
  root.querySelector("[data-next]").onclick = () => { touched = true; show(page+1); };
  scroll.onscroll = () => { touched = true; save(); };
  show(0);
  // Content hashes distinguish files with identical names and metadata.
  if (!crypto.subtle || !account?.name) return;
  try {
    const digest = await crypto.subtle.digest("SHA-256", await blob.arrayBuffer());
    if (!root.isConnected) return;
    const hash = Array.from(new Uint8Array(digest), x => x.toString(16).padStart(2,"0")).join("");
    key = "readPos:" + account.name + ":" + hash;
    const old = JSON.parse(sessionStorage.getItem(key) || "null");
    if (!touched && old && Number.isInteger(old.page) && old.page >= 0 && old.page < pages) {
      show(old.page);
      const p = scroll.children[old.index];
      if (p) scroll.scrollTop += p.getBoundingClientRect().top - scroll.getBoundingClientRect().top - (old.offset || 0);
    }
  } catch {}
}
function attach(files, target = basket()) {
  if (!$("#attached") || target !== basket() || busy) return;
  const queued = target.slice();
  const issues = [], candidates = [];
  for (const f of files) {
    let reason = "";
    if (!f.size || f.size > 8388608) reason = "文件为空或超过 8 MB";
    if (
      f.name.length > 100 ||
      !accepts("all")
        .split(",")
        .some((ext) => f.name.toLowerCase().endsWith(ext))
    ) reason = "文件名过长或格式不支持";
    if (!reason &&
      ["wave", "film"].includes(fileType(f.name)) &&
      queued.some((x) => ["wave", "film"].includes(fileType(x.name)))
    ) reason = "一次只可添加一段录音或视频";
    if (!reason && queued.length >= 4) reason = "一次最多 4 个附件";
    if (!reason && queued.reduce((n, x) => n + x.size, 0) + f.size > 16777216)
      reason = "附件合计不能超过 16 MB";
    if (reason) { issues.push({file:f, reason}); continue; }
    const duplicate = queued.some(x => x.name === f.name && x.size === f.size && x.lastModified === f.lastModified);
    candidates.push({file:f, duplicate});
    queued.push(f);
  }
  const commit = chosen => {
    if (target !== basket() || !$("#attached") || busy) return;
    target.push(...chosen);
    showFile();
  };
  if (!issues.length && !candidates.some(c => c.duplicate)) {
    commit(candidates.map(c => c.file));
    return;
  }
  closeSheet();
  sheet("核对附件", `<div class="uploadReview">${issues.map(x => `<p role="alert">${esc(x.file.name)} · ${esc(x.reason)}</p>`).join("")}
    ${candidates.map((x, i) => x.duplicate ? `<label><input type="checkbox" data-duplicate="${i}">保留重复选择的 ${esc(x.file.name)} · ${fileSize(x.file.size)}</label>` : `<p>${esc(x.file.name)} · ${fileSize(x.file.size)}</p>`).join("")}
    ${candidates.length ? '<button type="button" class="primary">添加选中附件</button>' : ''}</div>`);
  const panel = $(".uploadReview");
  panel.querySelector("button")?.addEventListener("click", () => {
    const chosen = candidates.filter((c, i) => !c.duplicate || panel.querySelector(`[data-duplicate="${i}"]`)?.checked).map(c => c.file);
    closeSheet();
    commit(chosen);
  });
}
function encodeUpload(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = reader.onabort = () =>
      reject(new Error("文件读取失败，请重新选择"));
    reader.onload = () =>
      resolve({ name: file.name, data: reader.result.split(",")[1] });
    reader.readAsDataURL(file);
  });
}
function accepts(kind) {
  const groups = {
    docs: ".pdf,.txt,.csv,.md,.musicxml,.json",
    sound: cfg.omni ? ".wav,.mp3" : ".wav",
    photo: cfg.inputs.includes("image") ? ".png,.jpg,.jpeg,.webp" : "",
    film: cfg.omni ? ".mp4" : "",
  };
  return groups[kind] ?? Object.values(groups).filter(Boolean).join(",");
}
function choose(kind = "all") {
  closeSheet();
  const input = document.createElement("input"),
    target = basket();
  input.type = "file";
  input.multiple = kind !== "film" && kind !== "sound";
  input.accept = accepts(kind);
  input.onchange = () => attach(input.files, target);
  input.click();
}
document.addEventListener("paste", (e) => {
  if (e.target.matches("#text,#answer") && e.clipboardData.files.length) {
    e.preventDefault();
    attach(e.clipboardData.files);
  }
});
function uploadTools(includeRecording = true) {
  const items = [
    ["photo", "照片", "photo"],
    ["folder", "文件", "docs"],
    ["wave", "音频", "sound"],
    ["film", "视频", "film"],
  ];
  return `<div class="uploadTools">${items
    .filter(([, , k]) => accepts(k))
    .map(
      ([key, label, k]) =>
        `<button onclick="choose('${k}')"><i aria-hidden="true" class="attachGlyph ${key}"></i>${label}</button>`,
    )
    .join(
      "",
    )}${includeRecording ? `<button onclick="recordVoice()">${icon("mic")}录音</button>` : ""}</div>`;
}
let voiceRequest = 0;
async function recordVoice() {
  const request = ++voiceRequest;
  const target = basket();
  closeSheet();
  if (!navigator.mediaDevices?.getUserMedia)
    return toast("当前环境无法录音，可上传 WAV");
  let stream;
  try {
    stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  } catch {
    if (request === voiceRequest && target === basket()) toast("无法使用麦克风，请检查权限或上传录音");
    return;
  }
  if (request !== voiceRequest || target !== basket() || !$("#attached") || busy || $(".sheet")) {
    stream.getTracks().forEach((t) => t.stop());
    return;
  }
  let rec;
  try {
    rec = new MediaRecorder(stream);
    rec.start();
  } catch {
    stream.getTracks().forEach(t => t.stop());
    toast("录音启动失败，请上传录音");
    return;
  }
  const parts = [];
  let keep = false;
  sheet(
    "正在录音",
    `<div class="recordLive"><i>${icon("mic",28)}</i><span id="duration">0:00</span></div>
    <button class="primary" id="recordDone">${icon("ok",20)}完成录音</button>`,
  );
  const panel = $(".sheet");
  const duration = panel.querySelector("#duration");
  const observer = new MutationObserver(() => {
    if (!panel.isConnected && rec.state !== "inactive") rec.stop();
  });
  observer.observe(app, { childList: true });
  let seconds = 0;
  const clock = setInterval(() => {
    seconds++;
    if (panel.isConnected)
      duration.textContent =
        Math.floor(seconds / 60) + ":" + String(seconds % 60).padStart(2, "0");
  }, 1000);
  const done = panel.querySelector("#recordDone");
  const timer = setTimeout(() => { if (done.isConnected) done.click(); }, 119000);
  rec.ondataavailable = (e) => parts.push(e.data);
  rec.onstop = async () => {
    clearInterval(clock);
    clearTimeout(timer);
    observer.disconnect();
    stream.getTracks().forEach((t) => t.stop());
    if (!keep) {
      if (panel.isConnected) {
        closeSheet();
        toast("录音已中断，请重新录制");
      }
      return;
    }
    const ctx = new AudioContext({ sampleRate: 16000 });
    try {
      const decoded = await ctx.decodeAudioData(
        await new Blob(parts).arrayBuffer(),
      );
      const samples = decoded.getChannelData(0),
        raw = new ArrayBuffer(44 + samples.length * 2),
        v = new DataView(raw);
      for (const [offset, tag] of [
        [0, "RIFF"],
        [8, "WAVEfmt "],
        [36, "data"],
      ])
        for (let i = 0; i < tag.length; i++)
          v.setUint8(offset + i, tag.charCodeAt(i));
      for (const [offset, x] of [
        [4, raw.byteLength - 8],
        [16, 16],
        [24, 16000],
        [28, 32000],
        [40, raw.byteLength - 44],
      ])
        v.setUint32(offset, x, true);
      for (const [offset, x] of [
        [20, 1],
        [22, 1],
        [32, 2],
        [34, 16],
      ])
        v.setUint16(offset, x, true);
      samples.forEach((x, i) =>
        v.setInt16(44 + i * 2, Math.min(1, Math.max(-1, x)) * 32767, true),
      );
      attach([new File([raw], "语音.wav", { type: "audio/wav" })], target);
    } finally {
      await ctx.close();
    }
  };
  done.onclick = () => {
    keep = true;
    closeSheet();
  };
}
