function manageActions(item, i = -1) {
  const id = i < 0 ? cid : item.id;
  return `<button class="choice" data-coach="${esc(id)}" onclick="manageCoachById('${item.pinned ? "unpin" : "pin"}',this.dataset.coach)">${icon("pin", 20)}${item.pinned ? "取消置顶" : "置顶私教"}</button><button class="choice danger" data-coach="${esc(id)}" onclick="confirmRemovalById(this.dataset.coach)">${icon("trash", 20)}删除私教</button>`;
}
function confirmRemovalById(id, purge = false) {
  const list = purge ? removed : account.coaches;
  const i = list.findIndex(c => c.id === id);
  if (i >= 0) return confirmRemoval(i, purge);
  if (!purge && cid === id && s) return confirmRemoval(-1);
  toast("私教列表已变化，请重新查看");
}
function manageCoachById(action, id) {
  if (cid === id && s && !["restore", "purge"].includes(action)) return manageCoach(action, -1);
  const list = ["restore", "purge"].includes(action) ? removed : account.coaches;
  const i = list.findIndex(c => c.id === id);
  if (i >= 0) return manageCoach(action, i);
  toast("私教列表已变化，请重新查看");
}
function manageSheet(i) {
  const c = account.coaches[i];
  closeSheet();
  sheet(esc(c.name || "创建中"), manageActions(c, i));
}
let removed = [];
async function showTrash() {
  const v = view;
  const rows = await api("trash");
  if (v !== view || !$(".profile")) return;
  $("#notice").hidden = true;
  removed = rows;
  closeSheet();
  sheet(
    "最近删除",
    rows
      .map(
        (c, i) =>
          `<div class="deletedRow">${portraitOf(c, 42)}<div><b>${esc(c.name || "创建中")}</b><small>${esc(c.goal || "探索目标")} · ${new Date(c.removed * 1000).toLocaleDateString("zh-CN")}</small><button onclick="manageCoach('restore',${i})">恢复</button><button class="danger" onclick="confirmRemoval(${i},true)">彻底删除</button></div></div>`,
      )
      .join("") || "<p>暂无已删除的私教</p>",
  );
}
function confirmRemoval(i, purge = false) {
  const item = purge ? removed[i] : i < 0 ? s : account.coaches[i];
  closeSheet();
  sheet(
    purge ? "彻底删除私教？" : "删除私教？",
    `<p>${esc(item.name || "这位私教")}的对话、地图、收藏和作品${purge ? "将永久删除，无法恢复。" : "可在「我的 → 最近删除」中恢复。"}</p><div class="removeRow"><button onclick="${purge ? "showTrash()" : "closeSheet()"}">取消</button><button class="danger" data-coach="${esc(item.id || cid)}" onclick="manageCoachById('${purge ? "purge" : "trash"}',this.dataset.coach)">${purge ? "确认彻底删除" : "移至最近删除"}</button></div><p class="manageError" role="alert"></p>`,
  );
}
async function manageCoach(action, i) {
  if (busy) return toast("请等当前操作完成");
  const archived = action === "restore" || action === "purge";
  const item = archived
    ? removed[i]
    : i < 0
      ? { id: cid, revision: s.revision }
      : account.coaches[i];
  const v = view;
  busy = true;
  try {
    const result = await api("coaches/" + item.id + "/manage", {
      action,
      revision: item.revision,
    });
    if (v !== view) return;
    closeSheet();
    if (archived) {
      if (action === "purge") conversationForget(item.id);
      await me();
      await showTrash();
      if (!removed.length)
        toast(action === "restore" ? "已恢复私教" : "已彻底删除");
    } else if (action === "trash") {
      conversationForget(item.id);
      sessionStorage.removeItem("draft:" + item.id);
      sessionStorage.removeItem("practice:" + item.id);
      s = null;
      events = [];
      await home();
      toast("已移至最近删除");
    } else {
      if (i < 0) {
        s.revision = result.revision;
        s.pinned = action === "pin";
      } else {
        const settle = ActionMotion.reorder(account.coaches, item.id);
        await home();
        settle(account.coaches);
      }
      toast(action === "pin" ? "已置顶" : "已取消置顶");
    }
  } catch (error) {
    const alert = $(".manageError");
    if (alert) {
      alert.textContent = error.message || "操作失败，私教记录已保留。";
      const retry = document.createElement("button"); retry.type = "button"; retry.textContent = "重新核对列表";
      retry.onclick = () => archived ? showTrash() : home(); alert.append(retry);
    } else toast(error.message || "操作失败，请重新核对");
  } finally {
    busy = false;
  }
}
function reviewItems() {
  return account.coaches
    .flatMap((c, i) => (c.reviews || []).map((r) => ({ ...r, i, c })))
    .sort(
      (a, b) =>
        (a.days > 0) - (b.days > 0) ||
        (a.result === "pass") - (b.result === "pass") ||
        a.days - b.days,
    );
}
function reviewRows(items) {
  return items
    .map(
      ({ title, focus, result, days, c }, j) =>
        `<button class="repeatRow ${days <= 0 ? "due" : ""}" onclick="startReview(${j})">${portraitOf(c, 36)}<span>${esc(focus || title)}<small>${esc(c.name)} · ${{ pass: "独立通过", retry: "上次未通过", assisted: "借助提示" }[result]}</small></span><b>${days <= 0 ? "现在练" : days === 1 ? "明天" : days + " 天后"}</b>${icon("next", 16)}</button>`,
    )
    .join("");
}
function reviewBlock() {
  const items = reviewItems();
  if (!items.length) return "";
  return `<h2>复习<button onclick="weekPlan()">日程 ${items.length} ${icon("next", 14)}</button></h2>${reviewRows(items.slice(0, 2))}`;
}
async function startReview(j) {
  if (busy) return;
  const r = reviewItems()[j];
  closeSheet();
  await enter(r.c.id);
  if (cid !== r.c.id || !$("#text") || s.pending) return;
  if (s.exercise) {
    if (s.exercise.node === r.node) exercise();
    else toast("先完成手上的练习");
    return;
  }
  if (
    !node(r.node) ||
    node(r.node).title !== r.title ||
    s.revision !== r.c.revision
  )
    return toast("路线已更新，请重新选择");
  if (r.completed)
    await act("talk", "换一个实际场景，带我复习「" + r.title + "」。", r.node);
  else if (s.current === r.node)
    await act(
      "talk",
      "根据上次的反馈，换个例子带我再练一次「" + r.title + "」，请出一道题。",
    );
}
