/**
 * Agent 详情 — jobs / events / audits / traces / config 表格行。
 */
(function (global) {
  "use strict";

  function create(ctx) {
    var esc = ctx.esc;
    var serviceRows = ctx.serviceRows;
    var getDetail = ctx.getDetail || function () { return {}; };
    var formatDate = ctx.formatDate;
    var renderStatusPill = ctx.renderStatusPill;

    function jobsRows() {
      const jobs = Array.isArray((getDetail() || {}).jobs) ? (getDetail() || {}).jobs : [];
      if (!jobs.length) {
        return ['<tr><td colspan="4">暂无任务记录</td></tr>'];
      }
      return jobs.slice(0, 10).map(function (item) {
        const name = item.title || item.action || item.action_type || item.target || item.ticket_id || "任务";
        return "" +
          "<tr>" +
            "<td>" + esc(name) + "</td>" +
            "<td>" + renderStatusPill(item.status || item.state || item.result, "job", item) + "</td>" +
            "<td>" + esc(formatDate(item.updated_at || item.created_at || item.time || item.timestamp)) + "</td>" +
            "<td>" + esc(item.user || item.operator || item.requested_by || item.approver || "系统") + "</td>" +
          "</tr>";
      });
    }

    function looksMojibake(value) {
      const text = String(value || "");
      if (!text) return false;
      return /\uFFFD/.test(text) || /[À-ÿ]{3,}/.test(text) || /[鏂鍛鐘绗璇鎺屾惧垎缁悊缃戠姸鑺]/.test(text);
    }

    function extractActionFromEvent(item) {
      const explicit = String(item.action_type || item.action || "").trim().toLowerCase();
      if (explicit) return explicit;
      const title = String(item.title || "");
      const message = String(item.message || item.details || "");
      const titleMatch = title.match(/:\s*([a-z_]+)\s*$/i);
      if (titleMatch) return String(titleMatch[1] || "").toLowerCase();
      const messageMatch = message.match(/action(?:_type)?=([a-z_]+)/i);
      if (messageMatch) return String(messageMatch[1] || "").toLowerCase();
      return "";
    }

    function extractTargetFromEvent(item) {
      const explicit = String(item.target || item.desired_service_id || item.service_id || item.node_id || "").trim();
      if (explicit) return explicit;
      const message = String(item.message || item.details || "");
      const targetMatch = message.match(/target=([^;]+)/i) || message.match(/service(?:_id)?=([^;]+)/i) || message.match(/node=([^;]+)/i);
      return targetMatch ? String(targetMatch[1] || "").trim() : "";
    }

    function humanizeEvent(item) {
      const action = extractActionFromEvent(item);
      const target = extractTargetFromEvent(item);
      if (action === "log_tail" || action === "logs") return "服务日志拉取任务" + (target ? "：" + target : "");
      if (action === "status") return "服务状态检查任务" + (target ? "：" + target : "");
      if (action === "health_check" || action === "probe") return "服务探测任务" + (target ? "：" + target : "");
      if (action === "start") return "服务启动任务" + (target ? "：" + target : "");
      if (action === "stop") return "服务停止任务" + (target ? "：" + target : "");
      if (action === "restart") return "服务重启任务" + (target ? "：" + target : "");
      const title = String(item.title || "").trim();
      const message = String(item.message || item.details || "").trim();
      if (title && !looksMojibake(title)) return title;
      if (message && !looksMojibake(message)) return message;
      if (target) return "告警事件：" + target;
      return "告警事件";
    }

    function eventRows() {
      const events = Array.isArray((getDetail() || {}).events) ? (getDetail() || {}).events : [];
      if (!events.length) {
        return ['<tr><td colspan="4">暂无告警事件</td></tr>'];
      }
      return events.slice(0, 10).map(function (item) {
        const severityMap = { critical: "严重", error: "严重", warning: "警告", warn: "警告", info: "提示" };
        const severity = String(item.severity || item.level || "info").toLowerCase();
        const content = humanizeEvent(item);
        return "" +
          "<tr>" +
            '<td class="agent-event-level" data-level="' + esc(severity) + '">' + esc(severityMap[severity] || "提示") + "</td>" +
            "<td>" + esc(content) + "</td>" +
            "<td>" + esc(formatDate(item.time || item.updated_at || item.timestamp)) + "</td>" +
            "<td>" + renderStatusPill(item.status || item.state || "open", "event", item) + "</td>" +
          "</tr>";
      });
    }

    function auditRows() {
      const audits = Array.isArray((getDetail() || {}).audits) ? (getDetail() || {}).audits : [];
      if (!audits.length) {
        return ['<tr><td colspan="4">暂无审计日志</td></tr>'];
      }
      return audits.slice(0, 12).map(function (item) {
        return "" +
          "<tr>" +
            "<td>" + esc(item.action || "审计操作") + "</td>" +
            "<td>" + esc(item.details || item.message || "-") + "</td>" +
            "<td>" + esc(formatDate(item.timestamp || item.updated_at || item.time)) + "</td>" +
            "<td>" + esc(item.user || item.operator || "admin") + "</td>" +
          "</tr>";
      });
    }

    function traceRows() {
      const traces = Array.isArray((getDetail() || {}).traces) ? (getDetail() || {}).traces : [];
      if (!traces.length) {
        return ['<tr><td colspan="4">暂无操作日志</td></tr>'];
      }
      return traces.slice(0, 12).map(function (item) {
        return "" +
          "<tr>" +
            "<td>" + esc(item.action_type || item.action || "动作") + "</td>" +
            "<td>" + esc(item.target || item.desired_service_id || item.trace_id || "-") + "</td>" +
            "<td>" + esc(formatDate(item.updated_at || item.created_at || item.time)) + "</td>" +
            "<td>" + esc(item.status || item.state || "-") + "</td>" +
          "</tr>";
      });
    }

    function configList() {
      const detail = getDetail() || {};
      const config = detail.config || {};
      const transport = config.transport || {};
      const policy = config.policy || {};
      const agent = detail.agent || {};
      const items = [
        ["Agent 配置版本", agent.version || "-"],
        ["配置模式", transport.mode || "-"],
        ["鉴权模式", transport.local_auth_mode || "-"],
        ["注册来源", agent.registration_origin || "-"],
        ["拓扑关系", agent.topology_relation || "-"],
        ["服务总数", String(serviceRows().length)],
        ["最后更新时间", formatDate(agent.updated_at || agent.last_seen)],
        ["策略来源", policy.updated_at ? "策略已下发" : "手动维护"],
        ["描述", agent.desc || "-"],
      ];
      return '<div class="agent-config-list">' + items.map(function (row) {
        return "<span>" + esc(row[0]) + "</span><strong>" + esc(row[1]) + "</strong>";
      }).join("") + "</div>";
    }


    return {
      jobsRows: jobsRows,
      eventRows: eventRows,
      auditRows: auditRows,
      traceRows: traceRows,
      configList: configList
    };
  }

  global.OpsPlatformAgentTables = { create: create };
})(window);
