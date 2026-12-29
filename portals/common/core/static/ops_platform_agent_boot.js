/**
 * Agent 详情 — 动态/静态事件绑定与轮询加载。
 */
(function (global) {
  "use strict";

  function create(ctx) {
    var state = ctx.state;
    var nodes = ctx.nodes;
    var root = ctx.root;
    var flash = ctx.flash;
    var renderStatusRefresh = ctx.renderStatusRefresh;
    var fillEdit = ctx.fillEdit;
    var ensureOk = ctx.ensureOk;
    var switchTab = ctx.switchTab;
    var renderAll = function () { return ctx.renderAll.apply(null, arguments); };
    var renderTabPanel = function () { return ctx.renderTabPanel.apply(null, arguments); };
    var clearTopologyFocusSelection = function () { return ctx.clearTopologyFocusSelection(); };
    var openAgentEdit = function () { return ctx.openAgentEdit(); };
    var restartAgent = function () { return ctx.restartAgent(); };
    var probeLive = function () { return ctx.probeLive(); };
    var saveAgentEdit = function () { return ctx.saveAgentEdit(); };
    var closeAgentEdit = function () { return ctx.closeAgentEdit(); };
    var closeServiceModal = function () { return ctx.closeServiceModal(); };
    var saveServiceEdit = function () { return ctx.saveServiceEdit(); };
    var syncServicePortUI = function () { return ctx.syncServicePortUI(); };
    var closeConfirm = function () { return ctx.closeConfirm(); };
    var closeLogModal = function () { return ctx.closeLogModal(); };
    var fetchServiceLogs = function () { return ctx.fetchServiceLogs.apply(null, arguments); };
    var startLogPolling = function () { return ctx.startLogPolling(); };
    var stopLogPolling = function () { return ctx.stopLogPolling(); };
    var openServiceModal = function () { return ctx.openServiceModal.apply(null, arguments); };
    var deleteSelectedServices = function () { return ctx.deleteSelectedServices(); };
    var handleServiceAction = function () { return ctx.handleServiceAction.apply(null, arguments); };
    var mergeDetailResponse = function () { return ctx.mergeDetailResponse.apply(null, arguments); };
    var applyServiceFocusSelection = function () { return ctx.applyServiceFocusSelection(); };
    var ensureTabData = function () { return ctx.ensureTabData.apply(null, arguments); };

  function applyPermissions(actions) {
    const access = actions || {};
    const rules = [
      ["#detailEditBtn,#detailSaveEdit,#serviceSaveEdit,[data-service-toolbar],[data-service-select]", access.can_edit],
      ["#detailRestartBtn", access.can_restart_agent],
      ["#detailMoreProbe,#detailProbeBtn", access.can_probe],
      ['[data-service-action]:not([data-service-action="logs"])', access.can_edit],
    ];
    rules.forEach(function ([selector, allowed]) {
      root.querySelectorAll(selector).forEach(function (node) {
        if (!allowed) {
          if (!node.disabled) node.dataset.accessLock = "1";
          node.disabled = true;
          node.title = "当前项目无操作权限或详情不可用";
        } else if (node.dataset.accessLock) {
          delete node.dataset.accessLock;
          node.disabled = false;
          node.removeAttribute("title");
        }
      });
    });
  }

  function bindDynamic() {
    applyPermissions(state.detail && state.detail.actions);
    document.querySelectorAll("[data-jump-tab]").forEach(function (node) {
      node.onclick = function () {
        switchTab(String(node.getAttribute("data-jump-tab") || "overview"));
      };
    });
    document.querySelectorAll("[data-service-select]").forEach(function (node) {
      node.onchange = function () {
        const serviceId = String(node.getAttribute("data-service-select") || "");
        if (!serviceId) return;
        if (node.checked) state.selectedServiceIds.add(serviceId);
        else {
          state.selectedServiceIds.delete(serviceId);
          if (state.topologyFocusActive && serviceId === state.focusServiceId) {
            state.focusServiceId = "";
            state.topologyFocusActive = false;
            state.topologyFocusDismissed = true;
          }
        }
        renderAll({ skipFocusScroll: true });
      };
    });
    document.querySelectorAll("[data-service-action]").forEach(function (node) {
      node.onclick = function () {
        handleServiceAction(
          String(node.getAttribute("data-service-id") || ""),
          String(node.getAttribute("data-service-action") || "")
        );
      };
    });
    document.querySelectorAll("[data-service-toolbar]").forEach(function (node) {
      node.onclick = function () {
        const action = String(node.getAttribute("data-service-toolbar") || "");
        if (action === "create") openServiceModal("create", null);
        if (action === "delete") deleteSelectedServices();
      };
    });
  }

  function scheduleExpiry(started) {
    window.clearTimeout(state.metricsExpiryTimer);
    const detail = state.detail;
    const agent = detail && detail.agent;
    if (!agent) return;
    function check() {
      if (state.detail.agent !== agent) return;
      const elapsed = performance.now() - started;
      let changed = false;
      let next = Infinity;
      function expired(ttl) {
        const remaining = (Number(ttl) || 0) - elapsed;
        if (remaining <= 0) return true;
        next = Math.min(next, remaining);
        return false;
      }
      if (agent.metrics_live && expired(agent.metrics_expires_in_ms)) {
        agent.metrics_live = false;
        changed = true;
      }
      (detail.services || []).forEach(function (service) {
        const metrics = service.metrics;
        if (metrics && Object.keys(metrics).length && expired(metrics.expires_in_ms)) {
          service.metrics = {};
          changed = true;
        }
      });
      if (changed && !state.suspended) renderStatusRefresh();
      if (Number.isFinite(next)) state.metricsExpiryTimer = window.setTimeout(check, Math.ceil(next));
    }
    check();
  }

  function interruptRefresh() {
    if (state.detail) {
      state.detail.actions = {};
      if (!state.refreshInterrupted) {
        state.refreshInterrupted = true;
        renderStatusRefresh();
      }
    }
    applyPermissions(null);
  }

  async function load(options) {
    const silent = !!(options && options.silent);
    const partial = !!(options && options.partial);
    const include = String((options && options.include) || (silent ? "core" : "all"));
    const live = !!(options && options.live);
    if (state.suspended || (state.loading && silent)) {
      return;
    }
    if (state.detailRead) state.detailRead.abort();
    const read = new AbortController();
    state.detailRead = read;
    state.loading = true;
    try {
      const started = performance.now();
      const response = await window.OpsApi.agentDetail(state.projectId, state.agentId, { env_key: state.envKey, include: include, live: live, signal: read.signal });
      if (read.signal.aborted) return;
      if (response && (response.error_code === "OPS_AUTH_REQUIRED" || response.error === "auth_redirect")) {
        window.location.href = "/login";
        return;
      }
      if (!response || !response.ok) {
        interruptRefresh();
        if (!silent || [403, 404].includes(response && response._http_status)) {
          ensureOk(response, "加载 Agent 详情失败");
          nodes.loading.classList.add("is-hidden");
        }
        return;
      }
      if (response.agent) state.refreshInterrupted = false;
      mergeDetailResponse(response, include);
      if (response.agent) scheduleExpiry(started);
      nodes.loading.classList.add("is-hidden");
      if (silent && include === "core" && !partial) {
        renderStatusRefresh();
      } else if (partial) {
        renderTabPanel(state.activeTab);
        bindDynamic();
      } else {
        state.loadedSections = new Set(["overview", "services", "metrics", "jobs", "events", "audit", "config", "device", "logs"]);
        renderAll();
        fillEdit();
      }
    } catch (error) {
      if (!read.signal.aborted) interruptRefresh();
      throw error;
    } finally {
      if (state.detailRead === read) {
        state.detailRead = null;
        state.loading = false;
      }
    }
  }

  function startRealtimePolling() {
    if (state.refreshTimer) {
      window.clearInterval(state.refreshTimer);
    }
    state.refreshTimer = window.setInterval(function () {
      load({ silent: true, live: true, include: "core" }).catch(function (error) {
        console.error("[agent-detail] silent refresh failed", error);
      });
    }, 5000);
  }

  function toggleMoreMenu(forceOpen) {
    const shouldOpen = typeof forceOpen === "boolean" ? forceOpen : nodes.moreMenu.classList.contains("is-hidden");
    nodes.moreMenu.classList.toggle("is-hidden", !shouldOpen);
  }

  function bindStatic() {
    applyPermissions(null);
    nodes.tabs.forEach(function (node) {
      node.onclick = function () {
        switchTab(String(node.dataset.tab || "overview"));
      };
    });

    document.getElementById("detailOpenControl").onclick = function () {
      window.location.href = "/admin/projects/" + encodeURIComponent(state.projectId) + "/agents?env_key=" + encodeURIComponent(state.envKey);
    };
    document.getElementById("detailEditBtn").onclick = openAgentEdit;
    document.getElementById("detailRestartBtn").onclick = restartAgent;
    document.getElementById("detailProbeBtn").onclick = probeLive;
    document.getElementById("detailSaveEdit").onclick = saveAgentEdit;
    document.getElementById("detailCloseEdit").onclick = closeAgentEdit;
    document.getElementById("detailCancelEdit").onclick = closeAgentEdit;

    document.getElementById("detailMoreBtn").onclick = function (event) {
      event.stopPropagation();
      toggleMoreMenu();
    };
    document.getElementById("detailMoreProbe").onclick = async function () {
      toggleMoreMenu(false);
      await probeLive();
    };
    document.getElementById("detailMoreLogs").onclick = function () {
      toggleMoreMenu(false);
      switchTab("logs");
    };
    document.getElementById("detailMoreRefresh").onclick = async function () {
      toggleMoreMenu(false);
      await load({ include: "all", live: true });
      flash("详情已刷新", "success");
    };

    document.getElementById("serviceCloseEdit").onclick = closeServiceModal;
    document.getElementById("serviceCancelEdit").onclick = closeServiceModal;
    document.getElementById("serviceSaveEdit").onclick = saveServiceEdit;
    nodes.serviceAdvancedPortToggle.onchange = syncServicePortUI;
    nodes.servicePort.oninput = function () {
      if (!nodes.serviceAdvancedPortToggle.checked) {
        nodes.serviceRemotePort.value = String(nodes.servicePort.value || "");
      }
    };

    document.getElementById("serviceConfirmClose").onclick = closeConfirm;
    document.getElementById("serviceConfirmCancel").onclick = closeConfirm;
    nodes.confirmSubmit.onclick = async function () {
      const current = state.pendingConfirm;
      closeConfirm();
      if (typeof current === "function") {
        await current();
      }
    };

    document.getElementById("serviceLogClose").onclick = closeLogModal;
    if (nodes.logRefresh) {
      nodes.logRefresh.onclick = function () {
        fetchServiceLogs(false).catch(function (error) {
          console.error("[agent-detail] log refresh failed", error);
        });
      };
    }
    if (nodes.logLevel) {
      nodes.logLevel.onchange = function () {
        state.logViewer.level = String(nodes.logLevel.value || "all");
        state.logViewer.sinceOffset = 0;
        fetchServiceLogs(false);
      };
    }
    if (nodes.logSearch) {
      nodes.logSearch.oninput = function () {
        window.clearTimeout(state.logViewer.searchTimer);
        state.logViewer.searchTimer = window.setTimeout(function () {
          state.logViewer.query = String(nodes.logSearch.value || "").trim();
          state.logViewer.sinceOffset = 0;
          fetchServiceLogs(false);
        }, 300);
      };
    }
    if (nodes.logAutoRefresh) {
      nodes.logAutoRefresh.onchange = function () {
        state.logViewer.autoRefresh = !!nodes.logAutoRefresh.checked;
        if (state.logViewer.autoRefresh && !nodes.logModal.classList.contains("is-hidden") && state.logViewer.mode === "logs") {
          startLogPolling();
        } else {
          stopLogPolling();
        }
      };
    }
    function onLogFilterChange() {
      state.logViewer.currentSession = !!(nodes.logCurrentSession && nodes.logCurrentSession.checked);
      state.logViewer.hideLifecycle = !!(nodes.logHideLifecycle && nodes.logHideLifecycle.checked);
      state.logViewer.sinceOffset = 0;
      fetchServiceLogs(false);
    }
    if (nodes.logCurrentSession) {
      nodes.logCurrentSession.onchange = onLogFilterChange;
    }
    if (nodes.logHideLifecycle) {
      nodes.logHideLifecycle.onchange = onLogFilterChange;
    }

    document.addEventListener("click", function (event) {
      if (!event.target.closest(".agent-dropdown")) {
        toggleMoreMenu(false);
      }
    });

    root.addEventListener("click", function (event) {
      if (!state.topologyFocusActive) return;
      if (event.target.closest("tr.is-topology-focus")) return;
      clearTopologyFocusSelection();
    });
  }


    return {
      bindDynamic: bindDynamic,
      load: load,
      startRealtimePolling: startRealtimePolling,
      toggleMoreMenu: toggleMoreMenu,
      bindStatic: bindStatic
    };
  }

  global.OpsPlatformAgentBoot = { create: create };
})(window);
