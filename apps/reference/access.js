// Never store credentials or recovery codes in the client.
async function accountAccess() {
  const at = view;
  try {
    const info = await api("account/access");
    if (at !== view || !token) return;
    const choice = (label, kind, key) =>
      `<button class="choice" onclick="credentialForm('${kind}')">${icon(key,21)}<span>${label}</span>${icon("next",17)}</button>`;
    sheet("账号安全",
      choice("修改密码", "password", "lock") +
      choice(info.recovery ? "更换恢复码" : "生成恢复码", "recovery", "save") +
      (info.others ? choice("退出其他登录 · " + info.others, "signout", "exit") : ""));
  } catch (err) { toast(err.message); }
}

function credentialForm(action) {
  const reset = action === "reset";
  const change = reset || action === "password";
  const name = document.querySelector(".login [name=name]")?.value || "";
  const titles = {reset:"找回账号", recovery:"生成恢复码", password:"修改密码", signout:"退出其他登录"};
  const field = (key, label, type, autofill, min=8) =>
    `<input aria-label="${label}" placeholder="${label}" name="${key}" type="${type}" autocomplete="${autofill}" minlength="${min}" maxlength="${key === "name" ? 40 : 128}" required>`;
  closeSheet();
  sheet(titles[action], `<form class="accessForm">
    ${reset ? field("name","昵称","text","username",2) + field("code","一次性恢复码","password","off",1)
      : field("password","当前密码","password","current-password")}
    ${change ? field("replacement","新密码（至少 8 位）","password","new-password") +
      field("confirm","确认新密码","password","new-password") : ""}
    <output role="alert"></output>
    <button class="primary">${change ? "修改并重新登录" : action === "recovery" ? "生成并替换旧码" : "确认退出其他登录"}</button>
    ${reset ? "<details><summary>没有恢复码？</summary><p>本机账号需提前在「我的 → 账号安全」生成恢复码。没有恢复码时暂时无法找回。</p></details>" : ""}
  </form>`);
  const form = $(".accessForm"), button = form.querySelector(".primary"), status = form.querySelector("output");
  if (reset) form.elements.namedItem("name").value = name;
  form.onsubmit = async event => {
    event.preventDefault();
    if (button.disabled) return;
    const body = Object.fromEntries(new FormData(form));
    if (change && body.replacement !== body.confirm) {
      status.textContent = "两次输入的新密码不同";
      return;
    }
    delete body.confirm;
    if (!reset) body.action = action;
    button.disabled = true;
    const owner = token;
    try {
      const result = await api(reset ? "account/reset" : "account/access", body);
      if (owner !== token) return;
      if (change) {
        if (!reset) clearSession();
        login();
        toast("密码已修改，请重新登录");
        return;
      }
      if (!form.isConnected) return;
      closeSheet();
      if (action === "recovery") {
        sheet("一次性恢复码", '<p>请单独保存。改密或使用后失效。</p><code class="accessCode"></code><button class="choice copyAccess">' +
          icon("copy",20) + "复制恢复码</button>");
        $(".accessCode").textContent = result.code;
        $(".copyAccess").onclick = async () => {
          try { await navigator.clipboard.writeText(result.code); toast("已复制"); }
          catch { toast("请长按恢复码复制"); }
        };
      } else toast("已退出其他登录");
    } catch (err) { status.textContent = err.message; }
    finally { button.disabled = false; }
  };
}

function pilotFeedback() {
  sheet("反馈问题", `<form class="accessForm">
    <select aria-label="问题类型" name="topic">
      ${["登录与账号","私教回复","学习资料","复验判分","知识地图","界面卡顿","其他"].map(x=>"<option>"+x+"</option>").join("")}
    </select>
    <textarea name="note" aria-label="问题描述" placeholder="哪里出了问题？" required maxlength="500"></textarea>
    <output role="status"></output>
    <button class="primary">${icon("copy",20)} 复制反馈</button>
  </form>`);
  const form = $(".accessForm");
  form.onsubmit = async e => {
    e.preventDefault();
    const text = "AtlasMind · " + form.elements.topic.value + "\n" + form.elements.note.value.trim();
    try {
      await navigator.clipboard.writeText(text);
      form.querySelector("output").textContent = "已复制，可发给内测负责人";
    } catch { form.querySelector("output").textContent = "请手动复制问题描述"; }
  };
}
