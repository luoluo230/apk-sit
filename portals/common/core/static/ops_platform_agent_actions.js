/**
 * Agent 详情 — 编辑弹窗 / 日志 / 探测 / 服务操作。
 */
(function (global) {
  "use strict";

  function create(ctx) {
    var state = ctx.state;
    var nodes = ctx.nodes;
    var esc = ctx.esc;
    var flash = ctx.flash;
    var ensureOk = ctx.ensureOk;
    var formatLogTime = ctx.formatLogTime;
    var formatDate = ctx.formatDate;
    var primaryMemberAgentId = ctx.primaryMemberAgentId;
    var serviceRows = ctx.serviceRows;
    var selectedServices = ctx.selectedServices;
    var patchServiceRow = ctx.patchServiceRow;
    var serviceIsBusy = ctx.serviceIsBusy;
    function load() { return ctx.load.apply(null, arguments); }
    function renderAll() { return ctx.renderAll.apply(null, arguments); }
    function openLiveLogModal(service) { return ctx.openLiveLogModal(service); }
    function openStatusModal(service, response) { return ctx.openStatusModal(service, response); }

  function fillEdit() {
    const agent = (state.detail || {}).agent || {};
    nodes.editAgentId.value = String(agent.agent_id || state.agentId || "");
    nodes.editDeviceId.value = String(agent.device_id || "");
    nodes.editHostIp.value = String(agent.host_ip || agent.host_name || "");
    nodes.editDisplayName.value = String(agent.display_name || agent.device_id || "");
    nodes.editPort.value = String(agent.port || "");
    nodes.editRunState.value = String(agent.status || "等待心跳");
    nodes.editDesc.value = String(agent.desc || "");
  }

  function openAgentEdit() {
    fillEdit();
    nodes.editModal.classList.remove("is-hidden");
  }

  function closeAgentEdit() {
    nodes.editModal.classList.add("is-hidden");
  }

  function openServiceModal(mode, service) {
    state.serviceFormMode = mode;
    state.serviceDeviceId = state.detail?.agent?.device_id;
    state.serviceFormAgentId = service && service.agent_id ? String(service.agent_id) : primaryMemberAgentId();
    nodes.serviceTitle.textContent = mode === "edit" ? "编辑服务器" : "新增服务器";
    nodes.serviceSub.textContent = mode === "edit" ? "保存后会更新当前服务实例配置。" : "新增服务会写入当前 Agent 的 services[] 配置。";
    nodes.serviceId.readOnly = mode === "edit";
    nodes.serviceId.value = service ? String(service.service_id || "") : "";
    nodes.serviceDisplayName.value = service ? String(service.display_name || "") : "";
    nodes.serviceType.value = service ? String(service.service_type || "") : "";
    nodes.servicePort.value = service ? String(service.service_port || service.remote_game_server_port || "") : "";
    nodes.serviceAdvancedPortToggle.checked = !!(service && service.remote_game_server_port && String(service.remote_game_server_port) !== String(service.service_port || service.remote_game_server_port));
    nodes.serviceRemotePort.value = service ? String(service.remote_game_server_port || service.service_port || "") : "";
    nodes.serviceNodeId.value = service ? String(service.node_id || "") : "";
    nodes.serviceDesc.value = service ? String(service.desc || "") : "";
    syncServicePortUI();
    nodes.serviceModal.classList.remove("is-hidden");
  }

  function closeServiceModal() {
    nodes.serviceModal.classList.add("is-hidden");
  }

  function openConfirm(title, body, onConfirm) {
    nodes.confirmTitle.textContent = title;
    nodes.confirmBody.textContent = body;
    state.pendingConfirm = onConfirm;
    nodes.confirmModal.classList.remove("is-hidden");
  }

  function closeConfirm() {
    nodes.confirmModal.classList.add("is-hidden");
    state.pendingConfirm = null;
  }

  function serviceById(serviceId) {
    return serviceRows().find(function (service) {
      return String(service.service_id || "") === serviceId;
    }) || null;
  }

  async function saveAgentEdit() {
    const payload = {
      agent_id: String(nodes.editAgentId.value || "").trim(),
      project_id: state.projectId,
      env_key: state.envKey,
      device_id: String(nodes.editDeviceId.value || "").trim(),
      host_name: String(nodes.editHostIp.value || "").trim(),
      host_ip: String(nodes.editHostIp.value || "").trim(),
      display_name: String(nodes.editDisplayName.value || "").trim(),
      port: Number(nodes.editPort.value || 0),
      desc: String(nodes.editDesc.value || "").trim(),
    };
    const save = document.getElementById("detailSaveEdit");
    if (save.disabled || !nodes.editPort.reportValidity()) return;
    save.disabled = true;
    let response;
    try {
      response = await window.OpsApi.upsertAgent(payload);
    } finally {
      save.disabled = false;
    }
    if (!ensureOk(response, "保存 Agent 失败")) return;
    closeAgentEdit();
    flash("Agent 信息已保存", "success");
    await load();
  }

  async function probeLive() {
    const agent = (state.detail || {}).agent || {};
    const host = String(agent.host_ip || agent.host_name || "").trim();
    const port = Number(agent.port || agent.remote_game_server_port || 0);
    if (!host || !port) {
      flash("当前 Agent 缺少有效的探测地址或端口", "error");
      return;
    }
    const response = await window.OpsApi.probeAgent({
      project_id: state.projectId,
      env_key: state.envKey,
      agent_id: String(agent.agent_id || state.agentId),
      host_name: host,
      ip: host,
      port: port,
    });
    if (!ensureOk(response, "探测失败")) return;
    flash("连通性正常，耗时 " + response.rtt_ms + " ms", "success");
    await load();
  }

  async function restartAgent() {
    const agentId = primaryMemberAgentId();
    if (!agentId) {
      flash("当前 Agent 缺少可执行的目标标识", "error");
      return;
    }
    openConfirm("重启 Agent", "确认仅重启当前 Agent 进程，并在远端拉起 Agent 控制台窗口吗？", async function () {
      const response = await window.OpsApi.restartAgent({
        project_id: state.projectId,
        env_key: state.envKey,
        agent_id: agentId,
        launch_visible_console: true,
      });
      if (!ensureOk(response, "Agent 重启失败")) {
        return;
      }
      flash("Agent 重启任务已提交", "success");
      await load();
    });
  }

  async function saveServiceEdit() {
    const servicePort = Number(nodes.servicePort.value || 0);
    const remotePort = nodes.serviceAdvancedPortToggle.checked ? Number(nodes.serviceRemotePort.value || 0) : servicePort;
    const payload = {
      project_id: state.projectId,
      env_key: state.envKey,
      agent_id: state.serviceFormAgentId || primaryMemberAgentId(),
      mode: state.serviceFormMode,
      expected_device_id: state.serviceDeviceId,
      service_id: String(nodes.serviceId.value || "").trim(),
      display_name: String(nodes.serviceDisplayName.value || "").trim(),
      service_type: String(nodes.serviceType.value || "").trim(),
      service_port: servicePort,
      remote_game_server_port: remotePort,
      node_id: String(nodes.serviceNodeId.value || "").trim(),
      desc: String(nodes.serviceDesc.value || "").trim(),
    };
    if (!payload.agent_id) {
      flash("当前缺少可写入的目标 Agent", "error");
      return;
    }
    if (!payload.service_id) {
      flash("请填写服务 ID", "error");
      return;
    }
    const save = document.getElementById("serviceSaveEdit");
    if (save.disabled || !nodes.servicePort.reportValidity() ||
        (nodes.serviceAdvancedPortToggle.checked && !nodes.serviceRemotePort.reportValidity())) return;
    save.disabled = true;
    let response;
    try {
      response = await window.OpsApi.upsertService(payload);
    } finally {
      save.disabled = false;
    }
    if (!ensureOk(response, state.serviceFormMode === "edit" ? "保存服务失败" : "新增服务失败")) return;
    closeServiceModal();
    flash(state.serviceFormMode === "edit" ? "服务已更新" : "服务已新增", "success");
    await load();
  }

  function syncServicePortUI() {
    const advanced = !!nodes.serviceAdvancedPortToggle.checked;
    nodes.serviceRemotePortField.classList.toggle("is-hidden", !advanced);
    if (!advanced) {
      nodes.serviceRemotePort.value = String(nodes.servicePort.value || "");
    }
  }

  async function runServiceAction(service, action) {
    const serviceId = String(service.service_id || "");
    const response = await window.OpsApi.serviceAction({
      project_id: state.projectId,
      env_key: state.envKey,
      service_id: serviceId,
      agent_id: String(service.agent_id || primaryMemberAgentId()),
      node_id: String(service.node_id || serviceId || ""),
      action: action,
    });
    if (response && (response.error_code === "OPS_AUTH_REQUIRED" || response.error === "auth_redirect")) {
      window.location.href = "/login";
      return null;
    }
    if (action === "status") {
      if (!ensureOk(response, "服务操作失败")) return null;
      return response;
    }
    if (!response) {
      flash("请求失败", "error");
      return null;
    }
    return response;
  }

  function actionLabel(action) {
    if (action === "start") return "启动";
    if (action === "stop") return "停止";
    if (action === "restart") return "重启";
    if (action === "status") return "查看状态";
    if (action === "logs") return "查看日志";
    return action;
  }

  async function handleServiceAction(serviceId, action) {
    const service = serviceById(serviceId);
    if (!service) {
      flash("未找到目标服务实例", "error");
      return;
    }
    if (action === "edit") {
      openServiceModal("edit", service);
      return;
    }
    if (action === "logs") {
      await openLiveLogModal(service);
      return;
    }
    if (action === "status") {
      const response = await runServiceAction(service, "status");
      if (!response) return;
      openStatusModal(service, response);
      flash(String(response.message || "状态查询完成"), "success");
      return;
    }
    openConfirm(
      actionLabel(action) + "服务器",
      "确认" + actionLabel(action) + "服务 " + (service.display_name || service.service_id || "") + " 吗？",
      async function () {
        const sid = String(service.service_id || "");
        const pendingState = action === "stop" ? "STOPPING" : "STARTING";
        patchServiceRow(sid, {
          status: pendingState,
          run_state: pendingState,
          last_action: action,
          probe_status: "",
        });
        const response = await runServiceAction(service, action);
        if (!response) {
          await load();
          return;
        }
        const data = response.data && typeof response.data === "object" ? response.data : {};
        const nested = data.state && typeof data.state === "object" ? data.state : {};
        let st = String(
          data.status || nested.status || data.run_state || nested.run_state || ""
        ).toUpperCase();
        const lastAction = String(data.last_action || action || "").toLowerCase();
        if (!response.ok) {
          st = "ERROR";
          if (/已在运行|already_running/i.test(String(response.message || ""))) {
            st = "RUNNING";
          } else if (/启动正在进行中/i.test(String(response.message || ""))) {
            st = "STARTING";
          }
        } else if (!st) {
          st = action === "stop" ? "STOPPED" : "RUNNING";
        }
        const probePass = st === "RUNNING" || (response.ok && st === "STARTING");
        patchServiceRow(sid, {
          status: st,
          run_state: st,
          last_action: lastAction,
          probe_status: probePass ? "PASS" : (st === "STOPPED" || st === "ERROR" ? "FAIL" : ""),
        });
        flash(
          String(response.message || (actionLabel(action) + (response.ok ? "完成" : "失败"))),
          response.ok ? "success" : "error"
        );
        if (action === "start" || action === "restart") {
          await new Promise(function (resolve) { window.setTimeout(resolve, 800); });
        }
        await load({ include: "all", live: true });
      }
    );
  }

  async function deleteSelectedServices() {
    const services = selectedServices();
    if (!services.length) {
      flash("请先选择要删除的服务器", "error");
      return;
    }
    openConfirm("删除服务器", "确认删除选中的 " + services.length + " 个服务器实例吗？", async function () {
      let count = 0;
      for (let index = 0; index < services.length; index += 1) {
        const service = services[index];
        const response = await window.OpsApi.postJSON("/api/ops-platform/services/delete", {
          project_id: state.projectId,
          env_key: state.envKey,
          agent_id: String(service.agent_id || primaryMemberAgentId()),
          service_id: String(service.service_id || ""),
        });
        if (response && response.ok) {
          count += 1;
        } else if (response && response.message) {
          flash(response.message, "error");
        }
      }
      if (!count) return;
      state.selectedServiceIds.clear();
      flash("已删除 " + count + " 个服务器实例", "success");
      await load();
    });
  }


    return {
      fillEdit: fillEdit,
      openAgentEdit: openAgentEdit,
      closeAgentEdit: closeAgentEdit,
      openServiceModal: openServiceModal,
      closeServiceModal: closeServiceModal,
      openConfirm: openConfirm,
      closeConfirm: closeConfirm,
      serviceById: serviceById,
      saveAgentEdit: saveAgentEdit,
      probeLive: probeLive,
      restartAgent: restartAgent,
      saveServiceEdit: saveServiceEdit,
      syncServicePortUI: syncServicePortUI,
      runServiceAction: runServiceAction,
      actionLabel: actionLabel,
      handleServiceAction: handleServiceAction,
      deleteSelectedServices: deleteSelectedServices
    };
  }

  global.OpsPlatformAgentActions = { create: create };
})(window);
