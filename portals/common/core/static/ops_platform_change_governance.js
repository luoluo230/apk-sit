(function(){
  const $=(id)=>document.getElementById(id);
  const esc=(v)=>String(v==null?'':v).replace(/[&<>"']/g,s=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[s]));
  const state={projectId:'', envKey:'production', window:{}, scope:{}};

  function chip(t,cls){return '<span class="chip '+cls+'">'+esc(t)+'</span>';}

  const topology = document.querySelector(".op-governance").dataset.topology === "yes";
  const percent = n => Number.isFinite(n) ? n + "%" : "—";

  function renderMetrics(metrics) {
    const values = [metrics.pending_approvals, percent(metrics.success_rate_24h),
      percent(metrics.failure_rate_24h), metrics.recorded_events_24h];
    document.querySelectorAll("#govMetrics strong").forEach((node,i) => { node.textContent = values[i] ?? "—"; });
    $("govFootnote").textContent = "当前环境近 24 小时高风险 " + metrics.high_risk_actions_24h
      + " 次，失败 " + metrics.failed_actions_24h + " 次，变更 " + metrics.change_events_24h
      + " 次。成功率和失败率按有明确结果的 " + metrics.reported_results_24h + " 条事件计算。";
  }

  function renderEvents(events) {
    const rows = events.map(item => {
      const result = item.ok === true ? chip("成功","low") : item.ok === false ? chip("失败","high") : "—";
      const stamp = new Date(item.time);
      const time = item.time && Number.isFinite(stamp.getTime()) ? stamp.toLocaleString("sv-SE") : "—";
      const action = esc(item.action || item.title || item.type || "—");
      const message = item.message ? "<details><summary>" + action + "</summary>" + esc(item.message) + "</details>" : action;
      return "<tr><td>" + esc(time) + "</td><td>" + esc(item.actor || item.operator || "—")
        + "</td><td>" + message + "</td><td>" + result + "</td></tr>";
    }).join("");
    $("govEvents").innerHTML = '<table aria-label="最近治理操作"><thead><tr><th>时间</th><th>操作人</th><th>操作</th><th>结果</th></tr></thead><tbody>'
      + (rows || '<tr><td class="record-empty" colspan="4">暂无治理事件</td></tr>') + "</tbody></table>";
  }

  async function load(message = "") {
    const refresh = $("btnRefreshGov");
    if (refresh.disabled) return;
    refresh.disabled = true;
    $("govWindow").textContent = "正在读取变更状态…";
    $("govEvents").replaceChildren();
    $("govFootnote").textContent = "";
    $("govTopologyId").value = "";
    document.querySelectorAll("#govMetrics strong").forEach(node => { node.textContent = "—"; });
    const d = await OpsApi.changeGovernanceSummary(state.projectId, state.envKey);
    refresh.disabled = false;
    if (!d.ok || !d.metrics || !d.window) {
      $("govWindow").textContent = (message ? message + "。" : "") + "读取状态失败，请刷新重试。";
      return;
    }
    state.scope = {project_id:state.projectId,env_key:state.envKey,topology_id:d.window.topology_id || ""};
    $("govTopologyId").value = state.scope.topology_id;
    $("govEnvKey").value = state.envKey;
    state.window = d.window;
    renderMetrics(d.metrics);
    renderEvents(Array.isArray(d.events) ? d.events : []);

    const frozen=!!(state.window&&state.window.freeze_active);
    const runtimeActive=!!(state.window&&state.window.runtime_active);
    const runtimeLive=!!(state.window&&state.window.runtime_live_verified);
    const runtimeLiveCount=Number((state.window&&state.window.runtime_live_count)||0);
    const runtimeLiveTotal=Number((state.window&&state.window.runtime_live_total)||0);
    const reason = state.window.runtime_reason;
    const transitioning = ["start_in_progress", "stop_in_progress"].includes(reason);
    let runtimeChip = chip("未确认运行状态", "mid");
    if (!state.scope.topology_id) runtimeChip = chip("请先选择默认拓扑", "mid");
    else if (runtimeLive) runtimeChip = chip("服务运行中 " + runtimeLiveCount + "/" + runtimeLiveTotal, "low");
    else if (transitioning) runtimeChip = chip(reason === "start_in_progress" ? "正在启动" : "正在停止", "mid");
    else if (runtimeActive) runtimeChip = chip("探活未通过", "mid");
    else if (reason === "stopped_after_start") runtimeChip = chip("已停止", "low");
    else if (reason === "start_failed" || reason === "stop_failed") runtimeChip = chip("执行失败", "high");
    const base = "/admin/projects/" + encodeURIComponent(state.projectId) + "/topologies";
    const params = new URLSearchParams({env_key:state.envKey});
    if (state.scope.topology_id) params.set("topology_id", state.scope.topology_id);
    const canvas = base + (state.scope.topology_id ? "/canvas?" : "?") + params;
    $("govWindow").innerHTML = '<div class="gov-row">变更冻结（项目全部环境）'
      + (frozen ? chip("冻结中","high") : chip("可变更","low")) + '</div>'
      + (topology ? '<div class="gov-row">拓扑运行　' + esc(state.scope.topology_id) + runtimeChip + '</div>' : '')
      + (state.window.freeze_reason ? '<div class="op-note">' + esc(state.window.freeze_reason) + '</div>' : '')
      + '<div class="op-repairs">'
      + '<button id="btnFreezeOn" class="record-btn danger">开启冻结</button>'
      + '<button id="btnFreezeOff" class="record-btn">解除冻结</button>'
      + (topology ? '<a class="record-btn" href="' + esc(canvas) + '">' + (state.scope.topology_id ? '进入拓扑编排' : '选择拓扑') + '</a>' : '')
      + '</div><div class="op-repairs"' + (topology ? '' : ' hidden') + '>'
      + '<button id="btnFlowStart" class="record-btn primary">拓扑启动</button>'
      + '<button id="btnFlowStop" class="record-btn danger">拓扑停止</button></div>'
      + '<div id="govFlowMeta" role="status"></div>';

    const disabled = !topology || !d.can_edit || !state.scope.topology_id || transitioning;
    $("btnFreezeOn").hidden = frozen;
    $("btnFreezeOff").hidden = !frozen;
    $("btnFreezeOn").disabled = !d.can_edit || frozen;
    $("btnFreezeOff").disabled = !d.can_edit || !frozen;
    $("btnFlowStart").disabled = disabled || frozen || runtimeLive || runtimeActive;
    $("btnFlowStop").disabled = disabled || !state.window.runtime_run_id || reason === "stopped_after_start";
    $("govFlowMeta").setAttribute("role", "status");
    $("govFlowMeta").textContent = message || (!d.can_edit ? "当前账号仅可查看" :
      !topology ? "冻结适用于全部环境" : !state.scope.topology_id ? "请在拓扑资产中设置默认拓扑" : frozen ? "冻结期间无法启动拓扑" : "启停仅影响当前环境的默认拓扑");
    $('btnFreezeOn').onclick=()=>setFreeze(true);
    $('btnFreezeOff').onclick=()=>setFreeze(false);
    $('btnFlowStart').onclick=()=>runFlow('start');
    $('btnFlowStop').onclick=()=>runFlow('stop');

  }

  async function change(request, success) {
    const buttons = [...$("govWindow").querySelectorAll("button:not(:disabled)")];
    buttons.forEach(button => { button.disabled = true; });
    $("govFlowMeta").dataset.error = "false";
    $("govFlowMeta").textContent = "正在提交…";
    $("btnRefreshGov").disabled = true;
    try {
      const result = await request();
      if (result.status === "failed") {
        const details = (result.logs || []).filter(entry => entry.level === "error" || entry.level === "warn");
        $("btnRefreshGov").disabled = false;
        await load(details.at(-1)?.message || "执行失败，请检查运行日志");
        if ($("govFlowMeta")) $("govFlowMeta").dataset.error = "true";
        return;
      }
      if (!result.ok) {
        $("govFlowMeta").dataset.error = "true";
        $("govFlowMeta").textContent = result.message || "操作失败，请重试";
        return;
      }
      $("btnRefreshGov").disabled = false;
      await load(success + (result.run_id ? " · " + result.run_id : ""));
    } finally {
      buttons.forEach(button => { button.disabled = false; });
      $("btnRefreshGov").disabled = false;
    }
  }

  async function setFreeze(active) {
    const label = active ? "开启冻结" : "解除冻结";
    const answer = await PortalUI.confirmAction({
      title: label, action: label, reason: active,
      message: active ? "冻结后项目所有环境均禁止启动拓扑和执行高风险动作。" : "解除后项目所有环境均可再次执行变更。",
      details: {"项目": state.projectId, "影响范围": "全部环境"}
    });
    if (!answer) return;
    return change(() => OpsApi.setChangeFreeze({...state.scope, active, reason: answer.reason}), "冻结状态已更新");
  }

  async function runFlow(op) {
    const label = op === "start" ? "启动" : "停止";
    const scope = {...state.scope};
    const answer = await PortalUI.confirmAction({
      title: label + "拓扑", action: "确认" + label, danger: op === "stop",
      message: "仅对下列环境的默认拓扑执行操作。",
      details: {"项目": scope.project_id, "环境": scope.env_key, "拓扑": scope.topology_id}
    });
    if (answer) return change(() => OpsApi.runtimeFlowControl({...scope, op}), label + "请求已提交");
  }

  async function boot(){
    state.projectId=(document.querySelector('.ops-page')||{}).dataset?.projectId||'';
    state.envKey=(document.querySelector('.ops-page')||{}).dataset?.envKey||document.querySelector('.ops-shell-app')?.dataset?.envKey||'production';
    $('btnRefreshGov').onclick=()=>load();
    await load();
  }
  boot();
})();
