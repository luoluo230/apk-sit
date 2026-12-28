/**
 * 版本工作台 — 纯标签 / ID 工具（无 DOM 状态）。
 */
(function (global) {
  "use strict";

  var ENV_LABELS = {
    development: "开发环境",
    testing: "测试环境",
    staging: "预发环境",
    production: "生产环境"
  };
  var STATUS_LABELS = {
    active: "有效",
    testing: "测试中",
    draft: "草稿",
    disabled: "失效",
    archived: "归档"
  };
  var GROUP_MODE_LABELS = { general: "通用", commercial: "商业化" };
  var RELEASE_STATUS_LABELS = {
    draft: "草稿",
    building: "构建中",
    artifacts_ready: "产物就绪",
    precheck_failed: "预检失败",
    ready: "待发布",
    awaiting_approval: "待审批",
    approved: "已审批",
    published: "已发布"
  };
  var RELEASE_CONTINUE_STATUSES = {
    artifacts_ready: 1,
    precheck_failed: 1,
    ready: 1,
    awaiting_approval: 1,
    approved: 1,
    published: 1
  };

  function esc(v) {
    return String(v == null ? "" : v).replace(/[&<>"']/g, function (c) {
      return ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c];
    });
  }

  function bareVersionId(value) {
    return String(value || "").split("::").pop();
  }

  function versionIdsMatch(a, b) {
    var left = String(a || "").trim();
    var right = String(b || "").trim();
    if (!left || !right) return false;
    return left === right || bareVersionId(left) === bareVersionId(right);
  }

  function normalizedEnv(row) {
    var stageMap = { dev: "development", test: "testing", staging: "staging", production: "production" };
    return (row && (row.env_key || stageMap[row.stage] || row.stage)) || "development";
  }

  function isMinimalEnv(row) {
    return ["development", "testing"].indexOf(normalizedEnv(row)) >= 0;
  }

  global.ProjectVersionsWorkspaceLabels = {
    ENV_LABELS: ENV_LABELS,
    STATUS_LABELS: STATUS_LABELS,
    GROUP_MODE_LABELS: GROUP_MODE_LABELS,
    RELEASE_STATUS_LABELS: RELEASE_STATUS_LABELS,
    RELEASE_CONTINUE_STATUSES: RELEASE_CONTINUE_STATUSES,
    esc: esc,
    bareVersionId: bareVersionId,
    versionIdsMatch: versionIdsMatch,
    normalizedEnv: normalizedEnv,
    isMinimalEnv: isMinimalEnv
  };
})(window);
