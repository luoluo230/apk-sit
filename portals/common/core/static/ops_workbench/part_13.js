  let nodeSavePending = false;
  async function saveNode() {
    if (nodeSavePending) return;
    nodeSavePending = true;
    syncInspectorPermissions(displayWorkbenchMode());
    try {
      await persistSelectedNode();
    } finally {
      nodeSavePending = false;
      syncInspectorPermissions(displayWorkbenchMode());
    }
  }

  async function persistSelectedNode() {
    if (!isEditMode()) { toast("仅编辑模式可保存节点属性", "warn"); return; }
    if (inspectorPortIds.some(id => $(id) && !$(id).validity.valid)) {
      toast("端口须为 1 至 65535 的整数，或留空", "warn");
      return;
    }
    const id = selectedNodeId();
    if (!id) { toast("请先选中要保存的节点", "warn"); return; }
    const current = getNode(id);
    if (!current) { toast("节点不存在或已被删除", "error"); return; }
    const scope = editScope();
    const binding = pendingBindingNode === id ? {
      ...scope, node_id: id, agent_id: $("insNodePrimaryAgent")?.value || "",
      service_id: $("insNodeService")?.value || "",
    } : null;
    const n = structuredClone(current);
    const layoutPos = nodeCoords(n);
    n.name = String((($("insNodeName") || {}).value || n.name || n.id || "")).trim() || n.id;
    n.role = ($("insNodeRole") && $("insNodeRole").value) || n.role;
    n.bizStatus = ($("insNodeBizStatus") && $("insNodeBizStatus").value) || n.bizStatus;
    const kindDisplay = String(($("insNodeKindDisplay") || {}).value || "").trim();
    n.kind = kindDisplay === "game" ? "game" : inferKind(n.role, ($("insNodeKind") && $("insNodeKind").value) || n.kind);
    const card = $("nodeInspectorCard");
    const nodesLayout = card && card.getAttribute("data-inspector-layout") === "nodes";
    if (nodesLayout) {
      n.group = String($("insNodeOwner")?.value ?? n.group ?? "").trim();
      if ($("insNodeOwnerDisplay")) n.owner = String($("insNodeOwnerDisplay").value || n.owner || "运维团队");
    }
    if ($("insNodeDesc")) n.desc = $("insNodeDesc").value;
    if ($("insNodeNotes")) n.notes = String($("insNodeNotes").value || "").trim();
    n.tags = String(($("insNodeTags") || {}).value || "").split(",").map((x) => x.trim()).filter(Boolean);
    const colorRaw = String(($("insNodeColor") && $("insNodeColor").value) || "").trim();
    if (colorRaw && !/^#([0-9a-fA-F]{3}|[0-9a-fA-F]{6})$/.test(colorRaw)) {
      toast("颜色格式无效，请使用 #RGB 或 #RRGGBB", "warn");
      return;
    }
    n.ui = n.ui || {};
    n.ui.color = normalizeHexColor(colorRaw || n.ui.color, n.ui.color || "#0f172a");
    n.ui.remote = n.ui.remote || {};
    const remotePort = Number($("insNodeRemotePort").value);
    n.ui.remote.port = (Number.isFinite(remotePort) && remotePort > 0) ? remotePort : 0;
    if (isInfraDaemonNode(n)) {
      n.daemon_port = (Number.isFinite(remotePort) && remotePort > 0) ? remotePort : 0;
      if ($("insNodeDaemonStart")) n.daemon_start_cmd = String($("insNodeDaemonStart").value || "").trim();
      if ($("insNodeDaemonStop")) n.daemon_stop_cmd = String($("insNodeDaemonStop").value || "").trim();
    }
    const epText = String(($("insNodeEndpoints") && $("insNodeEndpoints").value) || "").trim();
    n.ui.network = { endpoints: epText ? epText.split(",").map((x) => x.trim()).filter(Boolean) : [] };
    n.ui.ports = normalizePorts(n.kind, n.ui.ports);
    n.ui.x = layoutPos.x;
    n.ui.y = layoutPos.y;

    const patch = {
      name: n.name,
      role: n.role,
      kind: n.kind,
      desc: n.desc,
      group: n.group,
      notes: n.notes,
      bizStatus: n.bizStatus,
      owner: n.owner,
      x: layoutPos.x,
      y: layoutPos.y,
      ui: Object.assign({}, n.ui, { x: layoutPos.x, y: layoutPos.y }),
      tags: n.tags,
    };
    if (isInfraDaemonNode(n)) {
      patch.daemon_port = n.daemon_port || n.ui.remote.port || 0;
      patch.daemon_start_cmd = n.daemon_start_cmd || "";
      patch.daemon_stop_cmd = n.daemon_stop_cmd || "";
    }
    const nodeRes = await OpsApi.updateNode({ ...scope, node_id: id, patch });
    if (queryStringForScope(scope) !== queryStringForScope()) return;
    if (!nodeRes?.ok || !mergeServerNode(id, nodeRes.topology?.nodes)) {
      toast(nodeRes?.message || nodeRes?.error || "保存节点失败", "error");
      appendJsonDetail("节点保存失败 " + id, nodeRes || {});
      return;
    }
    state.topology.meta.updated_at = nodeRes.topology.meta.updated_at;
    pushHistory();
    redrawGraph();
    renderRuntimeNodeList();
    if (binding) {
      binding.expected_revision = nodeRes.topology.meta.updated_at;
      const result = binding.service_id ? await OpsApi.bindNodeService(binding) : await OpsApi.bindNodeAgent(binding);
      if (queryStringForScope(scope) !== queryStringForScope()) return;
      if (!result?.ok) {
        toast("节点属性已保存，绑定失败，请重试", "error");
        appendJsonDetail("节点绑定失败 " + id, result || {});
        return;
      }
      state.nodeBindings = result.bindings || state.nodeBindings;
      state.serviceBindings = result.service_bindings || state.serviceBindings;
      redrawGraph();
      renderRuntimeNodeList();
    }
    toast(binding ? "节点与绑定信息已保存" : "节点属性已保存", "ok");
    logMode("节点保存成功: " + id);
    logDeployment("节点 " + id + (binding ? " 属性与绑定已更新" : " 属性已更新"), "info");
    if (selectedNodeId() === id) openNodeEditor(id);
  }

  // Flow control owns dispatch and approval. Preflight must never launch a process.
  async function checkAgentBindings(nodeIds) {
    const originalScope = queryStringForScope();
    await refreshAgentsIfNeeded(true);
    const failures = [];
    if (originalScope !== queryStringForScope()) {
      return {ok: false, failures: [{message: "拓扑已变更，请重新选择"}]};
    }
    for (const node_id of new Set(nodeIds)) {
      const aid = state.nodeBindings?.[node_id];
      const agent = effectiveAgents().find(a => a.agent_id === aid);
      let message;
      if (!aid) message = "节点未绑定 Agent";
      else if (!agent) message = "当前环境中未找到绑定的 Agent";
      else if (agent.probe_status !== "PASS") message = "Agent 连通性检测未通过";
      if (message) failures.push({node_id, message});
    }
    return {ok: !failures.length, failures};
  }

  async function deleteNode() {
    const nodeId = String(($("insNodeId").value || "")).trim();
    if (!nodeId) return;
    if (!isEditMode()) { toast("仅编辑模式可删除节点", "warn"); return; }
    if (!window.confirm("删除该节点及其所有关联连线？")) return;
    const d = await OpsApi.deleteNode(Object.assign(editScope(), { node_id: nodeId }));
    if (!d.ok) { toast(d.message || d.error || "删除节点失败", "error"); logMode("删除节点失败: " + (d.message || d.error || "未知错误"), "error"); return; }
    state.topology = d.topology || state.topology;
    state.nodeBindings = d.bindings || state.nodeBindings;
    state.selection.nodes.clear();
    state.selection.edgeId = "";
    closeNodeEditor();
    redrawGraph();
    renderRuntimeNodeList();
    toast("节点已删除", "ok");
    logMode("删除节点成功: " + nodeId);
  }

  function deleteSelectedNode() {
    const ids = Array.from(state.selection.nodes || []);
    if (!ids.length) return;
    $("insNodeId").value = ids[0];
    deleteNode();
  }

  async function autoBindAgents() {
    const d = await OpsApi.autoBindAgents(editScope());
    if (!d || d.ok === false) {
      toast((d && (d.message || d.error)) || "自动绑定失败", "error");
      return;
    }
    state.nodeBindings = d.bindings || state.nodeBindings;
    state.serviceBindings = d.service_bindings || state.serviceBindings;
    if (selectedNodeId()) fillAgentSelect(selectedNodeId());
    drawNodes();
    renderRuntimeNodeList();
    toast(`自动绑定完成：成功 ${d.bound_count || 0}，跳过 ${d.skipped_count || 0}`, "ok");
    logMode(`自动绑定完成：成功 ${d.bound_count || 0}，跳过 ${d.skipped_count || 0}`);
    logDeployment("自动绑定 Agent：成功 " + (d.bound_count || 0) + "，跳过 " + (d.skipped_count || 0), "info");
  }

  function deleteSelectedPort() {
    const id = $("insNodeId").value;
    const n = getNode(id);
    if (!n || !state.selectedPort) { toast("请先选择要删除的针脚", "warn"); return; }
    if (!isEditMode()) { toast("仅编辑模式可删除针脚", "warn"); return; }
    const side = state.selectedPort.side;
    const pid = String(state.selectedPort.id || "");
    const ports = ((n.ui && n.ui.ports && n.ui.ports[side]) || []);
    if (!ports.length) return;
    if (ports.length <= 1) { toast("该侧至少保留一个针脚", "warn"); return; }
    if (countLinks(n.id, side, pid) > 0) { toast("该针脚仍有连线，请先删连线", "warn"); return; }
    const next = ports.filter((p) => String(p.id) !== pid);
    n.ui.ports[side] = next;
    state.selectedPort = null;
    refreshPortSummary(n);
    renderPortLists(n);
    redrawGraph();
    logMode("删除针脚: " + n.id + ":" + side + ":" + pid);
  }

  async function runFullLifecycle(start) {
    const disabled = start && state.topology.nodes.find(node => node.ui?.disabled);
    if (disabled) {
      const message = "节点 " + disabled.id + " 已禁用，请恢复或移除后再启动全流程";
      toast(message, "warn");
      logMode(message, "warn");
      return;
    }
    const op = start ? "start" : "stop";
    state.runtimeRequestedOp = op;
    state.runtimePartialRecovery = false;
    state.runtimeEdgesLogged = false;
    dbg("runFullLifecycle-click", { op, mode: state.mode, lockedMode: state.lockedMode || "", currentRunId: state.runtimeRunId || "" });
    stopRuntimePolling();
    stopRuntimeLiveWait();
    state.runtimeStopping = !start;
    state.runtimeTasks.clear();
    state.runtimePollInterrupted = false;
    clearFlowViz(true, "before-control");
    state.runtimeSteady = false;
    state.runtimePartialRecovery = false;
    state.runtimeLastStatus = "";
    state.runtimeLogSeen = new Set();
    state.runtimeProgressSig = "";
    state.runtimeStarting = !!start;
    logMode(start ? "开始一键启动全流程" : "开始一键停止全流程");
    if (start && !isRuntimeTopologyProject()) {
      const startupNodes = (state.topology.nodes || []).map((n) => n.id);
      const pre = await checkAgentBindings(startupNodes);
      if (!pre.ok) {
        state.runtimeStarting = false;
        toast("请先核对节点绑定和 Agent 连通性", "error");
        appendJsonDetail("运行前置校验失败节点清单", pre.failures);
        return;
      }
    } else if (start) {
      logMode("Runtime 拓扑：跳过 Agent 前置校验，改走集群级直连启动");
    }
    const d = await OpsApi.runtimeFlowControl(Object.assign(currentScope(), { op }));
    if (!d || d.ok === false) {
      if (!start) state.runtimeStopping = false;
      if (start) state.runtimeStarting = false;
      if (start) {
        clearFlowViz(true, "runFullLifecycle-start-failed");
        redrawGraph();
      }
      toast((d && d.message) || "运行请求失败", "error");
      logMode("运行请求失败: " + ((d && (d.message || d.error)) || "未知错误"), "error");
      if (d && d.logs) appendRuntimeLogs(d.logs);
      if (d && d.status) {
        state.runtimeLastStatus = String(d.status).toLowerCase();
        updateRuntimeSummary(d);
      }
      return;
    }
    state.runtimeRunId = String(d.run_id || "");
    updateRuntimeSummary(d);
    saveRuntimeState();
    dbg("runtime-flow-control-return", { op, runId: state.runtimeRunId, items: (d.items || []).length, status: d.status || "" });
    appendRuntimeLogs(d.logs || []);
    const total = (d.items || []).length;
    logMode("已提交编排，run_id=" + state.runtimeRunId + "，节点任务数=" + total);
    logDeployment((start ? "一键启动" : "一键停止") + "全流程已提交 run_id=" + state.runtimeRunId, "info");
    toast((start ? "启动" : "停止") + "任务已入队，开始实时跟踪", "ok");
    await pollRuntimeRun(state.runtimeRunId);
    const terminal = String(state.runtimeLastStatus || String(d.status || "")).toLowerCase();
    if (state.runtimeRunId && !state.runtimePollTimer && !state.runtimeAwaitLive && terminal !== "success" && terminal !== "failed") {
      state.runtimePollTimer = setInterval(() => { pollRuntimeRun(state.runtimeRunId); }, 1200);
    }
  }

