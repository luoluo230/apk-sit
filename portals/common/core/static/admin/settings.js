(() => {
  "use strict";
  const form = document.getElementById("settingsForm");
  const clear = document.getElementById("clearWebhook");
  const field = form.elements.webhook_url;
  const submit = form.querySelector("[type=submit]");
  const error = document.getElementById("settingsError");
  const fields = Array.from(form.querySelectorAll("input[name]:enabled"));
  const value = input => input.type === "checkbox" ? String(input.checked) : input.value.trim();
  const original = new Map(fields.map(input => [input, value(input)]));
  function changes() {
    const result = {};
    for (const input of fields) {
      if (value(input) !== original.get(input)) result[input.name] = value(input);
    }
    if (clear.checked) result.webhook_url = "";
    return result;
  }
  let locked = false;
  function sync() {
    field.disabled = locked || clear.checked;
    submit.disabled = locked || !Object.keys(changes()).length;
  }
  form.addEventListener("input", sync);
  form.addEventListener("change", sync);
  form.addEventListener("submit", async event => {
    event.preventDefault();
    const data = changes();
    if (locked || !Object.keys(data).length) return;
    error.textContent = "";
    locked = true;
    for (const input of [...fields, clear]) input.disabled = true;
    sync();
    try {
      if ("USE_SQLITE" in data) {
        const confirmed = await PortalUI.confirmAction({
          title:"确认更改存储设置", action:"确认保存", danger:true,
          message:"此设置影响审计双写。未指定运维专用配置时，Agent、任务和运行记录也会切换存储位置。历史记录不会自动迁移，请先核对备份和迁移情况。",
          details:{"审计双写": data.USE_SQLITE === "true" ? "启用" : "停用", "主库":"沿用部署配置"}
        });
        if (!confirmed) return;
      }
      const response = await PortalUI.request("/admin/settings/save", {
        method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(data)
      });
      if (!response.ok) throw new Error("未收到确认，请刷新核对。");
      field.value = "";
      clear.checked = false;
      if ("webhook_url" in data) {
        field.placeholder = data.webhook_url ? "已配置，输入新地址可替换" : "未配置";
        clear.parentElement.hidden = !data.webhook_url;
      }
      for (const input of fields) original.set(input, value(input));
      PortalUI.notify("已保存");
      if ("AUDIT_LOG_RETENTION_DAYS" in data || "USE_SQLITE" in data) location.reload();
    } catch (exception) {
      error.textContent = exception.message;
    } finally {
      locked = false;
      for (const input of [...fields, clear]) input.disabled = false;
      sync();
    }
  });
  sync();
})();
