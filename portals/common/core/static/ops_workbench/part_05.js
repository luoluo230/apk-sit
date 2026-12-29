  function testLogStep(i, step) {
    const idx = i + 1;
    const nodeId = String((step && step.node_id) || "-");
    const ok = !!(step && step.ok);
    const msg = String((step && step.message) || "");
    const degraded = !!(step && step.degraded);
    const result = (step && step.result) || {};
    const latency = result.latency_ms != null ? result.latency_ms : "-";
    const status = result.status != null ? result.status : "-";
    const resultCode = result.result_code || "-";
    const traceId = result.trace_id || "-";
    logMode("[STEP " + idx + "] node=" + nodeId + " ok=" + ok + " degraded=" + degraded + " latency_ms=" + latency + " status=" + status + " code=" + resultCode);
    if (msg) logMode("         message=" + msg);
    if (traceId && traceId !== "-") logMode("         trace_id=" + traceId);
    if (result && result.data && typeof result.data === "object") {
      const keys = Object.keys(result.data).slice(0, 8).join(",");
      if (keys) logMode("         data_keys=" + keys);
    }
    if (!ok && result && (result.result_message || result.message)) {
      logMode("         error_detail=" + String(result.result_message || result.message), "error");
    }
    appendJsonDetail("STEP " + idx + " 原始响应", step || {});
  }

  function stopRuntimePolling() {
    runtimePoll = null;
    if (state.runtimePollTimer) {
      clearInterval(state.runtimePollTimer);
      state.runtimePollTimer = null;
    }
  }

  function stopRuntimeLiveWait() {
    state.runtimeAwaitLive = false;
    state.runtimeAwaitLiveUntil = 0;
    if (state.runtimeLiveWaitTimer) {
      clearInterval(state.runtimeLiveWaitTimer);
      state.runtimeLiveWaitTimer = null;
    }
  }

  async function finalizeRuntimeStartSteady(runId) {
    state.runtimeAwaitLive = false;
    stopRuntimeLiveWait();
    await refreshAgentsIfNeeded(true);
    if (runId !== state.runtimeRunId || state.runtimeStopping) return;
    const nodes = (state.topology.nodes || []).filter((n) => !(n.ui || {}).list_only);
    const healthy = healthyRunningNodeIdSet();
    if (!healthy.size) {
      state.runtimeSteady = false;
      clearFlowViz(true, "finalize-no-healthy-services");
      if ($("runtimeStatusPill")) {
        $("runtimeStatusPill").textContent = "已停止";
        $("runtimeStatusPill").className = "state-pill state-muted";
      }
      logMode("Agent 探活未通过，未进入运行态可视化", "warn");
      redrawGraph();
      return;
    }
    state.runtimeSteady = healthy.size >= nodes.length;
    state.mode = "run";
    state.lockedMode = state.runtimeSteady ? "run" : "";
    const steadyNodes = Array.from(healthy);
    const steadyStatus = {};
    steadyNodes.forEach((nid) => { steadyStatus[String(nid)] = "RUNNING"; });
    syncFlowViz("run", steadyNodes, steadyStatus, { edgesEnabled: state.runtimeSteady });
    if ($("runtimeStatusPill")) {
      $("runtimeStatusPill").textContent = state.runtimeSteady ? "运行中" : ("部分运行 " + steadyNodes.length + "/" + nodes.length);
      $("runtimeStatusPill").className = "state-pill " + (state.runtimeSteady ? "state-ok" : "state-warn");
    }
    applyModeUI();
    redrawGraph();
    dbg("runtime-steady-on", { runId, activeNodes: steadyNodes.length, allHealthy: state.runtimeSteady });
    logMode(state.runtimeSteady
      ? "启动成功，Agent 探活全部通过，运行动画已开启"
      : ("部分节点已就绪（" + steadyNodes.length + "/" + nodes.length + "），与 Agent 控制面板已同步"));
    saveModeState();
    if (state.runtimeSteady) persistWorkbenchMode({ lockedMode: "run" });
    saveRuntimeState();
  }

  function startRuntimeLiveWait(runId) {
    stopRuntimeLiveWait();
    state.runtimeAwaitLive = true;
    state.runtimeAwaitLiveUntil = Date.now() + 120000;
    logMode("GameServer 启动中，等待端口探活就绪...", "warn");
    const tick = async () => {
      if (!state.runtimeAwaitLive) return;
      await refreshAgentsIfNeeded(true);
      if (!state.runtimeAwaitLive || state.runtimeRunId !== runId) return;
      redrawGraph();
      if (clusterServicesRunning()) {
        await finalizeRuntimeStartSteady(runId);
        toast("GameServer 已就绪", "ok");
        return;
      }
      if (Date.now() >= state.runtimeAwaitLiveUntil) {
        stopRuntimeLiveWait();
        state.runtimeSteady = false;
        clearFlowViz(true, "runtime-live-wait-timeout");
        toast("GameServer 启动超时，请查看模式日志或 apk-site-service-start.log", "error");
        logMode("等待 GameServer 探活超时（120s），已清除运行态可视化", "error");
        redrawGraph();
      }
    };
    tick();
    state.runtimeLiveWaitTimer = setInterval(tick, 2000);
  }

  async function finalizeRuntimeStop(reason) {
    stopRuntimeLiveWait();
    state.runtimeStopping = false;
    state.runtimeSteady = false;
    state.runtimePartialRecovery = false;
    state.runtimeRunId = "";
    state.runtimeRequestedOp = "";
    state.runtimeLastStatus = "";
    state.runtimeProgressSig = "";
    state.runtimeLogSeen = new Set();
    state.lockedMode = "";
    stopRuntimePolling();
    clearFlowViz(true, reason || "finalizeRuntimeStop");
    saveRuntimeState();
    saveModeState();
    try {
      await persistWorkbenchMode({ lockedMode: "" });
    } catch (_) {}
    await refreshAgentsIfNeeded(true);
    updateRuntimeSummary({
      run_id: "-",
      total: 0,
      done: 0,
      running: 0,
      success: 0,
      failed: 0,
      warn: 0,
      progress_pct: 0,
    });
    if ($("runtimeStatusPill")) {
      $("runtimeStatusPill").textContent = "已停止";
      $("runtimeStatusPill").className = "state-pill state-muted";
    }
    applyModeUI();
    redrawGraph();
    renderRuntimeNodeList();
    logMode("全流程已停止，运行态已清除");
  }

  function mergeAgentPayload(d) {
    if (!d || d.ok === false) return false;
    if (Array.isArray(d.agents)) {
      state.agents = d.agents;
      state.agentsRefreshAt = Date.now();
      state.agentsHydrated = true;
    }
    if (d.bindings && typeof d.bindings === "object") {
      state.nodeBindings = {...d.bindings};
    }
    if (d.service_bindings && typeof d.service_bindings === "object") {
      state.serviceBindings = {...d.service_bindings};
    }
    return true;
  }

  function agentsRequestOptions(force, extra) {
    const opts = Object.assign({
      topology_id: state.topologyId,
      env_key: state.envKey,
      live: !!force || !!state.runtimeStopping || !!state.runtimeStarting,
    }, extra || {});
    return opts;
  }

  async function refreshAgentsIfNeeded(force, extra) {
    const generation = ++agentRefreshGeneration;
    const d = await OpsApi.agents(state.projectId, agentsRequestOptions(force, extra));
    if (generation !== agentRefreshGeneration) return;
    if (d && d.ok === false && (d.error_code === 'OPS_AUTH_REQUIRED' || d.error === 'auth_redirect')) {
      window.location.href = '/login';
      return;
    }
    if (!mergeAgentPayload(d)) {
      state.agents = [];
      state.agentsHydrated = false;
      state.agentsUnavailable = true;
    } else {
      state.agentsUnavailable = false;
    }
  }

  let agentRefreshGeneration = 0;
  function startAgentsRealtimeTick() {
    if (state.agentsTickTimer) clearInterval(state.agentsTickTimer);
    let pending = false;
    state.agentsTickTimer = setInterval(async () => {
      if (pending || runtimePoll || state.runtimeAwaitLive) return;
      pending = true;
      try {
        await refreshAgentsIfNeeded(state.runtimeStopping || state.runtimeStarting);
      } finally {
        pending = false;
      }
      if (state.draggingNode) return;
      renderRuntimeNodeList();
      const selected = getNode($("insNodeId")?.value);
      if (selected) updateInspectorHeader(selected);
      renderMonitorPanel(selected?.id);
      if (state.runtimeStopping || state.runtimeStarting) {
        redrawGraph();
        return;
      }
      const modeChanged = inferWorkbenchModeFromRuntime();
      if (modeChanged) applyModeUI();
      syncLiveFlowVisualsForMode();
      syncPartialRecoveryFromAgent();
      if (isRunMode()) reconcileFlowVizWithAgentTruth();
      redrawGraph();
    }, 2000);
  }

  function syncFlowViz(mode, nodeIds, statusByNode, opts) {
    const nset = new Set((nodeIds || []).filter(Boolean));
    const edgesEnabled = !!(opts && opts.edgesEnabled);
    const eset = new Set();
    if (edgesEnabled) {
      (state.topology.edges || []).forEach((e) => {
        if (nset.has(e.from) && nset.has(e.to)) eset.add(e.id);
      });
    }
    state.flowViz.mode = mode || "";
    state.flowViz.nodes = nset;
    state.flowViz.edges = eset;
    state.flowViz.statusByNode = statusByNode || {};
    state.flowViz.edgesEnabled = edgesEnabled;

  }

  function clearFlowViz(force, reason) {
    dbg("clearFlowViz", { force: !!force, reason: reason || "", mode: state.mode, runtimeSteady: !!state.runtimeSteady });
    if (!force && state.mode === "run" && healthyRunningNodeIdSet().size > 0 && (state.runtimeSteady || liveRunningNodeIdSet().size > 0)) {
      logMode("已忽略一次可视化清理请求（运行态保护中）", "warn");
      return;
    }
    if (state.flowViz.replayTimer) {
      clearInterval(state.flowViz.replayTimer);
      state.flowViz.replayTimer = null;
    }
    state.flowViz.mode = "";
    state.flowViz.nodes = new Set();
    state.flowViz.edges = new Set();
    state.flowViz.statusByNode = {};

    state.flowViz.history = [];
    state.flowViz.edgesEnabled = false;
  }

  function pushFlowSnapshot() {
    const snap = {
      ts: Date.now(),
      mode: state.flowViz.mode,
      nodes: Array.from(state.flowViz.nodes || []),
      edges: Array.from(state.flowViz.edges || []),
      statusByNode: Object.assign({}, state.flowViz.statusByNode || {}),

    };
    const h = state.flowViz.history || [];
    h.push(snap);
    const minTs = Date.now() - 10000;
    state.flowViz.history = h.filter((x) => x && x.ts >= minTs).slice(-80);
  }
