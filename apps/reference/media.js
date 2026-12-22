let player, audioUrl;
function stopAudio() {
  if (player) player.pause();
  if (audioUrl) URL.revokeObjectURL(audioUrl);
  player = null;
  document.querySelectorAll("[data-playing]").forEach((b) => {
    b.textContent = "朗读";
    delete b.dataset.playing;
  });
}
async function speak(i, b) {
  const stop = b.dataset.playing;
  stopAudio();
  if (stop) return;
  b.disabled = true;
  b.textContent = "合成中…";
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
    b.textContent = "停止";
    b.dataset.playing = "yes";
    player.onended = stopAudio;
    await player.play();
  } catch (e) {
    stopAudio();
    b.textContent = "朗读";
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
async function original(i) {
  const r = s.history[i];
  const blob = await api("coaches/" + cid + "/assets/" + r.id, null, true);
  if (blob.type.startsWith("audio/") || blob.type.startsWith("image/")) {
    const url = URL.createObjectURL(blob);
    sheet(
      "原始作品",
      blob.type.startsWith("audio/")
        ? `<audio controls src="${url}"></audio>`
        : `<img style="width:100%" src="${url}" alt="提交的图片">`,
    );
    setTimeout(() => URL.revokeObjectURL(url), 180000);
  } else download(blob, r.media.name);
}
function showDoc(i) {
  const f = s.history[i].artifact;
  const back = $(".stage") || !s.plan ? "chat()" : "growth()";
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
function showFile() {
  if (!$("#attached")) return;
  $("#attached").innerHTML =
    attachment || search
      ? "<span>" +
        esc((search ? "联网搜索　" : "") + (attachment?.name || "")) +
        "</span>" +
        ic("close", "移除", "attachment=null;search=false;showFile()")
      : "";
}
function attach(file) {
  if (file.size > 8388608) return toast("文件请控制在 8 MB 内");
  const id = cid,
    reader = new FileReader();
  reader.onload = () => {
    if (id === cid) {
      attachment = { name: file.name, data: reader.result.split(",")[1] };
      showFile();
    }
  };
  reader.readAsDataURL(file);
}
function choose() {
  closeSheet();
  const input = document.createElement("input");
  input.type = "file";
  input.accept =
    ".pdf,.txt,.csv,.md,.wav" +
    (cfg.inputs.includes("image") ? ",image/png,image/jpeg,image/webp" : "");
  input.onchange = () => {
    if (input.files[0]) attach(input.files[0]);
  };
  input.click();
}
async function recordVoice() {
  closeSheet();
  if (!navigator.mediaDevices?.getUserMedia)
    return toast("当前环境无法录音，可上传 WAV");
  const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  const rec = new MediaRecorder(stream),
    parts = [];
  let keep = false;
  sheet(
    "正在录音",
    '<p>最长 120 秒，完成后可随消息发送。</p><button class="primary" id="recordDone">完成录音</button>',
  );
  const panel = $(".sheet");
  const observer = new MutationObserver(() => {
    if (!panel.isConnected && rec.state !== "inactive") rec.stop();
  });
  observer.observe(app, { childList: true });
  const timer = setTimeout(() => $("#recordDone")?.click(), 119000);
  rec.ondataavailable = (e) => parts.push(e.data);
  rec.onstop = async () => {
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
      attach(new File([raw], "语音.wav", { type: "audio/wav" }));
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
