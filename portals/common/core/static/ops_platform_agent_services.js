/**
 * Agent 详情 — 服务表 / 工具条 / 控制台 HTML。
 */
(function (global) {
  "use strict";

  function create(ctx) {
    var esc = ctx.esc;
    var formatDate = ctx.formatDate;
    var renderStatusPill = ctx.renderStatusPill;
    var statusMeta = ctx.statusMeta;
    var serviceRows = ctx.serviceRows || function () { return []; };
    var serviceMatchesFocus = ctx.serviceMatchesFocus || function () { return false; };
    var getSelectedServiceIds = ctx.getSelectedServiceIds || function () { return new Set(); };
    var getDetail = ctx.getDetail || function () { return null; };
    var patchDetailServices = ctx.patchDetailServices || function () {};
    var renderAll = ctx.renderAll || function () {};

  function tableMarkup(headers, rows, mode) {
    return "" +
      '<div class="agent-table-shell">' +
        '<table class="agent-table">' +
          "<thead><tr>" + headers.map(function (header) { return "<th>" + esc(header) + "</th>"; }).join("") + "</tr></thead>" +
          "<tbody>" + rows.join("") + "</tbody>" +
        "</table>" +
      "</div>";
  }

  function serviceIsBusy(service) {
    const runState = String((service && service.run_state) || (service && service.status) || "").trim().toUpperCase();
    return runState === "STARTING" || runState === "STOPPING";
  }

  function patchServiceRow(serviceId, patch) {
    var detail = getDetail();
    if (!detail || !Array.isArray(detail.services) || !serviceId) return;
    patchDetailServices(detail.services.map(function (row) {
      if (String(row.service_id || "") !== String(serviceId)) return row;
      const next = Object.assign({}, row, patch || {});
      next.updated_at = new Date().toISOString();
      return next;
    }));
    renderAll({ skipFocusScroll: true });
  }

  function serviceActionButtons(service) {
    const runState = String(service.run_state || service.status || "").trim().toUpperCase();
    const status = statusMeta(service.status || service.run_state, "service", service).tone;
    const busy = serviceIsBusy(service);
    const serviceId = String(service.service_id || "");
    const disabledAttr = busy ? ' disabled aria-disabled="true"' : "";
    const buttons = [
      '<button class="agent-table-action agent-table-action--view" type="button" data-service-action="status" data-service-id="' + esc(serviceId) + '">查看状态</button>',
    ];
    if (status === "ok" && !busy) {
      buttons.push('<button class="agent-table-action agent-table-action--stop" type="button" data-service-action="stop" data-service-id="' + esc(serviceId) + '"' + disabledAttr + '>停止</button>');
      buttons.push('<button class="agent-table-action agent-table-action--restart" type="button" data-service-action="restart" data-service-id="' + esc(serviceId) + '"' + disabledAttr + '>重启</button>');
    } else if (!busy && runState !== "STARTING" && runState !== "STOPPING" && status !== "ok") {
      buttons.push('<button class="agent-table-action agent-table-action--start" type="button" data-service-action="start" data-service-id="' + esc(serviceId) + '"' + disabledAttr + '>启动</button>');
    }
    buttons.push('<button class="agent-table-action agent-table-action--edit" type="button" data-service-action="edit" data-service-id="' + esc(serviceId) + '">编辑</button>');
    buttons.push('<button class="agent-table-action agent-table-action--neutral" type="button" data-service-action="logs" data-service-id="' + esc(serviceId) + '">查看日志</button>');
    return buttons.join("");
  }

  function serviceTableRows() {
    return serviceRows().map(function (service) {
      const serviceId = String(service.service_id || "");
      const focused = serviceMatchesFocus(service);
      const selected = getSelectedServiceIds().has(serviceId);
      const metrics = service.metrics && typeof service.metrics === "object" ? service.metrics : {};
      const cpu = metrics.cpu_percent == null || metrics.cpu_percent === '' ? NaN : Number(metrics.cpu_percent);
      const memMb = metrics.service_memory_mb == null || metrics.service_memory_mb === '' ? NaN : Number(metrics.service_memory_mb);
      return "" +
        '<tr class="' + (focused ? "is-topology-focus" : "") + '" data-service-id="' + esc(serviceId) + '">' +
          '<td><input type="checkbox" data-service-select="' + esc(serviceId) + '"' + (selected ? " checked" : "") + "></td>" +
          "<td><strong>" + esc(service.display_name || serviceId) + "</strong><div class=\"table-sub\">" + esc(serviceId) + "</div></td>" +
          "<td>" + renderStatusPill(service.status || service.run_state, "service", service) + "</td>" +
          "<td>" + esc(service.remote_game_server_port || service.service_port || "--") + "</td>" +
          "<td>" + esc(formatDate(service.updated_at)) + "</td>" +
          "<td>" + esc(Number.isFinite(cpu) ? (Math.round(cpu) + "%") : "--") + "</td>" +
          "<td>" + esc(Number.isFinite(memMb) ? (Math.round(memMb) + "MB") : "--") + "</td>" +
          '<td><div class="agent-table-actions agent-table-actions--wide">' + serviceActionButtons(service) + "</div></td>" +
        "</tr>";
    });
  }

  function serviceToolbar(title) {
    const selectedCount = getSelectedServiceIds().size;
    return "" +
      '<div class="agent-detail-card-head">' +
        "<strong>" + esc(title) + "</strong>" +
        '<div class="agent-detail-toolbar-inline">' +
          '<span class="agent-detail-toolbar-text">已选 ' + esc(selectedCount) + " 项</span>" +
          '<button class="agent-btn agent-btn--outline agent-btn--small" type="button" data-service-toolbar="create">新增服务器</button>' +
          '<button class="agent-btn agent-btn--outline agent-btn--small" type="button" data-service-toolbar="delete">删除服务器</button>' +
        "</div>" +
      "</div>";
  }

  function serviceConsole(title) {
    const rows = serviceTableRows();
    const body = rows.length
      ? tableMarkup(["", "服务名称", "状态", "端口", "最近更新时间", "CPU", "内存", "操作"], rows, "service")
      : '<div class="agent-empty">当前 Agent 暂无服务实例</div>';
    return '<article class="agent-detail-white-card">' + serviceToolbar(title) + '<div class="agent-detail-card-body">' + body + "</div></article>";
  }



    return {
      tableMarkup: tableMarkup,
      serviceIsBusy: serviceIsBusy,
      patchServiceRow: patchServiceRow,
      serviceActionButtons: serviceActionButtons,
      serviceTableRows: serviceTableRows,
      serviceToolbar: serviceToolbar,
      serviceConsole: serviceConsole
    };
  }

  global.OpsPlatformAgentServices = { create: create };
})(window);
