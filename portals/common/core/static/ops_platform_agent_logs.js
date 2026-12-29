/**
 * Agent 详情 — 实时日志与状态弹窗。
 */
(function (global) {
  "use strict";

  function create(ctx) {
    var state = ctx.state;
    var nodes = ctx.nodes;
    var esc = ctx.esc;
    var formatLogTime = ctx.formatLogTime;
    var formatDate = ctx.formatDate;
    var serviceRows = ctx.serviceRows;

  function openLogModal(title, subtitle, payload) {
    stopLogPolling();
    state.logViewer.mode = "payload";
    nodes.logTitle.textContent = title;
    nodes.logSub.textContent = subtitle;
    if (nodes.logLines) nodes.logLines.classList.add("is-hidden");
    if (nodes.logContent) {
      nodes.logContent.classList.remove("is-hidden");
      nodes.logContent.textContent = typeof payload === "string" ? payload : JSON.stringify(payload, null, 2);
    }
    nodes.logModal.classList.remove("is-hidden");
  }

  function formatStatusPayload(response) {
    const d = (response && response.data) || {};
    const m = d.metrics || {};
    return [
      "服务 ID: " + (d.service_id || "--"),
      "运行状态: " + (d.status_label || d.run_state || d.status || "--"),
      "探活结果: " + (d.probe_status || "--"),
      "探活方式: " + (d.probe_method || "--"),
      "Cluster 状态: " + (d.cluster_state || "--"),
      "通信地址: " + (d.host || "127.0.0.1") + ":" + (d.port || "--"),
      "采样时间: " + (d.sampled_at || "--"),
      "",
      "主机 CPU: " + (m.cpu_percent != null ? m.cpu_percent + "%" : "--"),
      "主机内存: " + (m.mem_percent != null ? m.mem_percent + "%" : "--"),
      "主机磁盘: " + (m.disk_percent != null ? m.disk_percent + "%" : "--"),
    ].join("\n");
  }

  function renderLogLines(lines) {
    if (!nodes.logLines) return;
    if (!Array.isArray(lines) || !lines.length) {
      nodes.logLines.innerHTML = '<div class="agent-log-empty">暂无匹配日志。请确认 GameServer 已启动，或调整筛选条件。</div>';
      return;
    }
    nodes.logLines.innerHTML = lines.map(function (row) {
      const level = String(row.level || "info");
      const time = esc(formatLogTime(row.time, row.raw || row.message || ""));
      const category = esc(row.category || "");
      const message = esc(row.message || row.raw || "");
      return '<div class="agent-log-line agent-log-line--' + esc(level) + '">' +
        (time ? '<span>[' + time + ']</span> ' : "") +
        (category ? '<span>[' + category + ']</span> ' : "") +
        message +
        "</div>";
    }).join("");
    nodes.logLines.scrollTop = nodes.logLines.scrollHeight;
  }

  function updateLogStats(payload) {
    if (!nodes.logStats) return;
    const counts = payload.counts || {};
    const sources = Array.isArray(payload.sources) ? payload.sources.join(", ") : "--";
    const filters = payload.filters || {};
    const sessionAt = payload.session_started_at
      ? (" | 当前启动 " + formatLogTime(payload.session_started_at, payload.session_started_at))
      : "";
    const filterNote = (filters.current_session_only ? " | 仅当前启动" : "") + (filters.hide_lifecycle ? " | 隐藏注销/重载" : "");
    nodes.logStats.textContent =
      "来源: " + sources +
      sessionAt +
      filterNote +
      " | 显示 " + Number(payload.total || 0) + " 条" +
      " | 普通 " + Number(counts.info || 0) +
      " / 告警 " + Number(counts.warn || 0) +
      " / 报错 " + Number(counts.error || 0);
  }

  function stopLogPolling() {
    const viewer = state.logViewer;
    window.clearTimeout(viewer.searchTimer);
    if (viewer.read) viewer.read.abort();
    viewer.read = null;
    if (state.logViewer.timer) {
      window.clearInterval(state.logViewer.timer);
      state.logViewer.timer = null;
    }
  }

  async function fetchServiceLogs(incremental) {
    const viewer = state.logViewer;
    if (state.suspended || viewer.mode !== "logs" || !viewer.serviceId ||
        nodes.logModal.classList.contains("is-hidden")) return;
    if (viewer.read && incremental) return;
    if (viewer.read) viewer.read.abort();
    const read = new AbortController();
    viewer.read = read;
    const useSessionFilter = !!(viewer.currentSession || viewer.hideLifecycle);
    const response = await window.OpsApi.serviceLogs({
      signal: read.signal,
      project_id: state.projectId,
      env_key: state.envKey,
      service_id: viewer.serviceId,
      agent_id: viewer.agentId,
      level: viewer.level,
      q: viewer.query,
      tail: incremental && !useSessionFilter ? 200 : 800,
      since_offset: incremental && !useSessionFilter ? viewer.sinceOffset : 0,
      current_session: viewer.currentSession ? "1" : "0",
      hide_lifecycle: viewer.hideLifecycle ? "1" : "0",
    });
    if (read.signal.aborted || viewer.read !== read) return;
    viewer.read = null;
    if (!response || !response.ok) {
      if (response && [401, 403, 404].includes(response._http_status)) stopLogPolling();
      nodes.logStats.classList.add("is-error");
      nodes.logLines.textContent = "";
      viewer.sinceOffset = 0;
      if (nodes.logStats) nodes.logStats.textContent = (response && response.message) || "日志读取失败";
      return;
    }
    nodes.logStats.classList.remove("is-error");
    if (!viewer.timer && viewer.autoRefresh) startLogPolling();
    if (incremental && !useSessionFilter && viewer.sinceOffset > 0) {
      const existing = Array.from(nodes.logLines.querySelectorAll(".agent-log-line")).length;
      if (Number(response.total || 0) === 0 && existing > 0) {
        viewer.sinceOffset = Number(response.next_offset || viewer.sinceOffset);
        return;
      }
    }
    renderLogLines(response.lines || []);
    updateLogStats(response);
    viewer.sinceOffset = Number(response.next_offset || viewer.sinceOffset || 0);
  }

  function startLogPolling() {
    if (state.suspended || !state.logViewer.autoRefresh || state.logViewer.timer ||
        state.logViewer.mode !== "logs" || nodes.logModal.classList.contains("is-hidden")) return;
    state.logViewer.timer = window.setInterval(function () {
      fetchServiceLogs(true).catch(function (error) {
        console.error("[agent-detail] log poll failed", error);
      });
    }, 2500);
  }

  function isDaemonInfraService(service) {
    const sid = String((service && service.service_id) || "").trim().toLowerCase();
    const stype = String((service && (service.service_type || service.type)) || "").trim().toLowerCase();
    return sid === "mongo-db-cn-1" || sid === "redis-cache-cn-1" || stype === "database" || stype === "cache";
  }

  function gameserverProcessIds() {
    return ["gateway-cn-1", "auth-cn-1", "game-cn-1", "ops-cn-1"];
  }

  function isGameserverProcessService(service) {
    const sid = String((service && service.service_id) || "").trim().toLowerCase();
    return gameserverProcessIds().indexOf(sid) >= 0;
  }

  async function openLiveLogModal(service) {
    stopLogPolling();
    nodes.logLines.textContent = "";
    nodes.logStats.classList.remove("is-error");
    nodes.logStats.textContent = "准备加载日志...";
    state.logViewer.mode = "logs";
    const toolbar = document.querySelector(".agent-log-toolbar");
    if (toolbar) toolbar.classList.remove("is-hidden");
    state.logViewer.agentId = String(service.agent_id || state.agentId);
    state.logViewer.serviceId = String(service.service_id || "");
    state.logViewer.serviceName = String(service.display_name || service.service_id || "");
    state.logViewer.level = nodes.logLevel ? String(nodes.logLevel.value || "all") : "all";
    state.logViewer.query = nodes.logSearch ? String(nodes.logSearch.value || "").trim() : "";
    state.logViewer.sinceOffset = 0;
    state.logViewer.autoRefresh = !!(nodes.logAutoRefresh && nodes.logAutoRefresh.checked);
    const daemonInfra = isDaemonInfraService(service);
    const gameserverProcess = isGameserverProcessService(service);
    if (nodes.logCurrentSession) {
      nodes.logCurrentSession.checked = gameserverProcess ? true : (daemonInfra ? false : true);
    }
    if (nodes.logHideLifecycle) nodes.logHideLifecycle.checked = (daemonInfra || gameserverProcess) ? false : true;
    state.logViewer.currentSession = !!(nodes.logCurrentSession && nodes.logCurrentSession.checked);
    state.logViewer.hideLifecycle = !!(nodes.logHideLifecycle && nodes.logHideLifecycle.checked);

    nodes.logTitle.textContent = "服务日志: " + state.logViewer.serviceName;
    nodes.logSub.textContent = daemonInfra
      ? "Mongo/Redis 显示守护进程操作日志。勾选「仅当前启动」时从最近一次启动/跳过记录起显示；若服务已在运行，再次点启动会追加一条 skipped 记录。"
      : (gameserverProcess
        ? "每个服务独立进程；默认仅显示本次启动日志（读取该服务实例目录）。取消勾选可查看完整历史。"
        : "默认仅显示当前进程启动后的日志，并隐藏注销/重载噪声。");
    if (nodes.logContent) nodes.logContent.classList.add("is-hidden");
    if (nodes.logLines) nodes.logLines.classList.remove("is-hidden");
    nodes.logModal.classList.remove("is-hidden");
    await fetchServiceLogs(false);
  }

  function openStatusModal(service, response) {
    stopLogPolling();
    nodes.logStats.classList.remove("is-error");
    state.logViewer.mode = "status";
    const toolbar = document.querySelector(".agent-log-toolbar");
    if (toolbar) toolbar.classList.add("is-hidden");
    nodes.logTitle.textContent = "服务状态: " + (service.display_name || service.service_id || "");
    nodes.logSub.textContent = String(response.message || "本地探活采样结果");
    if (nodes.logLines) {
      nodes.logLines.classList.add("is-hidden");
      nodes.logLines.innerHTML = "";
    }
    if (nodes.logContent) {
      nodes.logContent.classList.remove("is-hidden");
      nodes.logContent.textContent = formatStatusPayload(response);
    }
    if (nodes.logStats) {
      nodes.logStats.textContent = "模式: " + String(response.mode || "direct-local");
    }
    nodes.logModal.classList.remove("is-hidden");
  }

  function closeLogModal() {
    stopLogPolling();
    nodes.logModal.classList.add("is-hidden");
  }


    return {
      openLogModal: openLogModal,
      formatStatusPayload: formatStatusPayload,
      renderLogLines: renderLogLines,
      updateLogStats: updateLogStats,
      stopLogPolling: stopLogPolling,
      fetchServiceLogs: fetchServiceLogs,
      startLogPolling: startLogPolling,
      isDaemonInfraService: isDaemonInfraService,
      gameserverProcessIds: gameserverProcessIds,
      isGameserverProcessService: isGameserverProcessService,
      openLiveLogModal: openLiveLogModal,
      openStatusModal: openStatusModal,
      closeLogModal: closeLogModal
    };
  }

  global.OpsPlatformAgentLogs = { create: create };
})(window);
