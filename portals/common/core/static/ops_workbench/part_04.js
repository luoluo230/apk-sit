  function resolveWorkbenchModePreferences(meta) {
    const serverLocked = String((meta || {}).workbench_locked_mode || "");
    const serverMode = String((meta || {}).workbench_mode || "");
    let localMode = "";
    let localLocked = "";
    try {
      const raw = localStorage.getItem(modeStorageKey());
      if (raw) {
        const obj = JSON.parse(raw);
        localMode = String((obj || {}).mode || "");
        localLocked = String((obj || {}).lockedMode || ((obj || {}).modeLocked ? localMode : "") || "");
      }
    } catch (_) {}

    state.lockedMode = "";
    if (serverLocked && ["edit", "run", "test"].includes(serverLocked)) {
      state.lockedMode = serverLocked;
      state.mode = serverLocked;
      return;
    }
    if (!meta?.workbench_mode_updated_at && localLocked && ["edit", "run", "test"].includes(localLocked)) {
      state.lockedMode = localLocked;
      state.mode = localLocked;
      return;
    }
    if (serverMode && ["edit", "run", "test"].includes(serverMode)) {
      state.mode = serverMode;
      return;
    }
    if (localMode && ["edit", "run", "test"].includes(localMode)) {
      state.mode = localMode;
    }
  }

  function inferWorkbenchModeFromRuntime() {
    let changed = enforceLockedMode();
    if (state.lockedMode) return changed;
    if (clusterServicesRunning()) {
      if (state.mode !== "run") {
        state.mode = "run";
        if (!state.autoRunModeLogged) {
          logMode("检测到架构服务已运行，自动进入运行模式", "");
          state.autoRunModeLogged = true;
        }
        persistWorkbenchMode();
        return true;
      }
      return changed;
    }
    if (isTestInProgress() && state.mode !== "test") {
      state.mode = "test";
      return true;
    }
    return changed;
  }

  function liveRunningNodeIdSet() {
    const ids = new Set();
    if (!isRuntimeVizMode()) return ids;
    (state.topology.nodes || []).forEach((n) => {
      if ((n.ui || {}).list_only) return;
      const ag = resolveAgentForNode(n);
      const aid = String((state.nodeBindings || {})[n.id] || (ag && ag.agent_id) || "");
      if (nodeIsLiveRunning(n, ag, aid)) ids.add(String(n.id));
    });
    return ids;
  }

  function edgeIsLiveRunning(edge, liveNodeIds) {
    if (!isRuntimeVizMode() || !edge) return false;
    if (!state.flowViz.edgesEnabled) return false;
    const fromId = String(edge.from || "");
    const toId = String(edge.to || "");
    if (!liveNodeIds.has(fromId) || !liveNodeIds.has(toId)) return false;
    const toFlowSt = String((state.flowViz.statusByNode || {})[toId] || "").toUpperCase();
    if (toFlowSt && ["FAILED", "TIMEOUT", "CANCELED", "OFFLINE", "ERROR", "PENDING", "LEASED", "STARTING", "SKIPPED", "STOPPED"].includes(toFlowSt)) return false;
    return true;
  }

  function buildSequentialFlowVizFromItems(items, op, terminal) {
    const stopping = op === "stop";
    const healthy = healthyRunningNodeIdSet();
    const tasks = new Map();
    const statusByNode = {};
    const vizNodes = [];
    let successCount = 0;
    (items || []).forEach((item) => {
      const id = String(item?.node_id || "");
      if (!id) return;
      const status = String(item.status || "").toUpperCase();
      const action = stopping ? "停止" : "启动";
      const failed = ["FAILED", "TIMEOUT", "CANCELED"].includes(status);
      if (status === "FAILED" && item.approval_id && !item.job_id) {
        tasks.set(id, {label: "待审批", tone: "pending"});
      } else if (failed) {
        const suffix = {FAILED: "失败", TIMEOUT: "超时", CANCELED: "取消"}[status];
        tasks.set(id, {label: action + suffix, tone: "error"});
        statusByNode[id] = status;
      } else if (!terminal && ["PENDING", "QUEUED"].includes(status)) {
        tasks.set(id, {label: "待" + action, tone: "pending"});
        statusByNode[id] = "PENDING";
      } else if (!terminal && ["LEASED", "RUNNING"].includes(status)) {
        tasks.set(id, {label: action + "中", tone: "busy"});
        statusByNode[id] = stopping ? "STOPPING" : "STARTING";
      } else if (status === "SUCCESS" && !stopping && healthy.has(id)) {
        statusByNode[id] = "RUNNING";
        successCount += 1;
      }
      if (statusByNode[id]) vizNodes.push(id);
    });
    const edgesEnabled = !stopping && successCount > 0 && successCount === items.length && clusterServicesRunning();
    return {statusByNode, vizNodes, edgesEnabled, tasks};
  }

  function renderProbeSummary(nodes, healthy) {
    const pill = $("runtimeStatusPill");
    if (!pill) return;
    const allStopped = nodes.length && nodes.every((n) => {
      const agent = resolveAgentForNode(n);
      return serviceRuntimeStatusForNode(agent, n.id)?.text === "已停止";
    });
    let text = "状态未知";
    let tone = "warn";
    if (state.agentsUnavailable) text = "探活中断";
    else if (state.runtimePollInterrupted) text = "跟踪中断";
    else if (healthy.size && healthy.size === nodes.length) {
      text = "运行中";
      tone = "ok";
    } else if (healthy.size) text = "部分运行 " + healthy.size + "/" + nodes.length;
    else if (state.runtimeStarting || state.runtimeAwaitLive) text = "等待探活";
    else if (allStopped) {
      text = "已停止";
      tone = "muted";
    }
    pill.textContent = text;
    pill.className = "state-pill state-" + tone;
    return text;
  }

  function refreshProbeSummary() {
    const nodes = (state.topology.nodes || []).filter((n) => !(n.ui || {}).list_only);
    return renderProbeSummary(nodes, healthyRunningNodeIdSet());
  }

  function syncPartialRecoveryFromAgent() {
    if (!state.runtimePartialRecovery || state.runtimeSteady) return false;
    const nodes = (state.topology.nodes || []).filter((n) => !(n.ui || {}).list_only);
    if (!nodes.length) return false;
    const healthy = healthyRunningNodeIdSet();
    if (!healthy.size) return false;
    const statusByNode = {};
    Array.from(healthy).forEach((nid) => { statusByNode[nid] = "RUNNING"; });
    const allHealthy = healthy.size >= nodes.length;
    syncFlowViz("run", Array.from(healthy), statusByNode, { edgesEnabled: allHealthy });
    redrawGraph();
    if (allHealthy) {
      state.runtimePartialRecovery = false;
      logMode("Agent 侧节点已全部就绪，拓扑连线动画已同步开启", "ok");
      finalizeRuntimeStartSteady(state.runtimeRunId || "");
      return true;
    }
    return true;
  }

  function modeStorageKey() {
    return MODE_STORAGE_KEY + ":" + [state.projectId, state.envKey, state.topologyId].map((x) => String(x || "")).join(":");
  }

  function isModeLocked() {
    return !!state.lockedMode;
  }

  function isTestInProgress() {
    if (state.mode !== "test") return false;
    if (state.runtimePollTimer && state.runtimeRunId) return true;
    return !!(state.flowViz.mode === "test" && state.flowViz.nodes && state.flowViz.nodes.size);
  }

  function reconcileFlowVizWithAgentTruth() {
    if (!isRunMode()) return;
    const nodes = (state.topology.nodes || []).filter((n) => !(n.ui || {}).list_only);
    const healthy = healthyRunningNodeIdSet();
    renderProbeSummary(nodes, healthy);
    if (state.runtimeStopping || state.runtimeStarting) return;
    if (!healthy.size) {
      if (state.flowViz.mode === "run" || state.runtimeSteady || state.agentsUnavailable) {
        clearFlowViz(true, "reconcile-all-stopped");
        state.runtimeSteady = false;
        state.runtimePartialRecovery = false;
      }
      return;
    }
    const statusByNode = {};
    Array.from(healthy).forEach((nid) => { statusByNode[nid] = "RUNNING"; });
    const allHealthy = healthy.size >= nodes.length;
    syncFlowViz("run", Array.from(healthy), statusByNode, { edgesEnabled: allHealthy });
    state.runtimeSteady = allHealthy;
  }

  function syncLiveFlowVisualsForMode() {
    if (!isRuntimeVizMode()) return;
    if (state.runtimeStopping) return;
    if (state.runtimePartialRecovery) return;
    if (state.mode === "test" && !isTestInProgress()) return;
    if (isRunMode()) {
      reconcileFlowVizWithAgentTruth();
      return;
    }
    const liveIds = liveRunningNodeIdSet();
    const healthyIds = healthyRunningNodeIdSet();
    const sourceIds = liveIds.size ? liveIds : healthyIds;
    if (!sourceIds.size) return;
    const statusByNode = {};
    sourceIds.forEach((nid) => { statusByNode[nid] = "RUNNING"; });
    syncFlowViz("test", Array.from(sourceIds), statusByNode, { edgesEnabled: sourceIds.size >= (state.topology.nodes || []).filter((n) => !(n.ui || {}).list_only).length });
  }

  function applyWorkbenchModeFromMeta(meta) {
    resolveWorkbenchModePreferences(meta);
  }

  async function persistWorkbenchMode(opts) {
    if (state.readOnly) return false;
    const scope = queryStringForScope();
    const payload = Object.assign(currentScope(), {
      expected_locked_mode: state.topology.meta?.workbench_locked_mode || "",
      workbench_mode: state.mode,
      workbench_locked_mode: opts && Object.prototype.hasOwnProperty.call(opts, "lockedMode")
        ? (opts.lockedMode || "")
        : (state.lockedMode || ""),
    });
    try {
      const r = await OpsApi.saveWorkbenchMode(payload);
      if (scope !== queryStringForScope()) return false;
      if (r?.error === "mode_lock_conflict") {
        Object.assign(state.topology.meta, {
          workbench_mode: r.workbench_mode,
          workbench_locked_mode: r.workbench_locked_mode,
          workbench_mode_updated_at: r.workbench_mode_updated_at,
        });
      }
      if (r && r.ok !== false && state.topology.meta) {
        state.topology.meta.workbench_mode = r.workbench_mode || state.mode;
        state.topology.meta.workbench_locked_mode = r.workbench_locked_mode != null ? r.workbench_locked_mode : (state.lockedMode || "");
        state.topology.meta.workbench_mode_updated_at = r.workbench_mode_updated_at || "";
        saveModeState();
        return true;
      }
      toast(r?.message || "模式保存失败，请重试", "error");
    } catch (_) {
      if (scope !== queryStringForScope()) return false;
      toast("模式保存失败，请重试", "error");
    }
    state.mode = state.topology.meta.workbench_mode || "edit";
    state.lockedMode = state.topology.meta.workbench_locked_mode || "";
    saveModeState();
    applyModeUI();
    return false;
  }

  function trySetMode(next, opts) {
    const mode = String(next || "edit");
    if (!["edit", "run", "test"].includes(mode)) return false;
    if (state.lockedMode && mode !== state.lockedMode) {
      toast("当前已锁定为" + (MODE_LABELS[state.lockedMode] || state.lockedMode) + "，无法切换", "warn");
      applyModeUI();
      return false;
    }
    if (state.mode === mode) return true;
    state.mode = mode;
    applyModeUI();
    if (!(opts && opts.silent)) logMode("切换到" + (MODE_LABELS[mode] || mode));
    saveModeState();
    if (!(opts && opts.skipPersist)) persistWorkbenchMode({ lockedMode: state.lockedMode || "" });
    return true;
  }

  async function lockCurrentMode() {
    if (state.readOnly) return;
    state.lockedMode = state.mode;
    applyModeUI();
    if (!await persistWorkbenchMode({ lockedMode: state.lockedMode })) return;
    logMode("模式已锁定为" + (MODE_LABELS[state.lockedMode] || state.lockedMode));
    toast("已锁定 · " + (MODE_LABELS[state.lockedMode] || state.lockedMode), "ok");
  }

  async function unlockMode() {
    if (state.readOnly) return;
    state.lockedMode = "";
    applyModeUI();
    if (!await persistWorkbenchMode({ lockedMode: "" })) return;
    logMode("模式已解锁");
    toast("模式已解锁", "ok");
  }

  function saveModeState() {
    try {
      localStorage.setItem(modeStorageKey(), JSON.stringify({
        mode: state.mode,
        lockedMode: state.lockedMode || "",
        ts: Date.now(),
      }));
    } catch (_) {}
  }

  function loadModeStateFromLocal() {
    resolveWorkbenchModePreferences(state.topology && state.topology.meta);
  }

  function saveRuntimeState() {
    try {
      localStorage.setItem(RUNTIME_STORAGE_KEY + ":" + queryStringForScope(), JSON.stringify({
        runId: state.runtimeRunId || "",
        runtimeSteady: !!state.runtimeSteady,
        requestedOp: state.runtimeRequestedOp || "",
        ts: Date.now(),
      }));
    } catch (_) {}
  }

  function loadRuntimeState() {
    try {
      const raw = localStorage.getItem(RUNTIME_STORAGE_KEY + ":" + queryStringForScope());
      if (!raw) return;
      const obj = JSON.parse(raw);
      const runId = String((obj || {}).runId || "");
      if (runId) state.runtimeRunId = runId;
      state.runtimeSteady = false;
      state.runtimeRequestedOp = String((obj || {}).requestedOp || "");
    } catch (_) {}
  }

  function logMode(message, level) {
    appendWorkbenchLog($("modeLog"), message, level);
  }

  function appendJsonDetail(title, obj) {
    const box = $("modeLogDetails");
    if (!box) return;
    const wrap = document.createElement("details");
    wrap.className = "mode-json";
    const sm = document.createElement("summary");
    sm.textContent = title;
    const pre = document.createElement("pre");
    try {
      pre.textContent = JSON.stringify(obj == null ? {} : obj, null, 2);
    } catch (_) {
      pre.textContent = String(obj);
    }
    wrap.appendChild(sm);
    wrap.appendChild(pre);
    box.prepend(wrap);
    trimLog(box);
  }

  function testLogHeader(title, detail) {
    logMode("========== " + title + " ==========");
    if (detail) logMode(detail);
  }

  function testLogKV(key, value) {
    let v = value;
    if (typeof v === "object") {
      try { v = JSON.stringify(v); } catch (_) { v = String(v); }
    }
    logMode("  - " + key + ": " + String(v == null ? "" : v));
  }
