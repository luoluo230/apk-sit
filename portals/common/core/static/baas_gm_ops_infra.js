/**
 * BaaS GM 运维基建：维护 / 远程配置（KV 主编辑 + 高级 JSON）。
 */
(function (global) {
  "use strict";

  function esc(s) {
    return String(s == null ? "" : s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/"/g, "&quot;");
  }

  function create(ctx) {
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

    async function loadMaintenance() {
      var d = await api("/maintenance");
      var en = document.getElementById("gmMaintEnabled");
      var ag = document.getElementById("gmMaintAllowGm");
      var msg = document.getElementById("gmMaintMessage");
      var until = document.getElementById("gmMaintUntil");
      if (en) en.value = d.enabled ? "true" : "false";
      if (ag) ag.value = d.allow_gm === false ? "false" : "true";
      if (msg) msg.value = d.message || "";
      if (until) until.value = d.until_unix_ms || 0;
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
      if (paneId === "maintenance") return loadMaintenance();
      if (paneId === "remoteconfig") return loadRemoteConfig();
      return Promise.resolve();
    }

    function bind() {
      var maintRefresh = document.getElementById("gmMaintRefreshBtn");
      if (maintRefresh) {
        maintRefresh.onclick = function () {
          loadMaintenance().catch(function (e) { toast(e.message, "error"); });
        };
      }
      var maintSave = document.getElementById("gmMaintSaveBtn");
      if (maintSave) {
        maintSave.onclick = function () {
          if (!canEdit) return;
          api("/maintenance", {
            method: "POST",
            body: JSON.stringify({
              enabled: document.getElementById("gmMaintEnabled").value === "true",
              allow_gm: document.getElementById("gmMaintAllowGm").value !== "false",
              message: document.getElementById("gmMaintMessage").value.trim(),
              until_unix_ms: Number(document.getElementById("gmMaintUntil").value || 0)
            })
          }).then(function () {
            toast("维护设置已保存", "success");
            loadMaintenance();
            onAudit();
          }).catch(function (e) { toast(e.message, "error"); });
        };
      }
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
