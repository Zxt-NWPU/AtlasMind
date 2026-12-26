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
function showFile() {
  const bar = $("#attached");
  if (!bar) return;
  bar.innerHTML = basket()
    .map(
      (f, i) =>
        `<div class="upload"><button onclick="previewDraft(${i})">${fileBadge(f)}</button>${ic("close", "移除 " + esc(f.name), "removeFile(" + i + ")")}</div>`,
    )
    .join("");
  basket().forEach((f, i) => {
    if (fileType(f.name) !== "photo") return;
    const img = new Image();
    img.alt = "";
    const url = URL.createObjectURL(f);
    img.onload = img.onerror = () => URL.revokeObjectURL(url);
    img.src = url;
    bar.children[i].querySelector("i").replaceChildren(img);
  });
  bar.scrollLeft = bar.scrollWidth;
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
      ? `<img src="${url}" alt="图片预览">`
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
        const content = document.createElement("pre");
        content.textContent = result.text + (result.truncated ? "…" : "");
        pdf.replaceWith(content);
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
    try {
      pre.textContent = new TextDecoder(encoding, { fatal: true }).decode(
        bytes,
        { stream: blob.size > 65536 },
      );
    } catch {
      pre.textContent = new TextDecoder("gb18030").decode(bytes);
    }
    if (blob.size > 65536) pre.textContent += "…";
  }
}
function attach(files, target = basket()) {
  if (!$("#attached") || target !== basket() || busy) return;
  const queued = target.slice();
  for (const f of files) {
    if (queued.length === 4) return toast("一次最多 4 个附件");
    if (!f.size || f.size > 8388608)
      return toast("请选择非空文件，单个不超过 8 MB");
    if (
      f.name.length > 100 ||
      !accepts("all")
        .split(",")
        .some((ext) => f.name.toLowerCase().endsWith(ext))
    )
      return toast("请检查文件名和格式");
    if (
      queued.some(
        (x) =>
          x.name === f.name &&
          x.size === f.size &&
          x.lastModified === f.lastModified,
      )
    )
      return toast("已添加该文件");
    if (
      ["wave", "film"].includes(fileType(f.name)) &&
      queued.some((x) => ["wave", "film"].includes(fileType(x.name)))
    )
      return toast("一次只可添加一段录音或视频");
    queued.push(f);
  }
  if (queued.reduce((n, f) => n + f.size, 0) > 16777216)
    return toast("附件合计不能超过 16 MB");
  target.splice(0, target.length, ...queued);
  showFile();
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
async function recordVoice() {
  const target = basket();
  closeSheet();
  if (!navigator.mediaDevices?.getUserMedia)
    return toast("当前环境无法录音，可上传 WAV");
  const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  if (target !== basket() || !$("#attached") || busy) {
    stream.getTracks().forEach((t) => t.stop());
    return;
  }
  const rec = new MediaRecorder(stream),
    parts = [];
  let keep = false;
  sheet(
    "正在录音",
    '<p id="duration">0:00</p><button class="primary" id="recordDone">完成录音</button>',
  );
  const panel = $(".sheet");
  const observer = new MutationObserver(() => {
    if (!panel.isConnected && rec.state !== "inactive") rec.stop();
  });
  observer.observe(app, { childList: true });
  let seconds = 0;
  const clock = setInterval(() => {
    seconds++;
    if (panel.isConnected)
      $("#duration").textContent =
        Math.floor(seconds / 60) + ":" + String(seconds % 60).padStart(2, "0");
  }, 1000);
  const timer = setTimeout(() => $("#recordDone")?.click(), 119000);
  rec.ondataavailable = (e) => parts.push(e.data);
  rec.onstop = async () => {
    clearInterval(clock);
    clearTimeout(timer);
    observer.disconnect();
    stream.getTracks().forEach((t) => t.stop());
    if (!keep) return;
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
  $("#recordDone").onclick = () => {
    keep = true;
    closeSheet();
  };
  rec.start();
}
