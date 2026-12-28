/**
 * 创建项目 — BaaS 规模档 S/M/L UI。
 * 由 project_list.js 在选择 server_mode / 提交前调用。
 */
(function (global) {
  "use strict";

  var HINTS = {
    S: "推荐：单节点 BaaS + PG；Redis 可选。\nCompose：docker-compose.baas.yml",
    M: "推荐：≥2 API 副本 + Redis + PG 连接池。\nCompose：docker-compose.baas.scale.yml",
    L: "推荐：8～16 API 节点 + Redis 集群 + PG 主从/池化（≤10 万 CCU）。\n详见 docs/runbooks/baas_scale_profiles.md"
  };

  function el(id) {
    return document.getElementById(id);
  }

  function renderHint() {
    var tierEl = el("newProjectCapacityTier");
    var hint = el("newProjectCapacityHint");
    if (!hint) return;
    var tier = tierEl ? String(tierEl.value || "").trim().toUpperCase() : "";
    hint.textContent = HINTS[tier] || (tier ? "" : "选择档位后显示推荐配置摘要");
  }

  function updateVisibility(serverMode) {
    var wrap = el("newProjectCapacityWrap");
    var isBaas = String(serverMode || "") === "casual_baas";
    if (wrap) {
      wrap.hidden = !isBaas;
      wrap.classList.toggle("is-hidden", !isBaas);
    }
    renderHint();
  }

  function reset() {
    var tierEl = el("newProjectCapacityTier");
    if (tierEl) {
      tierEl.selectedIndex = 0;
      tierEl.value = "";
    }
    updateVisibility("");
  }

  function readTier() {
    var tierEl = el("newProjectCapacityTier");
    return tierEl ? String(tierEl.value || "").trim().toUpperCase() : "";
  }

  function validateForCreate(serverMode) {
    if (String(serverMode || "") !== "casual_baas") return "";
    var tier = readTier();
    if (["S", "M", "L"].indexOf(tier) < 0) return "请选择规模档位 S / M / L";
    return "";
  }

  function bind() {
    var tierEl = el("newProjectCapacityTier");
    if (tierEl) tierEl.onchange = renderHint;
  }

  global.ProjectListCapacity = {
    updateVisibility: updateVisibility,
    reset: reset,
    readTier: readTier,
    validateForCreate: validateForCreate,
    bind: bind,
    renderHint: renderHint
  };
})(window);
