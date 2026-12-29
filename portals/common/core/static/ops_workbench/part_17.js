  function bindEventsActions() {
    $("btnManageBlueprints").onclick = toggleBlueprintOptions;
    $("topologyManagerModal").addEventListener("keydown", handleManagerKey);
    $("topologyCreateEnv").onchange = refreshCopySources;
    $("topologyCopySource").onchange = (event) => {
      const source = event.target;
      if (source.value) $("topologyCreateBlueprint").value = "";
      if (source.dataset.reselect && source.selectedIndex > 0) {
        delete source.dataset.reselect;
        source.options[0].remove();
        $("topologyCreateError").textContent = "";
      }
    };
    $("topologyCreateBlueprint").onchange = (event) => {
      if (event.target.value) $("topologyCopySource").value = "";
    };
    $("topologyManagerPageSize").onchange = (event) => {
      state.topologyManagerPageSize = Number(event.target.value);
      state.topologyManagerPage = 1;
      renderTopologyManagerList();
    };
    if ($("btnExportLogs")) $("btnExportLogs").onclick = exportCurrentLogs;
    const settings = $("logSettings");
    const trigger = $("btnLogSettings");
    trigger.setAttribute("aria-controls", settings.id);
    trigger.setAttribute("aria-expanded", "false");
    trigger.onclick = () => {
      settings.hidden = !settings.hidden;
      trigger.setAttribute("aria-expanded", String(!settings.hidden));
      if (!settings.hidden) $("logLimit").focus();
      else trigger.focus();
    };
    $("logLimit").onchange = () => {
      ["modeLog", "modeLogDetails", "deploymentLogMirror"].forEach(id => trimLog($(id)));
    };
    const fullscreen = $("btnLogFullscreen");
    const logCard = fullscreen.closest(".topology-log-card");
    fullscreen.onclick = () => {
      const active = logCard.classList.toggle("is-fullscreen");
      fullscreen.title = active ? "退出全屏" : "全屏";
      fullscreen.setAttribute("aria-pressed", String(active));
      fullscreen.querySelector("path").setAttribute("d", active
        ? "M9 4v5H4m11-5v5h5M9 20v-5H4m11 5v-5h5"
        : "M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5");
    };
    document.addEventListener("keydown", (event) => {
      if (event.key !== "Escape" || event.defaultPrevented) return;
      if (!settings.hidden) trigger.click();
      else if (logCard.classList.contains("is-fullscreen")) fullscreen.click();
    });
    if ($("zoomResetBtn")) $("zoomResetBtn").onclick = () => {
      fitGraphToViewport();
      renderScene();
    };
    if ($("zoomInBtn")) $("zoomInBtn").onclick = () => { state.topology.meta.viewport.zoom = Math.min(2.5, Number(view().zoom || 1) * 1.1); renderScene(); };
    if ($("zoomOutBtn")) $("zoomOutBtn").onclick = () => { state.topology.meta.viewport.zoom = Math.max(0.1, Number(view().zoom || 1) * 0.9); renderScene(); };
    bindLayoutSpacingControls();
    if ($("btnValidateTopology")) $("btnValidateTopology").onclick = () => {
      const result = validateTopologyLocal();
      logMode(result.ok ? "拓扑校验通过" : "拓扑校验发现问题", result.ok ? "info" : "warn");
      if (result.ok) {
        toast("拓扑校验通过", "ok");
      } else {
        toast("拓扑校验发现问题", "warn");
        appendJsonDetail("拓扑校验问题", result.problems);
      }
    };
    if ($("btnTopologyMore")) $("btnTopologyMore").onclick = openTopologyManager;

    const toolResetEl = $("toolReset");
    if (toolResetEl) toolResetEl.onclick = () => {
      fitGraphToViewport();
      renderScene();
      toast("视图已适应画布", "ok");
    };

    const toolSaveEl = $("toolSave");
    if (toolSaveEl) toolSaveEl.onclick = async () => {
      await saveTopologyNow();
    };


    const btnSaveNodeEl = $("btnSaveNode");
    if (btnSaveNodeEl) btnSaveNodeEl.onclick = saveNode;
    const btnSaveNodeToolsEl = $("btnSaveNodeTools");
    if (btnSaveNodeToolsEl) btnSaveNodeToolsEl.onclick = saveNode;
    const btnDeleteNodeEl = $("btnDeleteNode");
    if (btnDeleteNodeEl) btnDeleteNodeEl.onclick = deleteNode;
    if ($("btnDeleteNodeNodes")) $("btnDeleteNodeNodes").onclick = deleteNode;
    if ($("btnCopyEndpoint")) {
      $("btnCopyEndpoint").onclick = async () => {
        const val = String(($("insNodeEndpoints") || {}).value || "");
        if (!val) return;
        try {
          await navigator.clipboard.writeText(val);
          toast("已复制节点通信地址", "ok");
        } catch (_) {
          toast("复制失败", "error");
        }
      };
    }
    if ($("btnCopyEndpointBasic")) {
      $("btnCopyEndpointBasic").onclick = async () => {
        syncInspectorPortFieldsFromBasic();
        const val = String(($("insNodeEndpointsBasic") || {}).value || "");
        if (!val) return;
        try {
          await navigator.clipboard.writeText(val);
          toast("已复制节点通信地址", "ok");
        } catch (_) {
          toast("复制失败", "error");
        }
      };
    }
    if ($("btnInsServiceDetail")) {
      $("btnInsServiceDetail").onclick = () => {
        const tabs = document.querySelectorAll("[data-inspector-tab]");
        tabs.forEach((tab) => {
          if (tab.getAttribute("data-inspector-tab") === "agentPanel") tab.click();
        });
      };
    }
    if ($("btnInsDeployHistory")) {
      $("btnInsDeployHistory").onclick = () => {
        toast("部署历史将在后续版本接入", "info");
      };
    }
    if ($("insNodeRemotePortBasic")) {
      $("insNodeRemotePortBasic").oninput = () => syncInspectorPortFieldsFromBasic();
    }
    if ($("insNodeEndpointsBasic")) {
      $("insNodeEndpointsBasic").oninput = () => syncInspectorPortFieldsFromBasic();
    }
    function requestLifecycleAction(action) {
      const nid = selectedNodeId();
      if (!nid || state.readOnly) return;
      if (pendingBindingNode === nid) {
        toast("请先保存节点绑定，再申请操作", "warn");
        return;
      }
      const agent = state.nodeBindings?.[nid];
      if (!agent) {
        toast("请先为当前节点绑定 Agent", "warn");
        return;
      }
      const query = new URLSearchParams({
        env_key: state.envKey, topology_id: state.topologyId,
        target_key: "topology:" + nid, action_type: action,
        launch_visible_console: $("insNodeVisibleConsole")?.checked ? "1" : "0",
        agent_id: agent, service_id: state.serviceBindings?.[nid] || nid,
      });
      window.open("/admin/projects/" + encodeURIComponent(state.projectId) + "/actions?" + query, "_blank", "noopener");
    }
    if ($("btnStartRemoteNode")) $("btnStartRemoteNode").onclick = () => requestLifecycleAction("start");
    if ($("btnRestartNode")) $("btnRestartNode").onclick = () => requestLifecycleAction("restart");
    if ($("btnDeleteEdge")) $("btnDeleteEdge").onclick = async () => {
      const id = state.selection.edgeId;
      if (!id) { toast("请先选中一条连线", "warn"); return; }
      await confirmStructuredDeleteEdge(id);
    };

    if ($("structuredAddClose")) $("structuredAddClose").onclick = closeStructuredAddMenu;
    const modeSelectEl = $("modeSelect");
    if (modeSelectEl) {
      modeSelectEl.onchange = () => {
        trySetMode(modeSelectEl.value || "edit");
      };
    }
    const modeLockEl = $("modeLockBtn");
    if (modeLockEl) {
      modeLockEl.onclick = () => { lockCurrentMode(); };
    }
    const modeUnlockEl = $("modeUnlockBtn");
    if (modeUnlockEl) {
      modeUnlockEl.onclick = () => { unlockMode(); };
    }
    const modeLockSwitch = $("modeLockSwitch");
    if (modeLockSwitch) {
      modeLockSwitch.onchange = () => {
        if (modeLockSwitch.checked) lockCurrentMode();
        else unlockMode();
      };
    }
    if ($("btnRunStartAll")) $("btnRunStartAll").onclick = () => runFullLifecycle(true);
    if ($("btnRunStopAll")) $("btnRunStopAll").onclick = () => runFullLifecycle(false);
    if ($("btnTestSmoke")) $("btnTestSmoke").onclick = () => runSmokeOrStress(false);
    if ($("btnTestStress")) $("btnTestStress").onclick = () => runSmokeOrStress(true);
    if ($("btnRuntimeDetails")) {
      $("btnRuntimeDetails").onclick = (ev) => {
        ev.preventDefault();
        showRuntimeDetails();
      };
    }
    if ($("btnCopyNode")) $("btnCopyNode").onclick = async () => {
      const nid = String(($("insNodeId") || {}).value || "").trim();
      if (!nid) return;
      const resp = await OpsApi.cloneNode(Object.assign(currentScope(), { node_id: nid }));
      if (!resp || resp.ok === false) {
        toast((resp && (resp.message || resp.error)) || "复制节点失败", "error");
        return;
      }
      state.topology = resp.topology || state.topology;
      normalizeTopology();
      redrawGraph();
      renderRuntimeNodeList();
      toast("节点已复制", "ok");
    };
  }
  function bindEventsCanvas() {
    if ($("btnDisableNode")) $("btnDisableNode").onclick = async () => {
      const nid = String(($("insNodeId") || {}).value || "").trim();
      if (!nid) return;
      const node = getNode(nid);
      const nextDisabled = !(((node || {}).ui || {}).disabled);
      const resp = await OpsApi.disableNode(Object.assign(currentScope(), { node_id: nid, disabled: nextDisabled }));
      if (!resp || resp.ok === false) {
        toast((resp && (resp.message || resp.error)) || "更新节点状态失败", "error");
        return;
      }
      state.topology = resp.topology || state.topology;
      normalizeTopology();
      redrawGraph();
      openNodeEditor(nid);
      toast(nextDisabled ? "节点已禁用" : "节点已恢复", "ok");
    };
    if ($("btnProbeNode")) $("btnProbeNode").onclick = async () => {
      const nid = String(($("insNodeId") || {}).value || "").trim();
      if (!nid) return;
      await refreshAgentsIfNeeded(true);
      const raw = rawNodeMeta(nid) || {};
      const binding = (state.nodeBindings || {})[nid] || "";
      const runtime = (runtimeById() || {})[nid] || null;
      const agent = (state.agents || []).find((item) => String((item || {}).agent_id || "") === String(binding || "")) || null;
      const box = $("nodeLogModalBody");
      const payload = { node_id: nid, node: raw, binding, runtime, agent };
      if (box) {
        box.innerHTML =
          '<div class="ops-node-inspect">' +
          '<div><b>节点</b> ' + esc(nid) + "</div>" +
          "<div><b>角色</b> " + esc(raw.role || raw.node_role || "—") + "</div>" +
          "<div><b>绑定 Agent</b> " + esc(binding || "—") + "</div>" +
          "<div><b>运行态</b> " + esc((runtime && (runtime.status || runtime.state)) || "—") + "</div>" +
          "<div><b>Agent</b> " + esc((agent && (agent.name || agent.agent_id)) || "—") + "</div>" +
          '</div><details open class="ops-node-raw"><summary>原始探测</summary><pre class="topology-log-preview">' +
          esc(JSON.stringify(payload, null, 2)) + "</pre></details>";
      }
      $("nodeLogModal").classList.remove("hidden");
      setModalOpen(true);
    };
    if ($("btnViewNodeLogs")) $("btnViewNodeLogs").onclick = async () => {
      const nid = String(($("insNodeId") || {}).value || "").trim();
      if (!nid) return;
      const resp = await OpsApi.nodeLogs(Object.assign(currentScope(), { node_id: nid, limit: 50 }));
      const box = $("nodeLogModalBody");
      const lines = (resp && (resp.lines || resp.logs || resp.items)) || [];
      if (box) {
        if (Array.isArray(lines) && lines.length) {
          box.innerHTML =
            '<div class="ops-node-log-list">' +
            lines.map(function (line) {
              const text = typeof line === "string" ? line : (line.message || line.line || JSON.stringify(line));
              return "<div class=\"ops-node-log-line\">" + esc(text) + "</div>";
            }).join("") +
            '</div><details class="ops-node-raw"><summary>原始响应</summary><pre class="topology-log-preview">' +
            esc(JSON.stringify(resp, null, 2)) + "</pre></details>";
        } else {
          box.innerHTML =
            '<div class="ops-node-inspect">暂无分行日志</div>' +
            '<details open class="ops-node-raw"><summary>原始响应</summary><pre class="topology-log-preview">' +
            esc(JSON.stringify(resp || { ok: false, error: "empty_response" }, null, 2)) +
            "</pre></details>";
        }
      }
      $("nodeLogModal").classList.remove("hidden");
      setModalOpen(true);
    };
    const registryRows = $("topologyRegistryRows");
    if (registryRows) {
      registryRows.onclick = async (ev) => {
        const target = ev.target;
        if (!(target instanceof HTMLElement)) return;
        const openId = target.getAttribute("data-topology-open");
        const copyId = target.getAttribute("data-topology-copy");
        const defaultId = target.getAttribute("data-topology-default");
        const deleteId = target.getAttribute("data-topology-delete");
        if (openId) {
          const hit = (state.topologies || []).find((item) => String(item.topology_id || "") === String(openId)) || {};
          closeTopologyManager();
          await switchScope({ project_id: state.projectId, env_key: String(hit.env_key || state.envKey), topology_id: String(openId) });
          return;
        }
        if (copyId) {
          $("topologyCreateEnv").value = state.envKey;
          refreshCopySources();
          $("topologyCreateBlueprint").value = "";
          $("topologyCopySource").value = String(copyId);
          document.querySelectorAll("[data-topology-manager-tab]").forEach((tab) => {
            if (tab.getAttribute("data-topology-manager-tab") === "topologyManagerCreatePane") tab.click();
          });
          return;
        }
        if (defaultId) {
          await setDefaultTopology(String(defaultId));
          return;
        }
        if (deleteId) {
          await deleteTopology(String(deleteId));
        }
      };
    }
    if ($("btnDeleteEdgeInline")) $("btnDeleteEdgeInline").onclick = () => {
      if (state.selection.edgeId) confirmStructuredDeleteEdge(state.selection.edgeId);
      else toast("请先点击选择一条连线", "warn");
    };
    document.querySelectorAll('input[name="testScope"]').forEach((inp) => {
      inp.onchange = syncTestScopeUI;
    });
    if ($("testStartNode")) $("testStartNode").onchange = computePathHighlight;
    if ($("testEndNode")) $("testEndNode").onchange = computePathHighlight;

    const shell = $("canvasShell");
    if (!shell) return;
    bindNodeDragging(shell);
    const spacing = $("spacingPanel");
    const toggle = $("spacingToggle");
    function showSpacing(open) {
      spacing.hidden = !open;
      toggle.setAttribute("aria-expanded", String(open));
      if (open) $("layoutRankGapRange").focus();
    }
    toggle.onclick = () => showSpacing(spacing.hidden);
    document.addEventListener("pointerdown", event => {
      if (!spacing.hidden && !spacing.contains(event.target) && !toggle.contains(event.target)) showSpacing(false);
    });
    document.addEventListener("keydown", event => {
      if (event.key === "Escape" && !spacing.hidden) {
        showSpacing(false);
        toggle.focus();
      }
    });
    const zoomLock = $("zoomLockBtn");
    if (zoomLock) {
      zoomLock.setAttribute("aria-pressed", "false");
      zoomLock.title = "锁定缩放";
      zoomLock.onclick = () => {
        state.zoomLocked = !state.zoomLocked;
        zoomLock.setAttribute("aria-pressed", String(state.zoomLocked));
        zoomLock.title = state.zoomLocked ? "解除缩放锁定" : "锁定缩放";
        ["zoomInBtn", "zoomOutBtn", "zoomResetBtn", "canvasQuickFocus", "canvasZoomSelect"]
          .forEach(id => { if ($(id)) $(id).disabled = state.zoomLocked; });
      };
    }
    shell.addEventListener("wheel", (ev) => {
      if (state.zoomLocked) return;
      ev.preventDefault();
      const v = view();
      const p = world(ev.clientX, ev.clientY);
      const z = Math.max(0.1, Math.min(2.5, v.zoom * (ev.deltaY < 0 ? 1.08 : 0.92)));
      const r = shell.getBoundingClientRect();
      state.topology.meta.viewport = { x: ev.clientX - r.left - p.x * z, y: ev.clientY - r.top - p.y * z, zoom: z };
      renderScene();
    }, { passive: false });

    shell.addEventListener("mousedown", (ev) => {
      if (ev.button === 1 || state.spaceDown) {
        state.pan = { sx: ev.clientX, sy: ev.clientY, v: view() };
        ev.preventDefault();
        return;
      }
      if (ev.target === shell || (ev.target && ev.target.classList && ev.target.classList.contains("ops-grid-bg"))) {
        state.selection.nodes.clear();
        state.selection.edgeId = "";
        redrawGraph();
      }
    });

    window.addEventListener("keydown", (ev) => {
      if (ev.target.closest?.("input, textarea, select, [contenteditable=true]")) return;
      if (state.readOnly || document.body.classList.contains("topology-modal-open")) return;
      if (ev.code === "Space") state.spaceDown = true;
      if (!state.zoomLocked && (ev.ctrlKey || ev.metaKey) && String(ev.key).toLowerCase() === "0") {
        ev.preventDefault();
        state.topology.meta.viewport = { x: 0, y: 0, zoom: 1 };
        renderScene();
      }
      if ((ev.ctrlKey || ev.metaKey) && String(ev.key).toLowerCase() === "z" && !ev.shiftKey) {
        ev.preventDefault();
        undoTopology();
      }
      if ((ev.ctrlKey || ev.metaKey) && (String(ev.key).toLowerCase() === "y" || (String(ev.key).toLowerCase() === "z" && ev.shiftKey))) {
        ev.preventDefault();
        redoTopology();
      }
      if ((ev.ctrlKey || ev.metaKey) && String(ev.key).toLowerCase() === "s") {
        ev.preventDefault();
        if ($("toolSave")) $("toolSave").click();
      }
      if (ev.key === "Delete" && state.selection.edgeId) $("btnDeleteEdge").click();
      if (ev.key === "Delete" && !state.selection.edgeId && state.selection.nodes.size) deleteSelectedNode();
      if (ev.key === "Escape") { closeStructuredAddMenu(); closeNodeEditor(); }
    });

    window.addEventListener("keyup", (ev) => { if (ev.code === "Space") state.spaceDown = false; });
    document.addEventListener("visibilitychange", () => {
      dbg("visibilitychange", { hidden: document.hidden, mode: state.mode, runtimeSteady: !!state.runtimeSteady, runId: state.runtimeRunId || "" });
    });
    window.addEventListener("beforeunload", () => {
      dbg("beforeunload", { mode: state.mode, runtimeSteady: !!state.runtimeSteady, runId: state.runtimeRunId || "" });
    });

    window.addEventListener("mousemove", (ev) => {
      if (state.pan) {
        state.topology.meta.viewport = { x: state.pan.v.x + (ev.clientX - state.pan.sx), y: state.pan.v.y + (ev.clientY - state.pan.sy), zoom: state.pan.v.zoom };
        renderScene();
        return;
      }
    });

    window.addEventListener("mouseup", async (ev) => {
      if (state.pan) { state.pan = null; return; }
    });

    shell.ondragover = (ev) => ev.preventDefault();
    shell.ondrop = async (ev) => {
      ev.preventDefault();
      const pid = ev.dataTransfer.getData("text/plain");
      if (!pid) return;
      state.activePresetId = pid;
      await addPresetAt(world(ev.clientX, ev.clientY));
    };
  }


  function maybeOpenStructuredAddFromQuery() {
    try {
      const from = String(state.acceptanceStructuredAddFrom || "").trim();
      if (!from) return;
      state.acceptanceStructuredAddFrom = "";
      if (state.mode !== "edit") {
        if (state.lockedMode && state.lockedMode !== "edit") {
          toast("当前已锁定为" + (MODE_LABELS[state.lockedMode] || state.lockedMode) + "，无法进入编辑", "warn");
          return;
        }
        trySetMode("edit", { silent: true });
      }
      openStructuredAddMenu(from);
    } catch (_) {}
  }

