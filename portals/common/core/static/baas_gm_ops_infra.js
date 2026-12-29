/**
 * BaaS GM 运维基建：维护 / 远程配置（KV 主编辑 + 高级 JSON）。
 */
(function (global) {
  "use strict";

  function esc(s) {
    return String(s == null ? "" : s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/"/g, "&quot;");
  }

  function maintenancePanel({api, canEdit, scope}) {
    const el = id => document.getElementById(id);
    const dialog = el("gmConfirm");
    const form = dialog.querySelector("form");
    const failure = dialog.querySelector(".gm-error");
    const notice = el("gmSuccess");
    const error = el("gmMaintError");
    const status = el("gmStatus");
    const environment = el("gmEnvironment");
    const message = el("gmMaintMessage");
    const reason = el("gmReason");
    const ack = el("gmAck");
    const submit = el("gmSubmit");
    const toggle = el("gmMaintSaveBtn");
    let state, draft, trigger, noticeTimer;
    let sequence = 0;
    let suspended = false;
    let previousRevision;
    let reading;
    let busy = false;

    function controls() {
      toggle.disabled = suspended || !state || !canEdit || busy;
      message.readOnly = toggle.disabled || state.enabled;
      el("gmSettings").disabled = el("gmSettingsSave").disabled = toggle.disabled;
      environment.disabled = !state || busy;
      el("gmSettingsRefresh").disabled = el("gmMaintRefreshBtn").disabled = busy;
      reason.disabled = ack.disabled = el("gmCancel").disabled = dialog.querySelector(".gm-close").disabled = busy;
      submit.disabled = suspended || busy || !state || !ack.checked || !reason.value.trim();
    }

    function count() {
      el("gmCount").textContent = `${Array.from(message.value).length} / 120`;
    }

    function render(data, keepDraft = false) {
      state = data;
      const prod = scope.env_key === "production";
      environment.replaceChildren();
      data.choices.forEach(choice => {
        const multiple = data.choices.some(c => c !== choice && c.env_key === choice.env_key);
        const label = multiple ? `${choice.label} · ${choice.service_id}` : choice.label;
        environment.add(new Option(label, choice.service_id, false, choice.service_id === scope.service_id));
      });
      el("gmTier").textContent = prod ? "正式服" : scope.env_key;
      el("gmTier").hidden = false;
      el("gmTier").dataset.tone = prod ? "danger" : "info";
      const target = document.querySelector(".gm-service .gm-environment");
      target.textContent = data.label;
      target.classList.toggle("gm-danger", prod);
      status.dataset.tone = data.enabled ? "warning" : "success";
      status.textContent = data.enabled ? "已暂停写入" : "写入正常";
      toggle.dataset.tone = data.enabled ? "primary" : "danger";
      toggle.querySelector("span").textContent = `${data.enabled ? "恢复" : "暂停"}本服务所有玩家写入`;
      if (!keepDraft) {
        el("gmMaintAllowGm").value = String(data.allow_gm);
        message.value = el("gmSettingsMessage").value = data.message;
        el("gmMaintUntil").value = data.until_unix_ms;
      }
      count();
      controls();
    }

    async function read(signal) {
      const data = await api("/maintenance", {signal});
      const target = item => item.service_id === scope.service_id && item.env_key === scope.env_key;
      if (!target(data) || data.project_id !== scope.project_id || !data.choices?.some(target) ||
          typeof data.enabled !== "boolean" || typeof data.revision !== "string" || !data.label) {
        throw new Error("环境或服务状态无法核实，请重新加载页面");
      }
      return data;
    }

    function unknown(text) {
      state = null;
      notice.hidden = true;
      error.querySelector("span").textContent = text;
      error.hidden = false;
      status.textContent = "状态未知";
      status.dataset.tone = "warning";
      controls();
    }

    async function load(keepRevision) {
      if (busy || suspended) return;
      if (reading) reading.abort();
      reading = new AbortController();
      const current = ++sequence;
      state = null;
      status.textContent = "核实中…";
      status.dataset.tone = "";
      controls();
      try {
        const data = await read(reading.signal);
        if (current !== sequence) return;
        render(data, typeof keepRevision === "string" && data.revision === keepRevision);
        error.hidden = true;
      } catch (err) {
        if (current === sequence) unknown(`读取失败：${err.message}`);
      }
    }

    function prepare(settings) {
      if (!canEdit || !state || busy) return;
      const enabled = settings ? state.enabled : !state.enabled;
      const field = settings ? el("gmSettingsMessage") : message;
      draft = {...scope, enabled, revision: state.revision, confirmed: true};
      if (settings || enabled) {
        field.setCustomValidity(field.value.trim() && Array.from(field.value.trim()).length <= 120
          ? "" : "玩家端维护提示须为 1 至 120 个字符");
        if (!field.reportValidity()) return;
        draft.message = field.value.trim();
      }
      if (settings) {
        if (!el("gmMaintUntil").reportValidity()) return;
        draft.allow_gm = el("gmMaintAllowGm").value === "true";
        draft.until_unix_ms = Number(el("gmMaintUntil").value);
      }
      const action = settings ? "保存维护设置" : toggle.textContent;
      const effect = enabled ? "将无法写入数据，直到手动恢复。" : "将恢复写入数据。";
      el("gmImpact").querySelector("span").textContent = settings
        ? `仅更新维护设置，${state.label}中该服务的写入状态不变。`
        : `${state.label}中该服务的所有玩家${effect}`;
      el("gmConfirmEnv").textContent = `${state.label} · ${el("gmTier").textContent}`;
      el("gmConfirmEnv").classList.toggle("gm-danger", scope.env_key === "production");
      el("gmConfirmTitle").textContent = `确认${action}？`;
      submit.querySelector("span").textContent = `确认${action}`;
      submit.dataset.tone = dialog.dataset.tone = settings ? "settings" : toggle.dataset.tone;
      submit.querySelector("i").hidden = settings;
      trigger = settings ? el("gmSettingsSave") : toggle;
      form.reset();
      failure.hidden = notice.hidden = true;
      controls();
      dialog.showModal();
      reason.focus();
    }

    function success(data) {
      if (suspended) return;
      const action = trigger === toggle ? `已${data.enabled ? "暂停" : "恢复"}所有玩家写入` : "已更新维护设置";
      notice.querySelector("strong").textContent = `${data.label} · ${scope.service_id} ${action}`;
      notice.hidden = false;
      clearTimeout(noticeTimer);
      noticeTimer = setTimeout(() => { notice.hidden = true; }, 8000);
    }

    async function save(event) {
      event.preventDefault();
      if (busy || submit.disabled || !canEdit || !state || !ack.checked || !reason.value.trim()) return;
      const body = {...draft, reason: reason.value.trim()};
      const caption = submit.querySelector("span");
      const previous = caption.textContent;
      busy = true;
      controls();
      failure.hidden = error.hidden = true;
      caption.textContent = "提交并核实中…";
      let actual;
      try {
        const saved = await api("/maintenance", {method: "POST", body: JSON.stringify(body)});
        actual = await read();
        const rows = await api("/maintenance/audit");
        const recorded = rows.some(row => row.revision === saved.revision &&
          row.enabled === body.enabled && row.reason === body.reason && row.project_id === scope.project_id &&
          row.env_key === scope.env_key);
        if (!recorded || !saved.revision || saved.revision === body.revision || saved.revision !== actual.revision ||
            ["enabled", "message", "until_unix_ms", "allow_gm"].some(k => saved[k] !== actual[k] || (k in body && body[k] !== actual[k]))) {
          throw new Error("写入状态与审计记录未能核对，请查看维护记录");
        }
        render(actual);
        dialog.close();
        success(actual);
      } catch (err) {
        let text = `未确认操作结果：${err.message}`;
        try {
          actual = await read();
          const unchanged = actual.revision === body.revision;
          render(actual, unchanged);
          text += `。回读：${status.textContent}。`;
          if (!unchanged) {
            dialog.close();
            error.querySelector("span").textContent = text + "请查看维护记录，避免重复操作。";
            error.hidden = false;
          } else {
            failure.textContent = text + "请重新核对后再提交。";
            failure.hidden = false;
            ack.checked = false;
          }
        } catch (readError) {
          unknown(`${text}。回读失败：${readError.message}`);
          failure.textContent = "操作结果未知，请取消后刷新核实，勿重复提交。";
          failure.hidden = false;
        }
      } finally {
        busy = false;
        caption.textContent = previous;
        controls();
      }
    }

    function bind() {
      window.addEventListener("pagehide", () => {
        suspended = true;
        previousRevision = state?.revision;
        ++sequence;
        reading?.abort();
        clearTimeout(noticeTimer);
        notice.hidden = true;
        if (dialog.open && !busy) dialog.close();
        controls();
      });
      window.addEventListener("pageshow", event => {
        if (!event.persisted || !suspended) return;
        suspended = false;
        if (!busy) load(previousRevision);
      });
      environment.onchange = () => {
        const selected = state?.choices.find(c => c.service_id === environment.value);
        if (!selected || busy) return;
        const url = `/admin/projects/${encodeURIComponent(scope.project_id)}/baas-gm/${encodeURIComponent(selected.service_id)}`;
        environment.value = scope.service_id;
        location.assign(`${url}?env_key=${encodeURIComponent(selected.env_key)}`);
      };
      message.oninput = count;
      el("gmSettingsRefresh").onclick = el("gmMaintRefreshBtn").onclick = load;
      toggle.onclick = () => prepare(false);
      el("gmSettingsSave").onclick = () => prepare(true);
      notice.querySelector(".gm-close").onclick = () => { notice.hidden = true; };
      el("gmCancel").onclick = dialog.querySelector(".gm-close").onclick = () => dialog.close();
      dialog.oncancel = event => { if (busy) event.preventDefault(); };
      dialog.onclose = () => { (trigger.disabled ? el("gmMaintRefreshBtn") : trigger).focus(); };
      form.oninput = controls;
      form.onsubmit = save;
    }

    return {load, bind};
  }

  function create(ctx) {
    const maintenance = maintenancePanel(ctx);
    var api = ctx.api;
    var toast = ctx.toast || function () {};
    var canEdit = !!ctx.canEdit;
    var onAudit = typeof ctx.onAudit === "function" ? ctx.onAudit : function () {};
    var syncing = false;

    function parseValue(raw) {
      var s = String(raw == null ? "" : raw).trim();
      if (s === "true") return true;
      if (s === "false") return false;
      if (s === "null") return null;
      if (s !== "" && !isNaN(Number(s)) && /^-?\d+(\.\d+)?$/.test(s)) return Number(s);
      if ((s.charAt(0) === "{" && s.charAt(s.length - 1) === "}") ||
          (s.charAt(0) === "[" && s.charAt(s.length - 1) === "]")) {
        try { return JSON.parse(s); } catch (e) { return s; }
      }
      return s;
    }

    function displayValue(v) {
      if (typeof v === "object" && v !== null) return JSON.stringify(v);
      if (v === true || v === false || v === null) return String(v);
      return v == null ? "" : String(v);
    }

    function readKvPayload() {
      var host = document.getElementById("gmRcKv");
      var out = {};
      if (!host) return out;
      host.querySelectorAll(".baas-rc-row").forEach(function (row) {
        var k = ((row.querySelector("[data-rc-key]") || {}).value || "").trim();
        var v = (row.querySelector("[data-rc-val]") || {}).value;
        if (!k) return;
        out[k] = parseValue(v);
      });
      return out;
    }

    function writePayloadToTa(obj) {
      var ta = document.getElementById("gmRcPayload");
      if (!ta) return;
      syncing = true;
      ta.value = JSON.stringify(obj || {}, null, 2);
      syncing = false;
    }

    function renderKv(obj) {
      var host = document.getElementById("gmRcKv");
      if (!host) return;
      var keys = Object.keys(obj || {});
      if (!keys.length) {
        host.innerHTML = '<div class="baas-tel-empty">暂无配置键，点击「添加键」或在高级 JSON 中粘贴。</div>';
        return;
      }
      host.innerHTML = keys.map(function (k) {
        return (
          '<div class="baas-rc-row">' +
          '<input type="text" data-rc-key value="' + esc(k) + '" placeholder="key"' + (canEdit ? "" : " disabled") + ">" +
          '<input type="text" data-rc-val value="' + esc(displayValue(obj[k])) + '" placeholder="value"' + (canEdit ? "" : " disabled") + ">" +
          (canEdit
            ? '<button type="button" class="pm-btn pm-btn--compact" data-rc-del aria-label="删除">删</button>'
            : "") +
          "</div>"
        );
      }).join("");
      host.querySelectorAll("[data-rc-del]").forEach(function (btn) {
        btn.onclick = function () {
          btn.closest(".baas-rc-row").remove();
          writePayloadToTa(readKvPayload());
        };
      });
      host.querySelectorAll("[data-rc-key], [data-rc-val]").forEach(function (inp) {
        inp.onchange = function () { writePayloadToTa(readKvPayload()); };
        inp.onblur = function () { writePayloadToTa(readKvPayload()); };
      });
    }

    function syncTaToKv() {
      if (syncing) return;
      var ta = document.getElementById("gmRcPayload");
      if (!ta) return;
      try {
        var obj = JSON.parse(ta.value || "{}");
        if (obj && typeof obj === "object" && !Array.isArray(obj)) renderKv(obj);
      } catch (e) { /* keep editing */ }
    }

    async function loadRemoteConfig() {
      var d = await api("/remote-config");
      var meta = document.getElementById("gmRcMeta");
      if (meta) {
        meta.innerHTML =
          '<span class="baas-kpi-chip">version <b>' + esc(d.version) + "</b></span>" +
          '<span class="baas-kpi-chip">更新 <b>' + esc(d.updated_at || "-") + "</b></span>" +
          '<span class="baas-kpi-chip">操作者 <b>' + esc(d.updated_by || "-") + "</b></span>";
      }
      var payload = d.payload || {};
      renderKv(payload);
      writePayloadToTa(payload);
    }

    function onPane(paneId) {
      if (paneId === "maintenance" || paneId === "settings") return maintenance.load();
      if (paneId === "remoteconfig") return loadRemoteConfig();
      return Promise.resolve();
    }

    function bind() {
      maintenance.bind();
      var rcRefresh = document.getElementById("gmRcRefreshBtn");
      if (rcRefresh) {
        rcRefresh.onclick = function () {
          loadRemoteConfig().catch(function (e) { toast(e.message, "error"); });
        };
      }
      var addRow = document.getElementById("gmRcAddRow");
      if (addRow) {
        addRow.onclick = function () {
          if (!canEdit) return;
          var obj = readKvPayload();
          var i = 1;
          var key = "new_key";
          while (Object.prototype.hasOwnProperty.call(obj, key)) {
            key = "new_key_" + i;
            i += 1;
          }
          obj[key] = "";
          renderKv(obj);
          writePayloadToTa(obj);
        };
      }
      var ta = document.getElementById("gmRcPayload");
      if (ta) {
        ta.onchange = syncTaToKv;
        ta.onblur = syncTaToKv;
      }
      var rcSave = document.getElementById("gmRcSaveBtn");
      if (rcSave) {
        rcSave.onclick = function () {
          if (!canEdit) return;
          var payload = readKvPayload();
          var raw = (document.getElementById("gmRcPayload") || {}).value || "";
          if (raw.trim()) {
            try {
              var fromTa = JSON.parse(raw);
              if (fromTa && typeof fromTa === "object" && !Array.isArray(fromTa)) payload = fromTa;
            } catch (err) {
              toast("高级 JSON 无效", "error");
              return;
            }
          }
          api("/remote-config", { method: "PUT", body: JSON.stringify({ payload: payload }) })
            .then(function (d) {
              toast("远程配置已保存 v" + (d.version || ""), "success");
              loadRemoteConfig();
              onAudit();
            })
            .catch(function (e) { toast(e.message, "error"); });
        };
      }
    }

    return { onPane: onPane, bind: bind };
  }

  global.BaasGmOpsInfra = { create: create };
})(window);
