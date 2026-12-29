/**
 * Agent 详情 — 状态文案 / 时间格式化。
 */
(function (global) {
  "use strict";

  function create(ctx) {
    var esc = ctx.esc;

  function statusMeta(value, kind, item) {
    const raw = String(value || "").trim();
    const status = raw.toUpperCase();
    const severity = String((item && (item.severity || item.level)) || "").trim().toUpperCase();

    if (status === "INTERRUPTED") return { tone: "warn", text: "刷新中断" };
    if (kind === "job") {
      if (["SUCCESS", "DONE", "COMPLETED"].includes(status)) return { tone: "ok", text: "成功" };
      if (["RUNNING", "IN_PROGRESS", "PROCESSING"].includes(status)) return { tone: "info", text: "执行中" };
      if (["PENDING", "QUEUED", "LEASED", "CREATED"].includes(status)) return { tone: "warn", text: "等待中" };
      if (["FAILED", "ERROR"].includes(status)) return { tone: "offline", text: "失败" };
      if (["TIMEOUT"].includes(status)) return { tone: "offline", text: "超时" };
      if (["CANCELED", "CANCELLED"].includes(status)) return { tone: "info", text: "已取消" };
      return { tone: "info", text: "未知" };
    }

    if (kind === "event") {
      if (["RESOLVED", "RECOVERED", "CLOSED", "DONE", "SUCCESS"].includes(status)) return { tone: "ok", text: "已恢复" };
      if (["RUNNING", "IN_PROGRESS", "PROCESSING"].includes(status)) return { tone: "info", text: "处理中" };
      if (["OPEN", "NEW", "ACTIVE", "PENDING"].includes(status)) {
        return { tone: ["CRITICAL", "ERROR"].includes(severity) ? "offline" : "warn", text: "未恢复" };
      }
      if (["FAILED", "ERROR"].includes(status)) return { tone: "offline", text: "失败" };
      if (["WARNING", "WARN"].includes(status)) return { tone: "warn", text: "告警中" };
      return { tone: ["CRITICAL", "ERROR"].includes(severity) ? "offline" : "info", text: "未知" };
    }

    if (kind === "service" || kind === "agent") {
      const probe = String((item && item.probe_status) || "").toUpperCase();
      const runState = String((item && item.run_state) || status || "").trim().toUpperCase();
      const lastAction = String((item && item.last_action) || "").trim().toLowerCase();
      if (runState === "STARTING" || status === "STARTING") {
        return { tone: "info", text: "启动中" };
      }
      if (runState === "STOPPING" || status === "STOPPING") {
        return { tone: "info", text: "停止中" };
      }
      if (probe === "PASS") {
        return { tone: "ok", text: "运行中" };
      }
      if (["ERROR", "FAILED"].includes(runState) || ["ERROR", "FAILED"].includes(status)) {
        if (lastAction === "stop") {
          return { tone: "offline", text: "停止失败" };
        }
        return { tone: "offline", text: "启动失败" };
      }
      if (["STOPPED", "OFFLINE"].includes(runState) || ["STOPPED", "OFFLINE"].includes(status)) {
        return { tone: "offline", text: "已停止" };
      }
      if (["ONLINE", "READY", "RUNNING", "SUCCESS", "PASS", "HEALTHY"].includes(status)) {
        return { tone: "ok", text: "运行中" };
      }
      if (probe === "FAIL") {
        return { tone: "warn", text: "探活失败" };
      }
      if (["ONLINE", "READY", "RUNNING", "SUCCESS"].includes(status)) {
        return { tone: "warn", text: "未知" };
      }
      return { tone: "info", text: "未知" };
    }

    if (["ONLINE", "READY", "RUNNING", "SUCCESS", "PASS", "HEALTHY"].includes(status)) return { tone: "ok", text: "运行中" };
    if (["OFFLINE", "STOPPED"].includes(status)) return { tone: "offline", text: "已停止" };
    if (["DEGRADED", "ERROR", "FAILED", "WARN", "WARNING", "TIMEOUT"].includes(status)) return { tone: "warn", text: "异常" };
    if (["PENDING", "QUEUED", "STARTING", "STOPPING", "RESTARTING"].includes(status)) return { tone: "info", text: "处理中" };
    return { tone: "info", text: "未知" };
  }

  function normalizeStatus(value) {
    return statusMeta(value, "agent").tone;
  }

  function statusText(status) {
    return statusMeta(status, "agent").text;
  }

  function pillClass(status) {
    if (status === "ok") return "agent-state-pill--ok";
    if (status === "offline") return "agent-state-pill--offline";
    if (status === "warn") return "agent-state-pill--warn";
    if (status === "ONLINE") return "agent-state-pill--ok";
    if (status === "OFFLINE") return "agent-state-pill--offline";
    if (status === "WARN") return "agent-state-pill--warn";
    return "agent-state-pill--info";
  }

  function formatLogTime(value, raw) {
    const sources = [String(value || "").trim(), String(raw || "").trim()];
    for (let i = 0; i < sources.length; i += 1) {
      const text = sources[i];
      if (!text) continue;
      const match = text.match(/(\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}(?:\.\d+)?)/);
      if (!match) continue;
      let iso = match[1].replace(" ", "T");
      if (!/Z|[+-]\d{2}:?\d{2}$/.test(iso)) {
        iso += "Z";
      }
      const ms = Date.parse(iso);
      if (Number.isFinite(ms)) {
        return formatDate(iso);
      }
    }
    return String(value || "").trim();
  }

  function formatDate(value) {
    if (!value) return "--";
    const ms = Date.parse(value);
    if (!Number.isFinite(ms)) return String(value);
    const date = new Date(ms);
    const pad = function (num) { return String(num).padStart(2, "0"); };
    return [
      date.getFullYear(),
      pad(date.getMonth() + 1),
      pad(date.getDate()),
    ].join("-") + " " + [pad(date.getHours()), pad(date.getMinutes()), pad(date.getSeconds())].join(":");
  }

  function relativeTime(value) {
    if (!value) return "--";
    const ms = Date.parse(value);
    if (!Number.isFinite(ms)) return String(value);
    const diff = Math.max(0, Math.round((Date.now() - ms) / 1000));
    if (diff < 60) return diff + " 秒前";
    if (diff < 3600) return Math.floor(diff / 60) + " 分钟前";
    if (diff < 86400) return Math.floor(diff / 3600) + " 小时前";
    return Math.floor(diff / 86400) + " 天前";
  }


    return {
      statusMeta: statusMeta,
      normalizeStatus: normalizeStatus,
      statusText: statusText,
      pillClass: pillClass,
      formatLogTime: formatLogTime,
      formatDate: formatDate,
      relativeTime: relativeTime
    };
  }

  global.OpsPlatformAgentStatus = { create: create };
})(window);
