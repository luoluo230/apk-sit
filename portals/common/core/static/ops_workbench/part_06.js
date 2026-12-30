  function replayFailureFlow() {
    const h = (state.flowViz.history || []).slice(-80);
    if (!h.length) return;
    const minTs = Date.now() - 10000;
    const frames = h.filter((x) => x.ts >= minTs);
    if (!frames.length) return;
    if (state.flowViz.replayTimer) clearInterval(state.flowViz.replayTimer);
    let i = 0;
    logMode("失败回放开始（最近10秒链路）", "warn");
    state.flowViz.replayTimer = setInterval(() => {
      const f = frames[i];
      if (!f) return;
      state.flowViz.mode = f.mode || "run";
      state.flowViz.nodes = new Set(f.nodes || []);
      state.flowViz.edges = new Set(f.edges || []);
      state.flowViz.statusByNode = Object.assign({}, f.statusByNode || {});
      redrawGraph();
      i += 1;
      if (i >= frames.length) {
        clearInterval(state.flowViz.replayTimer);
        state.flowViz.replayTimer = null;
        logMode("失败回放结束", "warn");
      }
    }, 180);
  }

  function appendRuntimeLogs(logs) {
    (logs || []).forEach((row) => {
      if (!row || typeof row !== "object") return;
      const sig = [row.ts || "", row.node_id || "", row.job_id || "", row.message || ""].join("|");
      if (state.runtimeLogSeen.has(sig)) return;
      state.runtimeLogSeen.add(sig);
      const level = String(row.level || "").toLowerCase();
      logMode(String(row.message || ""), level === "error" ? "error" : (level === "warn" ? "warn" : ""));
    });
  }

  function runtimeApprovalMessage(data) {
    if (!data.approval_ids?.length) return "";
    const action = data.op === "stop" ? "停止" : "启动";
    return "待审批节点尚未派发。审批单 " + data.approval_ids.join("、") + "。审批通过后请重新" + action + "。";
  }

  function updateRuntimeSummary(snapshot) {
    const data = snapshot || {};
    const total = Number(data.total || 0);
    const done = Number(data.done || 0);
    const running = Number(data.running || 0);
    const success = Number(data.success || 0);
    const failed = Number(data.execution_failed ?? data.failed ?? 0);
    const warn = Number(data.warn || 0) + (data.approval_ids?.length || 0);
    const notice = $("runtimeApprovalNotice");
    if (notice) {
      notice.textContent = runtimeApprovalMessage(data);
      notice.hidden = !notice.textContent;
    }
    const pct = Number.isFinite(Number(data.progress_pct))
      ? Math.max(0, Math.min(100, Math.round(Number(data.progress_pct))))
      : (total > 0 ? Math.max(0, Math.min(100, Math.round((done / total) * 100))) : 0);
    if ($("runtimeRunIdValue")) $("runtimeRunIdValue").textContent = String(data.run_id || state.runtimeRunId || "-");
    if ($("runtimeStartedAtValue")) $("runtimeStartedAtValue").textContent = formatTime(data.started_at || data.created_at || "", true);
    if ($("runtimeDurationValue")) $("runtimeDurationValue").textContent = String(data.duration_human || data.duration || "-");
    if ($("runtimeProgressValue")) $("runtimeProgressValue").textContent = pct + "%";
    if ($("runtimeProgressBar")) $("runtimeProgressBar").style.width = pct + "%";
    if ($("runtimeRunningCount")) $("runtimeRunningCount").textContent = String(running);
    if ($("runtimeSuccessCount")) $("runtimeSuccessCount").textContent = String(success);
    if ($("runtimeWarnCount")) $("runtimeWarnCount").textContent = String(warn);
    if ($("runtimeFailedCount")) $("runtimeFailedCount").textContent = String(failed);
  }

  let runtimePoll = null;
  async function pollRuntimeRun(runId) {
    if (!runId || runtimePoll?.id === runId) return;
    const token = {id: runId};
    runtimePoll = token;
    try {
      await readRuntimeRun(runId, token);
    } finally {
      if (runtimePoll === token) runtimePoll = null;
    }
  }

  async function readRuntimeRun(runId, token) {
    await refreshAgentsIfNeeded(!!state.runtimeStopping || !!state.runtimeStarting);
    if (runtimePoll !== token || runId !== state.runtimeRunId) return;
    const d = await OpsApi.runtimeFlowStatus(runId, currentScope());
    if (runtimePoll !== token || runId !== state.runtimeRunId) return;
    if (!d || d.ok === false) {
      const invalid = ["run_scope_mismatch", "run_not_found", "forbidden", "auth_redirect"].includes(d?.error)
        || [401, 403, 404].includes(d?._http_status);
      state.runtimeTasks.clear();
      if (invalid) {
        stopRuntimePolling();
        state.runtimeRunId = "";
        state.runtimeStarting = state.runtimeStopping = false;
        state.runtimePollInterrupted = false;
        updateRuntimeSummary({});
        clearFlowViz(true, "unavailable-run");
        saveRuntimeState();
        logMode("编排记录已失效或无权访问，请重新选择", "error");
      } else if (!state.runtimePollInterrupted) {
        state.runtimePollInterrupted = true;
        logMode("编排跟踪中断，正在重试", "warn");
      }
      refreshProbeSummary();
      renderRuntimeNodeList();
      redrawGraph();
      return;
    }
    if (state.runtimePollInterrupted) {
      logMode("已恢复编排跟踪", "info");
      state.runtimePollInterrupted = false;
    }
    appendRuntimeLogs(d.logs || []);
    if (d.debug && typeof d.debug === "object") {
      dbg("runtime-debug", d.debug);
    }
    const op = String(d.op || "").toLowerCase();
    const effectiveOp = op || String(state.runtimeRequestedOp || "").toLowerCase() || "start";
    const terminal = ["success", "failed"].includes(String(d.status || "").toLowerCase());
    const seqViz = buildSequentialFlowVizFromItems(d.items || [], effectiveOp, terminal);
    state.runtimeTasks = seqViz.tasks;
    state.runtimeStarting = !terminal && effectiveOp === "start";
    state.runtimeStopping = !terminal && effectiveOp === "stop";
    const statusByNode = seqViz.statusByNode;
    const activeNodes = seqViz.vizNodes;
    syncFlowViz("run", activeNodes, statusByNode, { edgesEnabled: seqViz.edgesEnabled });
    if (seqViz.edgesEnabled && !state.runtimeEdgesLogged) {
      state.runtimeEdgesLogged = true;
      logMode("全部节点已就绪，开始连线流量动画", "");
    }
    refreshProbeSummary();
    pushFlowSnapshot();
    updateRuntimeSummary(d);
    redrawGraph();
    renderRuntimeNodeList();
    const curNid = String((($("insNodeId") || {}).value || "")).trim();
    if (curNid) renderMonitorPanel(curNid);
    const total = Number(d.total || 0);
    const done = Number(d.done || 0);
    if (total > 0) {
      const sig = done + "/" + total + "/" + Number(d.execution_failed ?? d.failed ?? 0);
      if (sig !== state.runtimeProgressSig) {
        state.runtimeProgressSig = sig;
        logMode("运行进度: " + done + "/" + total + "，失败 " + Number(d.execution_failed ?? d.failed ?? 0));
      }
    }
    const st = String(d.status || "").toLowerCase();
    const effectiveOpFinal = effectiveOp;
    if (state.runtimeLastStatus !== st) {
      dbg("runtime-status-transition", { from: state.runtimeLastStatus || "-", to: st, op, effectiveOp: effectiveOpFinal, done: Number(d.done || 0), total: Number(d.total || 0), failed: Number(d.execution_failed ?? d.failed ?? 0) });
      state.runtimeLastStatus = st;
    }
    if (st === "success" || st === "failed") {
      stopRuntimePolling();
      state.runtimeStarting = false;
      const ok = st === "success";
      if (!ok) {
        state.runtimeStopping = false;
        stopRuntimeLiveWait();
        if (d.approval_ids?.length && d.execution_failed === 0) {
          const message = runtimeApprovalMessage(d);
          toast(message, "warn");
          logMode(message, "warn");
          return;
        }
        const runningNodes = activeNodes.filter((nid) => statusByNode[nid] === "RUNNING");
        if (runningNodes.length && !d.approval_ids?.length) {
          state.runtimePartialRecovery = true;
          syncFlowViz("run", activeNodes, statusByNode, { edgesEnabled: false });
          redrawGraph();
          toast("部分节点启动失败，已保留成功节点；可在 Agent 修复后自动同步", "warn");
          logMode("运行结束: FAILED（" + runningNodes.length + " 个节点仍运行，等待 Agent 修复同步）", "warn");
          return;
        }
        const errLog = (d.logs || []).slice().reverse().find((row) => String((row && row.level) || "").toLowerCase() === "error");
        const errMsg = errLog ? String(errLog.message || "") : "";
        toast(errMsg || (effectiveOp === "stop" ? "全流程停止失败" : "全流程启动失败") + "，请查看模式日志", "error");
        logMode("运行结束: " + st.toUpperCase() + (errMsg ? (" — " + errMsg) : ""), "warn");
        replayFailureFlow();
        setTimeout(() => {
          if (state.runtimeRunId !== runId || state.runtimeLastStatus !== "failed") return;
          state.runtimeTasks.clear();
          clearFlowViz(true, "pollRuntimeRun-failed-finalize");
          redrawGraph();
        }, 2200);
        return;
      }
      logMode("运行结束: " + st.toUpperCase(), "");
      if (effectiveOpFinal === "start") {
        state.runtimePartialRecovery = false;
        await refreshAgentsIfNeeded(true);
        if (runId !== state.runtimeRunId || state.runtimeStopping) return;
        if (!clusterServicesRunning()) {
          startRuntimeLiveWait(runId);
          return;
        }
        await finalizeRuntimeStartSteady(runId);
        if (state.runtimeSteady) toast("全流程执行完成", "ok");
        return;
      }
      await finalizeRuntimeStop("pollRuntimeRun-stop-success");
      return;
    }
  }

  function inferKind(role, current) {
    const c = String(current || "").toLowerCase();
    if (c === "game") return "standard";
    if (KINDS.includes(c)) return c;
    const r = String(role || "").toLowerCase();
    if (["gateway", "edge"].includes(r)) return "entry";
    if (["database", "cache", "mq", "search", "transport"].includes(r)) return "terminal";
    return "standard";
  }

  function defaultPorts(kind) {
    if (kind === "entry") return { in: [], out: [{ id: "out-1", label: "out-1", kind: "out", max_links: 1 }] };
    if (kind === "terminal") return { in: [{ id: "in-1", label: "in-1", kind: "in", max_links: 1 }], out: [] };
    return {
      in: [{ id: "in-1", label: "in-1", kind: "in", max_links: 1 }],
      out: [{ id: "out-1", label: "out-1", kind: "out", max_links: 1 }],
    };
  }

  function normalizePorts(kind, ports) {
    const base = defaultPorts(kind);
    if (!ports || typeof ports !== "object") return base;
    const out = { in: [], out: [] };
    ["in", "out"].forEach((side) => {
      const rows = Array.isArray(ports[side]) ? ports[side] : [];
      rows.forEach((p, i) => {
        const id = String((p && p.id) || (side + "-" + (i + 1)));
        out[side].push({
          id,
          label: String((p && p.label) || id),
          kind: side,
          max_links: 1,
          required: !!(p && p.required),
        });
      });
    });
    if (kind === "entry") { out.in = []; if (!out.out.length) out.out = base.out; }
    if (kind === "terminal") { out.out = []; if (!out.in.length) out.in = base.in; }
    if (kind === "standard") { if (!out.in.length) out.in = base.in; if (!out.out.length) out.out = base.out; }
    return out;
  }

  function countLinks(nodeId, side, portId) {
    return (state.topology.edges || []).filter((e) => side === "in"
      ? (e.to === nodeId && String(e.to_port) === String(portId))
      : (e.from === nodeId && String(e.from_port) === String(portId))).length;
  }

  function world(clientX, clientY) {
    const r = $("canvasShell").getBoundingClientRect();
    const v = view();
    return { x: (clientX - r.left - v.x) / v.zoom, y: (clientY - r.top - v.y) / v.zoom };
  }

  function centerWorld() {
    const r = $("canvasShell").getBoundingClientRect();
    return world(r.left + r.width / 2, r.top + r.height / 2);
  }

  function portAnchor(node, side, portId) {
    const ports = (((node.ui || {}).ports || {})[side] || []);
    const idx = Math.max(0, ports.findIndex((p) => String(p.id) === String(portId)));
    const rowGap = 24;
    const topPad = 10;
    const dotRadius = 6;
    const y = Number(node.ui.y || 0) + topPad + dotRadius + idx * rowGap;
    return side === "out" ? { x: node.ui.x + node.ui.w, y } : { x: node.ui.x, y };
  }

  function cssEsc(value) {
    if (window.CSS && typeof window.CSS.escape === "function") return window.CSS.escape(String(value || ""));
    return String(value || "").replace(/\\/g, "\\\\").replace(/"/g, '\\"');
  }

  function structuredMode() {
    return true;
  }

  function graphOut() {
    const out = Object.create(null);
    (state.topology.nodes || []).forEach((n) => {
      if (n && n.id) out[n.id] = out[n.id] || [];
    });
    (state.topology.edges || []).forEach((e) => {
      if (!e || !e.from || !e.to) return;
      if (!out[e.from]) out[e.from] = [];
      if (!out[e.from].includes(e.to)) out[e.from].push(e.to);
    });
    return out;
  }
