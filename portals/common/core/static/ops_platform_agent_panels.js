/**
 * Agent 详情 — overview / device / metrics / tab 面板 HTML。
 */
(function (global) {
  "use strict";

  function create(ctx) {
    var state = ctx.state;
    var esc = ctx.esc;
    var formatDate = ctx.formatDate;
    var relativeTime = ctx.relativeTime;
    var summaryNumbers = ctx.summaryNumbers;
    var lineChartData = ctx.lineChartData;
    var chartMarkup = ctx.chartMarkup;
    var statusText = ctx.statusText;
    var agentStatus = ctx.agentStatus;
    var serviceConsole = ctx.serviceConsole;
    var tableMarkup = ctx.tableMarkup;
    var traceRows = ctx.traceRows;
    var jobsRows = ctx.jobsRows;
    var eventRows = ctx.eventRows;
    var auditRows = ctx.auditRows;
    var configList = ctx.configList;
    var getDetail = ctx.getDetail || function () { return {}; };

  function percentage(value) {
    return value === "--" ? "--" : esc(value) + "%";
  }

  function overviewMarkup() {
    const summary = summaryNumbers();
    const charts = lineChartData();
    return "" +
      '<div class="agent-detail-summary-grid">' +
        '<article class="agent-detail-summary-card">' +
          '<div class="agent-detail-summary-title">Agent 状态</div>' +
          '<div class="agent-detail-summary-status" data-tone="' + ctx.normalizeStatus(agentStatus()) + '">' + esc(statusText(agentStatus())) + "</div>" +
          '<div class="agent-detail-summary-foot"><span>健康度</span><strong>' + esc(summary.healthyRatio) + "</strong></div>" +
        "</article>" +
        '<article class="agent-detail-summary-card">' +
          '<div class="agent-detail-summary-title">系统资源</div>' +
          '<div class="agent-detail-resource-grid">' +
            "<div><span>CPU</span><strong>" + percentage(summary.cpuPercent) + "</strong></div>" +
            "<div><span>内存</span><strong>" + percentage(summary.memPercent) + "</strong></div>" +
            "<div><span>磁盘</span><strong>" + percentage(summary.diskPercent) + "</strong></div>" +
          "</div>" +
        "</article>" +
        '<article class="agent-detail-summary-card">' +
          '<div class="agent-detail-summary-title">连接信息</div>' +
          '<div class="agent-detail-kv"><span>网关</span><strong>' + esc(summary.gateway) + '</strong><span>IP</span><strong>' + esc(summary.ip) + '</strong><span>端口</span><strong>' + esc(summary.port) + "</strong></div>" +
        "</article>" +
        '<article class="agent-detail-summary-card">' +
          '<div class="agent-detail-summary-title">服务健康</div>' +
          '<div class="agent-detail-kv"><span>在线服务</span><strong>' + esc(summary.onlineServices) + '</strong><span>已停止</span><strong>' + esc(summary.stoppedServices) + '</strong><span>异常服务</span><strong>' + esc(summary.abnormalServices) + '</strong><span>服务总数</span><strong>' + esc(summary.totalServices) + "</strong></div>" +
        "</article>" +
        '<article class="agent-detail-summary-card">' +
          '<div class="agent-detail-summary-title">告警事件</div>' +
          '<div class="agent-detail-kv"><span>当前告警</span><strong>' + esc(summary.currentAlerts) + '</strong><span>已恢复</span><strong>' + esc(summary.resolvedAlerts) + '</strong><span>未确认</span><strong>' + esc(Math.max(0, summary.currentAlerts - summary.resolvedAlerts)) + "</strong></div>" +
        "</article>" +
      "</div>" +
      '<div class="agent-detail-main-grid">' +
        serviceConsole("服务与进程") +
        '<article class="agent-detail-white-card">' +
          '<div class="agent-detail-card-head"><strong>监控指标（最近 1 小时）</strong><span>' + samplingLabel() + '</span></div>' +
          '<div class="agent-detail-card-body">' +
            '<div class="agent-chart-grid">' +
              chartMarkup("CPU 使用率 (%)", "#2f6bff", charts.cpu, summary.cpuPercent) +
              chartMarkup("内存使用率 (%)", "#16c47f", charts.mem, summary.memPercent) +
              chartMarkup("磁盘使用率 (%)", "#8e4ef8", charts.disk, summary.diskPercent) +
            "</div>" +
          "</div>" +
        "</article>" +
      "</div>" +
      '<div class="agent-detail-bottom-grid">' +
        '<article class="agent-detail-white-card"><div class="agent-detail-card-head"><strong>近期任务</strong><button class="agent-detail-link-button" type="button" data-jump-tab="jobs">查看更多</button></div><div class="agent-detail-card-body">' +
          tableMarkup(["任务名称", "状态", "执行时间", "执行人"], jobsRows()) +
        "</div></article>" +
        '<article class="agent-detail-white-card"><div class="agent-detail-card-head"><strong>告警事件</strong><button class="agent-detail-link-button" type="button" data-jump-tab="events">查看更多</button></div><div class="agent-detail-card-body">' +
          tableMarkup(["级别", "告警内容", "时间", "状态"], eventRows()) +
        "</div></article>" +
        '<article class="agent-detail-white-card"><div class="agent-detail-card-head"><strong>配置信息</strong><button class="agent-detail-link-button" type="button" data-jump-tab="config">管理配置</button></div><div class="agent-detail-card-body">' +
          configList() +
        "</div></article>" +
      "</div>" +
      systemFooter();
  }

  function systemFooter() {
    const agent = (getDetail() || {}).agent || {};
    const footer = [
      "系统信息",
      "操作系统: " + String(agent.os || "--"),
      "架构: " + String(agent.arch || "--"),
      "最近心跳: " + relativeTime(agent.last_seen),
      "安装时间: " + formatDate(agent.install_time),
      "最后更新时间: " + formatDate(agent.updated_at || agent.last_seen),
      "Agent ID: " + String(agent.agent_id || state.agentId),
    ];
    return '<div class="agent-system-footer">' + footer.map(function (item, index) {
      return index === 0 ? ("<strong>" + esc(item) + "</strong>") : ("<span>" + esc(item) + "</span>");
    }).join("") + "</div>";
  }

  function deviceMarkup() {
    const detail = getDetail() || {};
    const agent = detail.agent || {};
    const node = detail.node || {};
    return "" +
      '<div class="agent-detail-two-col">' +
        '<article class="agent-detail-info-card">' +
          '<div class="agent-detail-card-head"><strong>设备基础信息</strong></div>' +
          '<div class="agent-detail-info-grid">' +
            "<span>Agent ID</span><strong>" + esc(agent.agent_id || state.agentId) + "</strong>" +
            "<span>设备 ID</span><strong>" + esc(agent.device_id || "-") + "</strong>" +
            "<span>IP 地址</span><strong>" + esc(agent.host_ip || agent.host_name || "-") + "</strong>" +
            "<span>所属项目</span><strong>" + esc(agent.project_id || state.projectId || "-") + "</strong>" +
            "<span>区域 / 可用区</span><strong>" + esc((agent.region || "-") + " / " + (agent.zone || "-")) + "</strong>" +
            "<span>版本</span><strong>" + esc(agent.version || "-") + "</strong>" +
          "</div>" +
        "</article>" +
        '<article class="agent-detail-info-card">' +
          '<div class="agent-detail-card-head"><strong>节点映射信息</strong></div>' +
          '<div class="agent-detail-info-grid">' +
            "<span>拓扑节点</span><strong>" + esc(node.id || agent.node_id || "-") + "</strong>" +
            "<span>节点名称</span><strong>" + esc(node.name || "-") + "</strong>" +
            "<span>成员 Agent</span><strong>" + esc((detail.member_agent_ids || []).join(", ") || "-") + "</strong>" +
            "<span>成员节点</span><strong>" + esc((detail.member_node_ids || []).join(", ") || "-") + "</strong>" +
            "<span>探测状态</span><strong>" + esc(agent.probe_status || "-") + "</strong>" +
            "<span>最后心跳</span><strong>" + esc(relativeTime(agent.last_seen)) + "</strong>" +
          "</div>" +
        "</article>" +
      "</div>";
  }

  function samplingLabel() {
    const detail = getDetail() || {};
    if (detail.agent && detail.agent.metrics_live) return "实时采样";
    return (detail.metrics_history || {}).has_history ? "历史采样" : "暂无实时采样";
  }

  function metricsMarkup() {
    const charts = lineChartData();
    const summary = summaryNumbers();
    return '<article class="agent-detail-white-card"><div class="agent-detail-card-head"><strong>监控指标（最近 1 小时）</strong><span>' + samplingLabel() + '</span></div><div class="agent-detail-card-body"><div class="agent-chart-grid">' +
      chartMarkup("CPU 使用率 (%)", "#2f6bff", charts.cpu, summary.cpuPercent) +
      chartMarkup("内存使用率 (%)", "#16c47f", charts.mem, summary.memPercent) +
      chartMarkup("磁盘使用率 (%)", "#8e4ef8", charts.disk, summary.diskPercent) +
      "</div></div></article>";
  }

  function logsMarkup() {
    return '<article class="agent-detail-white-card"><div class="agent-detail-card-head"><strong>操作日志</strong></div><div class="agent-detail-card-body">' +
      tableMarkup(["动作", "目标", "时间", "状态"], traceRows()) +
      "</div></article>";
  }

  function jobsMarkup() {
    return '<article class="agent-detail-white-card"><div class="agent-detail-card-head"><strong>任务历史</strong></div><div class="agent-detail-card-body">' +
      tableMarkup(["任务名称", "状态", "执行时间", "执行人"], jobsRows()) +
      "</div></article>";
  }

  function eventsMarkup() {
    return '<article class="agent-detail-white-card"><div class="agent-detail-card-head"><strong>告警事件</strong></div><div class="agent-detail-card-body">' +
      tableMarkup(["级别", "告警内容", "时间", "状态"], eventRows()) +
      "</div></article>";
  }

  function auditMarkup() {
    return '<article class="agent-detail-white-card"><div class="agent-detail-card-head"><strong>审计日志</strong></div><div class="agent-detail-card-body">' +
      tableMarkup(["动作", "内容", "时间", "操作人"], auditRows()) +
      "</div></article>";
  }

  function configMarkup() {
    const detail = getDetail() || {};
    const config = detail.config || {};
    const rows = Object.keys(config).map(function (k) {
      const v = config[k];
      const text = typeof v === "object" && v !== null ? JSON.stringify(v) : String(v);
      return "<tr><th>" + esc(k) + "</th><td>" + esc(text) + "</td></tr>";
    }).join("");
    return "" +
      '<div class="agent-detail-two-col">' +
        '<article class="agent-detail-info-card">' +
          '<div class="agent-detail-card-head"><strong>配置摘要</strong></div>' +
          '<div class="agent-detail-card-body">' + configList() + "</div>" +
        "</article>" +
        '<article class="agent-detail-info-card">' +
          '<div class="agent-detail-card-head"><strong>当前配置回执</strong></div>' +
          '<div class="agent-detail-card-body">' +
            (rows
              ? '<table class="agent-detail-kv"><tbody>' + rows + "</tbody></table>"
              : '<div class="agent-detail-empty">暂无配置字段</div>') +
            '<details class="agent-detail-raw"><summary>原始 JSON</summary><pre class="agent-detail-code">' +
            esc(JSON.stringify(config, null, 2)) + "</pre></details>" +
          "</div>" +
        "</article>" +
      "</div>";
  }


    return {
      overviewMarkup: overviewMarkup,
      systemFooter: systemFooter,
      deviceMarkup: deviceMarkup,
      metricsMarkup: metricsMarkup,
      logsMarkup: logsMarkup,
      jobsMarkup: jobsMarkup,
      eventsMarkup: eventsMarkup,
      auditMarkup: auditMarkup,
      configMarkup: configMarkup
    };
  }

  global.OpsPlatformAgentPanels = { create: create };
})(window);
