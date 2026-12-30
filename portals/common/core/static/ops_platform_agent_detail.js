(function () {
  const root = document.querySelector(".agent-detail-page");
  if (!root || !window.OpsApi) return;

  const urlParams = new URLSearchParams(window.location.search);

  const state = {
    projectId: String(root.dataset.projectId || ""),
    envKey: String(root.dataset.envKey || urlParams.get("env_key") || ""),
    agentId: String(root.dataset.agentId || ""),
    activeTab: urlParams.get("tab") || "overview",
    focusServiceKey: String(urlParams.get("node_id") || urlParams.get("service_id") || "").trim(),
    focusServiceId: "",
    focusApplied: false,
    topologyFocusActive: false,
    topologyFocusDismissed: false,
    detail: null,
    selectedServiceIds: new Set(),
    pendingConfirm: null,
    serviceFormMode: "create",
    serviceFormAgentId: "",
    refreshTimer: null,
    loading: false,
    logViewer: {
      serviceId: "",
      serviceName: "",
      level: "all",
      query: "",
      sinceOffset: 0,
      timer: null,
      autoRefresh: true,
      currentSession: true,
      hideLifecycle: true,
      mode: "logs",
    },
    loadedSections: new Set(["overview", "services"]),
    tabLoading: false,
  };

  const TAB_INCLUDE_MAP = {
    metrics: "metrics",
    jobs: "jobs",
    events: "events",
    audit: "audits",
    config: "config",
    device: "node",
    logs: "events",
  };

  const nodes = {
    flash: document.getElementById("detailFlash"),
    loading: document.getElementById("detailLoading"),
    name: document.getElementById("detailAgentName"),
    status: document.getElementById("detailStatusPill"),
    meta: document.getElementById("detailMetaLine"),
    tabs: Array.from(document.querySelectorAll(".agent-detail-tab")),
    panels: Array.from(document.querySelectorAll(".agent-detail-panel")),
    moreMenu: document.getElementById("detailMoreMenu"),
    editModal: document.getElementById("detailEditModal"),
    editAgentId: document.getElementById("detailEditAgentId"),
    editDeviceId: document.getElementById("detailEditDeviceId"),
    editHostIp: document.getElementById("detailEditHostIp"),
    editDisplayName: document.getElementById("detailEditDisplayName"),
    editPort: document.getElementById("detailEditPort"),
    editRunState: document.getElementById("detailEditRunState"),
    editDesc: document.getElementById("detailEditDesc"),
    serviceModal: document.getElementById("serviceEditModal"),
    serviceTitle: document.getElementById("serviceEditTitle"),
    serviceSub: document.getElementById("serviceEditSub"),
    serviceId: document.getElementById("serviceFormServiceId"),
    serviceDisplayName: document.getElementById("serviceFormDisplayName"),
    serviceType: document.getElementById("serviceFormType"),
    servicePort: document.getElementById("serviceFormPort"),
    serviceAdvancedPortToggle: document.getElementById("serviceFormAdvancedPortToggle"),
    serviceRemotePortField: document.getElementById("serviceRemotePortField"),
    serviceRemotePort: document.getElementById("serviceFormRemotePort"),
    serviceNodeId: document.getElementById("serviceFormNodeId"),
    serviceDesc: document.getElementById("serviceFormDesc"),
    confirmModal: document.getElementById("serviceConfirmModal"),
    confirmTitle: document.getElementById("serviceConfirmTitle"),
    confirmBody: document.getElementById("serviceConfirmBody"),
    confirmSubmit: document.getElementById("serviceConfirmSubmit"),
    logModal: document.getElementById("serviceLogModal"),
    logTitle: document.getElementById("serviceLogTitle"),
    logSub: document.getElementById("serviceLogSub"),
    logContent: document.getElementById("serviceLogContent"),
    logLevel: document.getElementById("serviceLogLevel"),
    logSearch: document.getElementById("serviceLogSearch"),
    logCurrentSession: document.getElementById("serviceLogCurrentSession"),
    logHideLifecycle: document.getElementById("serviceLogHideLifecycle"),
    logAutoRefresh: document.getElementById("serviceLogAutoRefresh"),
    logRefresh: document.getElementById("serviceLogRefresh"),
    logStats: document.getElementById("serviceLogStats"),
    logLines: document.getElementById("serviceLogLines"),
  };

  function esc(value) {
    return String(value == null ? "" : value).replace(/[&<>"']/g, function (char) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[char];
    });
  }

  function flash(message, tone) {
    if (!message) {
      nodes.flash.className = "agent-inline-note is-hidden";
      nodes.flash.textContent = "";
      return;
    }
    nodes.flash.className = "agent-inline-note " + (tone === "error" ? "is-error" : "is-success");
    nodes.flash.textContent = message;
  }

  function ensureOk(response, fallback) {
    if (response && (response.error_code === "OPS_AUTH_REQUIRED" || response.error === "auth_redirect")) {
      window.location.href = "/login";
      return false;
    }
    if (!response || !response.ok) {
      flash((response && (response.message || response.error)) || fallback || "请求失败", "error");
      return false;
    }
    return true;
  }

  var agentStatusApi = window.OpsPlatformAgentStatus
    ? window.OpsPlatformAgentStatus.create({ esc: esc })
    : null;
  function statusMeta(value, kind, item) { return agentStatusApi.statusMeta(value, kind, item); }
  function normalizeStatus(value) { return agentStatusApi.normalizeStatus(value); }
  function statusText(status) { return agentStatusApi.statusText(status); }
  function pillClass(status) { return agentStatusApi.pillClass(status); }
  function formatLogTime(value, raw) { return agentStatusApi.formatLogTime(value, raw); }
  function formatDate(value) { return agentStatusApi.formatDate(value); }
  function relativeTime(value) { return agentStatusApi.relativeTime(value); }


  var agentMetrics = window.OpsPlatformAgentMetrics
    ? window.OpsPlatformAgentMetrics.create({
        getState: function () { return state; },
        renderAll: function () { return renderAll.apply(null, arguments); }
      })
    : null;
  function metricValue(key) { return agentMetrics.metricValue(key); }
  function metricPercent(key) { return agentMetrics.metricPercent(key); }
  function agentStatus() { return agentMetrics.agentStatus(); }
  function summaryNumbers() { return agentMetrics.summaryNumbers(); }
  function serviceRows() { return agentMetrics.serviceRows(); }
  function serviceMatchesFocus(service) { return agentMetrics.serviceMatchesFocus(service); }
  function applyServiceFocusSelection() { return agentMetrics.applyServiceFocusSelection(); }
  function clearTopologyFocusSelection() { return agentMetrics.clearTopologyFocusSelection(); }
  function scrollFocusedServiceRowIntoView() { return agentMetrics.scrollFocusedServiceRowIntoView(); }
  function selectedServices() { return agentMetrics.selectedServices(); }
  function primaryMemberAgentId() { return agentMetrics.primaryMemberAgentId(); }

  var agentCharts = window.OpsPlatformAgentCharts
    ? window.OpsPlatformAgentCharts.create({
        esc: esc,
        getDetail: function () { return state.detail; }
      })
    : null;

  function lineChartData() {
    return agentCharts ? agentCharts.lineChartData() : { cpu: { values: [] }, mem: { values: [] }, disk: { values: [] } };
  }

  function chartMarkup(title, color, chart, shownValue) {
    return agentCharts ? agentCharts.chartMarkup(title, color, chart, shownValue) : "";
  }

  function renderStatusPill(status, kind, item) {
    const meta = statusMeta(status, kind || "agent", item || null);
    return '<span class="agent-state-pill ' + pillClass(meta.tone) + '">' + esc(meta.text) + "</span>";
  }

  var agentServices = window.OpsPlatformAgentServices
    ? window.OpsPlatformAgentServices.create({
        esc: esc,
        formatDate: formatDate,
        renderStatusPill: renderStatusPill,
        statusMeta: statusMeta,
        serviceRows: serviceRows,
        serviceMatchesFocus: serviceMatchesFocus,
        getSelectedServiceIds: function () { return state.selectedServiceIds; },
        getDetail: function () { return state.detail; },
        patchDetailServices: function (services) {
          if (!state.detail) return;
          state.detail.services = services;
        },
        renderAll: function (opts) { renderAll(opts); }
      })
    : null;
  function tableMarkup(headers, rows, mode) { return agentServices.tableMarkup(headers, rows, mode); }
  function serviceIsBusy(service) { return agentServices.serviceIsBusy(service); }
  function patchServiceRow(serviceId, patch) { return agentServices.patchServiceRow(serviceId, patch); }
  function serviceActionButtons(service) { return agentServices.serviceActionButtons(service); }
  function serviceTableRows() { return agentServices.serviceTableRows(); }
  function serviceToolbar(title) { return agentServices.serviceToolbar(title); }
  function serviceConsole(title) { return agentServices.serviceConsole(title); }

  var agentTables = window.OpsPlatformAgentTables
    ? window.OpsPlatformAgentTables.create({
        serviceRows: serviceRows,
        esc: esc,
        getDetail: function () { return state.detail; },
        formatDate: formatDate,
        renderStatusPill: renderStatusPill
      })
    : null;
  function jobsRows() { return agentTables.jobsRows(); }
  function eventRows() { return agentTables.eventRows(); }
  function auditRows() { return agentTables.auditRows(); }
  function traceRows() { return agentTables.traceRows(); }
  function configList() { return agentTables.configList(); }

  var agentPanels = window.OpsPlatformAgentPanels
    ? window.OpsPlatformAgentPanels.create({
        state: state,
        esc: esc,
        formatDate: formatDate,
        relativeTime: relativeTime,
        summaryNumbers: summaryNumbers,
        lineChartData: lineChartData,
        chartMarkup: chartMarkup,
        normalizeStatus: normalizeStatus,
        statusText: statusText,
        agentStatus: agentStatus,
        serviceConsole: function (title) { return serviceConsole(title); },
        tableMarkup: function (h, r, m) { return tableMarkup(h, r, m); },
        traceRows: traceRows,
        jobsRows: function () { return jobsRows(); },
        eventRows: function () { return eventRows(); },
        auditRows: function () { return auditRows(); },
        configList: function () { return configList(); },
        getDetail: function () { return state.detail; }
      })
    : null;
  function overviewMarkup() { return agentPanels.overviewMarkup(); }
  function systemFooter() { return agentPanels.systemFooter(); }
  function deviceMarkup() { return agentPanels.deviceMarkup(); }
  function metricsMarkup() { return agentPanels.metricsMarkup(); }
  function logsMarkup() { return agentPanels.logsMarkup(); }
  function jobsMarkup() { return agentPanels.jobsMarkup(); }
  function eventsMarkup() { return agentPanels.eventsMarkup(); }
  function auditMarkup() { return agentPanels.auditMarkup(); }
  function configMarkup() { return agentPanels.configMarkup(); }

  function renderHeader() {
    const detail = state.detail || {};
    const agent = detail.agent || {};
    const status = agentStatus();
    const statusView = statusMeta(status, "agent", agent);
    const env = String(agent.env_key || state.envKey);
    const label = { development: "开发环境", testing: "测试环境", staging: "预发布环境", production: "生产环境" }[env];
    nodes.name.textContent = agent.device_id || agent.display_name || agent.agent_id || state.agentId;
    nodes.status.className = "agent-state-pill " + pillClass(statusView.tone);
    nodes.status.textContent = statusView.text;
    nodes.meta.textContent = [
      "ID: " + String(agent.agent_id || state.agentId || "-"),
      "分组: " + String(agent.region || "-"),
      "环境: " + (label || env || "未指定"),
      "版本: " + String(agent.version || "-"),
      "最近心跳: " + relativeTime(agent.last_seen),
      "安装时间: " + formatDate(agent.install_time),
    ].join("  |  ");
  }

  function renderTabPanel(tab) {
    const panel = document.getElementById("tab-" + tab);
    if (!panel) return;
    if (tab === "overview") panel.innerHTML = overviewMarkup();
    else if (tab === "device") panel.innerHTML = deviceMarkup();
    else if (tab === "services") panel.innerHTML = serviceConsole("服务与进程");
    else if (tab === "metrics") panel.innerHTML = metricsMarkup();
    else if (tab === "jobs") panel.innerHTML = jobsMarkup();
    else if (tab === "logs") panel.innerHTML = logsMarkup();
    else if (tab === "config") panel.innerHTML = configMarkup();
    else if (tab === "events") panel.innerHTML = eventsMarkup();
    else if (tab === "audit") panel.innerHTML = auditMarkup();
  }

  function renderStatusRefresh() {
    applyServiceFocusSelection();
    renderHeader();
    renderTabPanel("overview");
    renderTabPanel("services");
    if (state.activeTab !== "overview" && state.activeTab !== "services") {
      renderTabPanel(state.activeTab);
    }
    bindDynamic();
    switchTab(state.activeTab, { skipLazyLoad: true });
  }

  function renderAll(options) {
    const skipFocusScroll = !!(options && options.skipFocusScroll);
    const tabs = ["overview", "device", "services", "metrics", "jobs", "logs", "config", "events", "audit"];
    applyServiceFocusSelection();
    renderHeader();
    tabs.forEach(function (tab) {
      renderTabPanel(tab);
    });
    bindDynamic();
    switchTab(state.activeTab, { skipLazyLoad: true });
    if (!skipFocusScroll) scrollFocusedServiceRowIntoView();
  }

  function mergeDetailResponse(response, include) {
    if (!response) return;
    const mode = String(include || "all");
    if (!state.detail || mode === "all") {
      state.detail = response;
      return;
    }
    const next = Object.assign({}, state.detail);
    ["agent", "services", "service_summary", "overview", "actions", "member_agent_ids", "member_node_ids", "meta", "node", "metrics_history"].forEach(function (key) {
      if (response[key] !== undefined) next[key] = response[key];
    });
    ["jobs", "events", "traces", "audits", "config"].forEach(function (key) {
      if (response[key] !== undefined) next[key] = response[key];
    });
    state.detail = next;
  }

  async function ensureTabData(tab) {
    const extra = TAB_INCLUDE_MAP[tab];
    if (!extra || state.loadedSections.has(tab) || state.tabLoading) return;
    state.tabLoading = true;
    try {
      const response = await window.OpsApi.agentDetail(state.projectId, state.agentId, { env_key: state.envKey, include: "core," + extra });
      if (response && response.ok) {
        mergeDetailResponse(response, "core," + extra);
        state.loadedSections.add(tab);
        renderTabPanel(tab);
        bindDynamic();
      }
    } finally {
      state.tabLoading = false;
    }
  }

  function switchTab(tab, options) {
    const nextTab = String(tab || "overview");
    state.activeTab = nextTab;
    nodes.tabs.forEach(function (node) {
      node.classList.toggle("is-active", node.dataset.tab === nextTab);
    });
    nodes.panels.forEach(function (panel) {
      panel.classList.toggle("is-active", panel.id === "tab-" + nextTab);
    });
    if (!(options && options.skipLazyLoad)) {
      ensureTabData(nextTab);
    }
  }

  var agentLogs = window.OpsPlatformAgentLogs
    ? window.OpsPlatformAgentLogs.create({
        state: state,
        nodes: nodes,
        esc: esc,
        formatLogTime: formatLogTime,
        formatDate: formatDate,
        serviceRows: serviceRows
      })
    : null;
  var agentActions = window.OpsPlatformAgentActions
    ? window.OpsPlatformAgentActions.create({
        state: state,
        nodes: nodes,
        esc: esc,
        flash: flash,
        ensureOk: ensureOk,
        formatLogTime: formatLogTime,
        formatDate: formatDate,
        primaryMemberAgentId: primaryMemberAgentId,
        serviceRows: serviceRows,
        selectedServices: selectedServices,
        patchServiceRow: patchServiceRow,
        serviceIsBusy: serviceIsBusy,
        load: function () { return load.apply(null, arguments); },
        renderAll: function () { return renderAll.apply(null, arguments); },
        openLiveLogModal: function (service) { return agentLogs.openLiveLogModal(service); },
        openStatusModal: function (service, response) { return agentLogs.openStatusModal(service, response); }
      })
    : null;
  function fillEdit() { return agentActions.fillEdit(); }
  function openAgentEdit() { return agentActions.openAgentEdit(); }
  function closeAgentEdit() { return agentActions.closeAgentEdit(); }
  function openServiceModal(mode, service) { return agentActions.openServiceModal(mode, service); }
  function closeServiceModal() { return agentActions.closeServiceModal(); }
  function openConfirm(title, body, onConfirm) { return agentActions.openConfirm(title, body, onConfirm); }
  function closeConfirm() { return agentActions.closeConfirm(); }
  function openLogModal(title, subtitle, payload) { return agentLogs.openLogModal(title, subtitle, payload); }
  function formatStatusPayload(response) { return agentLogs.formatStatusPayload(response); }
  function renderLogLines(lines) { return agentLogs.renderLogLines(lines); }
  function updateLogStats(payload) { return agentLogs.updateLogStats(payload); }
  function stopLogPolling() { return agentLogs.stopLogPolling(); }
  function fetchServiceLogs(incremental) { return agentLogs.fetchServiceLogs(incremental); }
  function startLogPolling() { return agentLogs.startLogPolling(); }
  function isDaemonInfraService(service) { return agentLogs.isDaemonInfraService(service); }
  function gameserverProcessIds() { return agentLogs.gameserverProcessIds(); }
  function isGameserverProcessService(service) { return agentLogs.isGameserverProcessService(service); }
  function openLiveLogModal(service) { return agentLogs.openLiveLogModal(service); }
  function openStatusModal(service, response) { return agentLogs.openStatusModal(service, response); }
  function closeLogModal() { return agentLogs.closeLogModal(); }
  function serviceById(serviceId) { return agentActions.serviceById(serviceId); }
  function saveAgentEdit() { return agentActions.saveAgentEdit(); }
  function probeLive() { return agentActions.probeLive(); }
  function restartAgent() { return agentActions.restartAgent(); }
  function saveServiceEdit() { return agentActions.saveServiceEdit(); }
  function syncServicePortUI() { return agentActions.syncServicePortUI(); }
  function runServiceAction(service, action) { return agentActions.runServiceAction(service, action); }
  function actionLabel(action) { return agentActions.actionLabel(action); }
  function handleServiceAction(serviceId, action) { return agentActions.handleServiceAction(serviceId, action); }
  function deleteSelectedServices() { return agentActions.deleteSelectedServices(); }

  var agentBoot = window.OpsPlatformAgentBoot
    ? window.OpsPlatformAgentBoot.create({
        renderStatusRefresh: renderStatusRefresh,
        fillEdit: fillEdit,
        state: state,
        nodes: nodes,
        root: root,
        flash: flash,
        ensureOk: ensureOk,
        switchTab: function () { return switchTab.apply(null, arguments); },
        renderAll: function () { return renderAll.apply(null, arguments); },
        renderTabPanel: function () { return renderTabPanel.apply(null, arguments); },
        clearTopologyFocusSelection: function () { return clearTopologyFocusSelection(); },
        openAgentEdit: function () { return openAgentEdit(); },
        restartAgent: function () { return restartAgent(); },
        probeLive: function () { return probeLive(); },
        saveAgentEdit: function () { return saveAgentEdit(); },
        closeAgentEdit: function () { return closeAgentEdit(); },
        closeServiceModal: function () { return closeServiceModal(); },
        saveServiceEdit: function () { return saveServiceEdit(); },
        syncServicePortUI: function () { return syncServicePortUI(); },
        closeConfirm: function () { return closeConfirm(); },
        closeLogModal: function () { return closeLogModal(); },
        fetchServiceLogs: function () { return fetchServiceLogs.apply(null, arguments); },
        startLogPolling: function () { return startLogPolling(); },
        stopLogPolling: function () { return stopLogPolling(); },
        openServiceModal: function () { return openServiceModal.apply(null, arguments); },
        deleteSelectedServices: function () { return deleteSelectedServices(); },
        handleServiceAction: function () { return handleServiceAction.apply(null, arguments); },
        mergeDetailResponse: function () { return mergeDetailResponse.apply(null, arguments); },
        applyServiceFocusSelection: function () { return applyServiceFocusSelection(); },
        ensureTabData: function () { return ensureTabData.apply(null, arguments); }
      })
    : null;
  function bindDynamic() { return agentBoot.bindDynamic(); }
  function load(options) { return agentBoot.load(options); }
  function startRealtimePolling() { return agentBoot.startRealtimePolling(); }
  function toggleMoreMenu(forceOpen) { return agentBoot.toggleMoreMenu(forceOpen); }
  function bindStatic() { return agentBoot.bindStatic(); }

  bindStatic();
  startRealtimePolling();
  window.addEventListener("pagehide", function () {
    state.suspended = true;
    if (state.detailRead) state.detailRead.abort();
    stopLogPolling();
    if (state.refreshTimer) {
      window.clearInterval(state.refreshTimer);
      state.refreshTimer = null;
    }
  });
  window.addEventListener("pageshow", function (event) {
    if (!event.persisted || !state.suspended) return;
    state.suspended = false;
    startRealtimePolling();
    load({ include: "all", live: true });
    if (state.logViewer.mode === "logs" && !nodes.logModal.classList.contains("is-hidden")) {
      state.logViewer.query = nodes.logSearch.value.trim();
      fetchServiceLogs(false);
    }
  });
  load({ include: "all", live: true }).then(function () {
    if (urlParams.get("action") !== "bind-service") return;
    const url = new URL(location.href);
    url.searchParams.delete("action");
    history.replaceState(history.state, "", url);
    const agent = state.detail?.agent;
    if (!agent || !state.detail.actions?.can_edit || urlParams.getAll("agent_id").length !== 1 ||
        agent.agent_id !== state.agentId || agent.device_id !== urlParams.get("preview")) {
      flash("绑定目标已变更或不可编辑，请返回 Agent 控制面重新选择", "error");
      return;
    }
    openServiceModal("create", null);
    state.serviceFormAgentId = state.agentId;
    nodes.serviceSub.textContent = "新增服务将绑定到 Agent " + state.agentId;
  }).catch(function (error) {
    console.error("[agent-detail] init failed", error);
    flash("Agent 详情初始化失败", "error");
    nodes.loading.classList.add("is-hidden");
  });
})();
