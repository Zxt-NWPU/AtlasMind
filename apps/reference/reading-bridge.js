// Receive a user selection, never a command. No persistence before confirmation.
window.AtlasReading = (() => {
  let pending = null, modal = null;
  function clear() {
    pending = null;
    modal?.remove();
    modal = null;
  }
  function present() {
    if (!pending || modal || !token || !account || document.querySelector(".startup")) return;
    const request = pending, owner = token;
    const dialog = document.createElement("dialog");
    modal = dialog;
    dialog.className = "readingImport";
    dialog.setAttribute("aria-labelledby", "readingTitle");
    dialog.innerHTML = '<header><h2 id="readingTitle">带到私教</h2>' +
      '<button aria-label="取消选文" class="ic">' + icon("close",22) + '</button></header>' +
      '<blockquote></blockquote><div class="importChoices"></div><output role="status"></output>';
    dialog.querySelector("blockquote").textContent = request.text;
    dialog.querySelector("button").onclick = clear;
    dialog.oncancel = clear;
    const list = dialog.querySelector(".importChoices");
    const status = dialog.querySelector("output");
    const choices = [...account.coaches].sort((a,b) => Number(b.id === cid) - Number(a.id === cid));
    if (cid && s && document.querySelector("#text") && !choices.some(c => c.id === cid))
      choices.unshift({id: cid, name: "当前私教"});
    for (const coach of [...choices, null]) {
      const pick = document.createElement("button");
      pick.className = "choice";
      pick.innerHTML = coach ? portraitOf(coach, 40) : icon("add",24);
      const label = document.createElement("span");
      label.textContent = coach ? (coach.name || coach.goal || "创建中") : "新建私教";
      pick.append(label);
      pick.onclick = async () => {
        if (owner !== token || pending !== request) return;
        if (busy || document.querySelector(".sheet, #answer") || s?.pending) {
          status.textContent = "请先完成当前操作";
          return;
        }
        for (const b of list.children) b.disabled = true;
        try {
          if (coach) {
            if (cid !== coach.id || !document.querySelector("#text")) await enter(coach.id);
          } else {
            if (!await newCoach()) throw new Error("尚未创建私教");
          }
          if (owner !== token || pending !== request) return;
          const field = document.querySelector("#text");
          if (!field || !cid || (coach && cid !== coach.id) || s?.pending)
            throw new Error("请先回到对话");
          const insertion = (field.value ? (field.value.endsWith("\n") ? "\n" : "\n\n") : "") + "「" + request.text + "」\n";
          if (field.value.length + insertion.length > field.maxLength)
            throw new Error("草稿太长，请缩短选文");
          field.value += insertion;
          draftText(field);
          conversationFlush();
          clear();
          field.focus();
          field.setSelectionRange(field.value.length, field.value.length);
        } catch (error) {
          status.textContent = error.message || "无法打开私教";
        } finally {
          for (const b of list.children) b.disabled = false;
        }
      };
      list.append(pick);
    }
    document.body.append(dialog);
    dialog.showModal();
  }
  return {
    receive(text) {
      if (pending || typeof text !== "string" || !text.trim() || text.length > 7600) return false;
      pending = {text};
      present();
      return true;
    },
    present, clear,
    back() {
      if (!modal) return false;
      clear();
      return true;
    }
  };
})();
