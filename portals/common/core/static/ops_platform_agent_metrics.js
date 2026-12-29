/**
 * Agent 详情 — 指标摘要与拓扑焦点选择。
 */
(function (global) {
  "use strict";

  function create(ctx) {
    var getState = ctx.getState || function () { return {}; };
    var renderAll = function () { return ctx.renderAll.apply(null, arguments); };
  function metricValue(key) {
    const detail = getState().detail || {};
    const control = detail.agent && detail.agent.metrics && detail.agent.metrics.control
      ? detail.agent.metrics.control
      : (detail.agent && detail.agent.metrics) || {};
    const overview = detail.overview || {};
    const useLiveMetrics = !!(detail.agent && detail.agent.metrics_live);
    const direct = useLiveMetrics && control[key] != null && control[key] !== '' ? Number(control[key]) : NaN;
    if (Number.isFinite(direct)) return Math.max(0, Math.round(direct));
    const fallback = useLiveMetrics && overview[key] != null && overview[key] !== '' ? Number(overview[key]) : NaN;
    if (Number.isFinite(fallback)) return Math.max(0, Math.round(fallback));
    return null;
  }

  function metricPercent(key) {
    const value = metricValue(key);
    return value == null ? "--" : String(value);
  }

  function agentStatus() {
    if (getState().refreshInterrupted) return "INTERRUPTED";
    const detail = getState().detail || {};
    return String((detail.overview || {}).status || (detail.agent || {}).effective_status || (detail.agent || {}).status || "UNKNOWN").toUpperCase();
  }

  function summaryNumbers() {
    const detail = getState().detail || {};
    const overview = detail.overview || {};
    const services = detail.service_summary || {};
    const node = detail.node || {};
    const agent = detail.agent || {};
    return {
      healthyRatio: overview.healthy_ratio == null ? "--" : String(overview.healthy_ratio) + "%",
      cpuPercent: metricPercent("cpu_percent"),
      memPercent: metricPercent("mem_percent"),
      diskPercent: metricPercent("disk_percent"),
      onlineServices: Number(services.online || 0),
      stoppedServices: Number(services.stopped || 0),
      abnormalServices: Number(services.abnormal || 0),
      totalServices: Number(services.total || 0),
      currentAlerts: Number(overview.current_alerts || 0),
      resolvedAlerts: Number(overview.resolved_alerts || 0),
      gateway: String(node.name || node.id || "--"),
      ip: String(agent.host_ip || agent.host_name || "--"),
      port: String(agent.remote_game_server_port || agent.port || "--"),
    };
  }

  function serviceRows() {
    return Array.isArray((getState().detail || {}).services) ? getState().detail.services : [];
  }

  function serviceMatchesFocus(service) {
    if (!getState().topologyFocusActive || !getState().focusServiceId || !service) return false;
    return String(service.service_id || "") === getState().focusServiceId;
  }

  function applyServiceFocusSelection() {
    if (!getState().focusServiceKey || getState().focusApplied || getState().topologyFocusDismissed) return;
    const match = serviceRows().find(function (service) {
      const key = getState().focusServiceKey;
      const serviceId = String(service.service_id || "");
      const nodeId = String(service.node_id || "");
      return key === serviceId || key === nodeId;
    });
    if (!match) return;
    const serviceId = String(match.service_id || "");
    if (!serviceId) return;
    getState().selectedServiceIds.add(serviceId);
    getState().focusServiceId = serviceId;
    getState().topologyFocusActive = true;
    getState().focusApplied = true;
  }

  function clearTopologyFocusSelection() {
    if (!getState().topologyFocusActive) return;
    if (getState().focusServiceId) getState().selectedServiceIds.delete(getState().focusServiceId);
    getState().focusServiceId = "";
    getState().topologyFocusActive = false;
    getState().topologyFocusDismissed = true;
    renderAll({ skipFocusScroll: true });
  }

  function scrollFocusedServiceRowIntoView() {
    const key = getState().focusServiceId || getState().focusServiceKey;
    if (!key) return;
    window.requestAnimationFrame(function () {
      const row = document.querySelector('.agent-table tbody tr.is-topology-focus[data-service-id="' + key + '"]')
        || document.querySelector(".agent-table tbody tr.is-topology-focus");
      if (row) row.scrollIntoView({ block: "center", behavior: "smooth" });
    });
  }

  function selectedServices() {
    return serviceRows().filter(function (service) {
      return getState().selectedServiceIds.has(String(service.service_id || ""));
    });
  }

  function primaryMemberAgentId() {
    const detail = getState().detail || {};
    const memberIds = Array.isArray(detail.member_agent_ids) ? detail.member_agent_ids : [];
    return String(memberIds[0] || (detail.agent || {}).agent_id || getState().agentId || "");
  }


    return {
      metricValue: metricValue,
      metricPercent: metricPercent,
      agentStatus: agentStatus,
      summaryNumbers: summaryNumbers,
      serviceRows: serviceRows,
      serviceMatchesFocus: serviceMatchesFocus,
      applyServiceFocusSelection: applyServiceFocusSelection,
      clearTopologyFocusSelection: clearTopologyFocusSelection,
      scrollFocusedServiceRowIntoView: scrollFocusedServiceRowIntoView,
      selectedServices: selectedServices,
      primaryMemberAgentId: primaryMemberAgentId
    };
  }

  global.OpsPlatformAgentMetrics = { create: create };
})(window);
