  async function boot() {
    const page = document.querySelector(".ops-topology-app");
    const ds = (page && page.dataset) ? page.dataset : {};
    state.readOnly = ds.readonly === "true";
    if (!ds.projectId || !ds.envKey || !ds.topologyId) {
      if (page) {
        page.setAttribute("role", "alert");
        page.textContent = "拓扑链接已失效，请返回拓扑管理重新选择。";
      }
      return;
    }
    state.acceptanceStructuredAddFrom = new URLSearchParams(location.search).get("structured_add_from") || "";
    state.projectId = ds.projectId;
    state.envKey = ds.envKey;
    state.topologyId = ds.topologyId;
    window.addEventListener("ops:topology-unavailable", ({detail}) => {
      if (detail === state.topologyId) switchScope(currentScope());
    });
    loadRuntimeState();
    bindEvents();
    if (!await loadAll()) return;
    startAgentsRealtimeTick();
    inferWorkbenchModeFromRuntime();
    syncLiveFlowVisualsForMode();
    applyModeUI();
    redrawGraph();
    const act = await OpsApi.runtimeFlowActive(currentScope());
    if (state.runtimeStopping || state.runtimeStarting) await refreshAgentsIfNeeded(true);
    if (act && act.ok !== false && act.active && act.run_id && String(act.reason || "") === "start_alive") {
      if (act.live_verified) {
        state.mode = "run";
        if (!state.lockedMode) state.lockedMode = "run";
        state.runtimeRunId = String(act.run_id || "");
        state.runtimeRequestedOp = "start";
        await finalizeRuntimeStartSteady(state.runtimeRunId);
        logMode("后端探活确认服务运行中，已恢复运行跟踪: " + state.runtimeRunId, "");
      } else {
        logMode("检测到历史启动编排记录(" + act.run_id + ")，但 Agent 探活未通过（" + Number(act.live_count || 0) + "/" + Number(act.live_total || 0) + "），不恢复运行态", "warn");
        reconcileFlowVizWithAgentTruth();
      }
      maybeOpenStructuredAddFromQuery();
      return;
    }
    if (state.mode === "run" && state.runtimeRunId) {
      logMode("检测到刷新前运行态，自动恢复运行跟踪: " + state.runtimeRunId, "warn");
      await pollRuntimeRun(state.runtimeRunId);
      stopRuntimePolling();
      const terminal = String(state.runtimeLastStatus || "").toLowerCase();
      if (state.runtimeRunId && terminal !== "success" && terminal !== "failed") {
        state.runtimePollTimer = setInterval(() => { pollRuntimeRun(state.runtimeRunId); }, 1200);
      }
    } else if (state.mode === "run") {
      reconcileFlowVizWithAgentTruth();
      redrawGraph();
    }
    maybeOpenStructuredAddFromQuery();
  }

  boot().catch((e) => {
    console.error(e);
    toast("拓扑工作台初始化失败，请刷新后重试", "error");
  });
