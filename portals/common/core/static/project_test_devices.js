(function () {
  "use strict";

  var root = document.querySelector('[data-delivery-page="test-devices"]');
  if (!root) return;

  var projectId = root.getAttribute("data-project-id") || "";
  if (root.getAttribute("data-can-edit") !== "1") return;
  let expected = "";
  var devices = [];
  var editingId = "";

  var ENV_BIND_LABELS = { dev: "开发", test: "测试", production: "线上" };
  var PLATFORM_LABELS = { android: "Android", ios: "iOS" };

  function esc(s) {
    return String(s || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/"/g, "&quot;");
  }

  function renderRows() {
    var tbody = root.querySelector("[data-td-rows]");
    var count = root.querySelector("[data-td-count]");
    if (!tbody) return;
    if (count) count.textContent = "共 " + devices.length + " 台";
    if (!devices.length) {
      tbody.innerHTML = '<tr><td colspan="6">暂无测试设备，点击「添加设备」绑定 device_id 与环境。</td></tr>';
      return;
    }
    tbody.innerHTML = devices
      .map(function (row) {
        var actions = '<button type="button" class="pm-btn pm-btn--compact" data-td-edit="' +
            esc(row.id) +
            '">编辑</button><button type="button" class="pm-btn pm-btn--compact" data-td-delete="' +
            esc(row.id) +
            '">删除</button>';
        return (
          "<tr>" +
          "<td><code>" +
          esc(row.device_id) +
          "</code></td>" +
          "<td>" +
          esc(row.label || "-") +
          "</td>" +
          "<td>" +
          esc(PLATFORM_LABELS[row.platform] || row.platform || "android") +
          "</td>" +
          "<td>" +
          esc(ENV_BIND_LABELS[row.stage] || row.stage || "dev") +
          "</td>" +
          "<td>" +
          esc((row.notes || "").slice(0, 40) || "-") +
          "</td>" +
          "<td class=\"pm-table-actions\">" +
          actions +
          "</td></tr>"
        );
      })
      .join("");
    tbody.querySelectorAll("[data-td-edit]").forEach(function (btn) {
      btn.onclick = function () {
        openModal(btn.getAttribute("data-td-edit"));
      };
    });
    tbody.querySelectorAll("[data-td-delete]").forEach(function (btn) {
      btn.onclick = function () {
        removeDevice(btn.getAttribute("data-td-delete"));
      };
    });
  }

  function feedback(text, tone = "success") {
    const panel = root.querySelector(modal.classList.contains("is-hidden") ? "[data-td-feedback]" : "[data-td-error]");
    panel.textContent = text;
    panel.hidden = !text;
    panel.dataset.tone = tone;
  }

  const modal = root.querySelector("[data-td-modal]");
  const refresh = root.querySelector("[data-td-refresh]");
  const save = root.querySelector("[data-td-save]");
  const add = root.querySelector("[data-td-add]");
  const table = root.querySelector("[data-td-rows]");
  const count = root.querySelector("[data-td-count]");
  const url = "/api/admin/projects/" + encodeURIComponent(projectId) + "/test-devices";
  const fields = {
    device_id: root.querySelector("[data-td-device-id]"),
    label: root.querySelector("[data-td-label]"),
    platform: root.querySelector("[data-td-platform]"),
    stage: root.querySelector("[data-td-stage]"),
    notes: root.querySelector("[data-td-notes]")
  };
  let reading = false;
  let writing = false;
  let origin = null;

  async function loadDevices() {
    if (reading) return;
    reading = true;
    add.disabled = refresh.disabled = true;
    count.textContent = "加载中…";
    table.innerHTML = '<tr><td colspan="6">加载中…</td></tr>';
    try {
      const data = await PortalUI.request(url);
      if (!Array.isArray(data.devices)) throw new Error("未收到设备列表");
      devices = data.devices;
      renderRows();
    } catch (error) {
      devices = [];
      count.textContent = "设备数未知";
      table.rows[0].cells[0].textContent = "读取失败，请刷新重试。" + error.message;
    } finally {
      reading = false;
      add.disabled = refresh.disabled = writing;
    }
  }

  function openModal(recordId) {
    if (writing) return;
    const row = devices.find(item => item.id === recordId);
    if (recordId && !row) return feedback("设备已变更，请刷新后重新选择", "error");
    feedback("");
    origin = document.activeElement;
    editingId = row?.id || "";
    expected = row?.updated_at || "";
    for (const [key, field] of Object.entries(fields)) {
      field.value = row?.[key] || ({platform: "android", stage: "dev"})[key] || "";
    }
    root.querySelector("[data-td-modal-title]").textContent = editingId ? "编辑测试设备" : "添加测试设备";
    modal.classList.remove("is-hidden");
    feedback("");
    fields.device_id.focus();
  }

  function closeModal() {
    editingId = "";
    modal.classList.add("is-hidden");
    (origin?.isConnected ? origin : add).focus();
    origin = null;
  }

  function lock(active) {
    writing = active;
    save.disabled = add.disabled = active;
    refresh.disabled = active || reading;
    table.inert = active;
    modal.querySelectorAll("button,input,select,textarea").forEach(control => { control.disabled = active; });
  }

  async function saveDevice() {
    if (writing) return;
    const payload = {id: editingId};
    if (editingId) payload.expected_updated_at = expected;
    for (const [key, field] of Object.entries(fields)) payload[key] = field.value.trim();
    if (!payload.device_id) {
      fields.device_id.focus();
      return feedback("设备 ID 不能为空", "error");
    }
    feedback("");
    lock(true);
    try {
      const result = await PortalUI.request(url, {
        method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(payload)
      });
      if (!result.device?.id || result.device.device_id !== payload.device_id) throw new Error("未收到保存确认，请刷新核对");
      await loadDevices();
      lock(false);
      closeModal();
      feedback("测试设备已保存");
    } catch (error) {
      lock(false);
      feedback(error.message, "error");
      save.focus();
    }
  }

  async function removeDevice(id) {
    const row = devices.find(item => item.id === id);
    if (!row || writing) return;
    const ok = await PortalUI.confirmAction({
      title: "删除测试设备", message: "删除后将解除该设备的环境绑定。",
      details: {"设备 ID": row.device_id, "环境": ENV_BIND_LABELS[row.stage]}, action: "删除"
    });
    if (!ok || writing) return;
    feedback("");
    lock(true);
    try {
      const params = new URLSearchParams({expected_updated_at: row.updated_at || ""});
      const result = await PortalUI.request(url + "/" + encodeURIComponent(id) + "?" + params, {method: "DELETE"});
      if (!result.success) throw new Error("未收到删除确认，请刷新核对");
      await loadDevices();
      feedback("测试设备已删除");
    } catch (error) {
      feedback(error.message, "error");
    } finally {
      lock(false);
      refresh.focus();
    }
  }

  add.onclick = () => openModal("");
  refresh.onclick = () => { feedback(""); loadDevices(); };
  save.onclick = saveDevice;
  modal.querySelectorAll("[data-td-cancel]").forEach(button => { button.onclick = closeModal; });
  modal.addEventListener("click", event => {
    if (event.target === modal && !writing) closeModal();
  });
  modal.addEventListener("keydown", event => {
    if (event.key === "Escape" && !writing) closeModal();
  });
  const initial = root.querySelector("[data-td-initial]");
  devices = JSON.parse(initial.textContent);
  initial.remove();
  if (Array.isArray(devices)) {
    renderRows();
  } else {
    devices = [];
    loadDevices();
  }
})();
