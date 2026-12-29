(function(){
  const $=(id)=>document.getElementById(id);
  const esc=(v)=>String(v==null?'':v).replace(/[&<>"']/g,s=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[s]));
  const state={projectId:'', envKey:'production', window:{}, scope:{}};

  function chip(t,cls){return '<span class="chip '+cls+'">'+esc(t)+'</span>';}

  async function load(message = "") {
    const refresh = $("btnRefreshGov");
    if (refresh.disabled) return;
    refresh.disabled = true;
    const d = await OpsApi.changeGovernanceSummary(state.projectId, state.envKey);
    refresh.disabled = false;
    if (!d.ok) {
      $("govMetrics").textContent = d.message || "加载失败，请刷新重试";
      for (const id of ["govWindow", "govApprovals", "govEvents"]) $(id).replaceChildren();
      return;
    }
    state.scope = {project_id: state.projectId, env_key: state.envKey, topology_id: d.window?.topology_id || ""};
    $("govTopologyId").value = state.scope.topology_id;
    $("govEnvKey").value = state.envKey;
    const m=d.metrics||{};
    state.window=d.window||{};
    $('govMetrics').innerHTML=''
      +'<div class="m"><div class="n">项目待审批</div><div class="v">'+esc(m.pending_approvals??0)+'</div></div>'
      +'<div class="m"><div class="n">高风险动作(24h)</div><div class="v">'+esc(m.high_risk_actions_24h??0)+'</div></div>'
      +'<div class="m"><div class="n">失败动作(24h)</div><div class="v">'+esc(m.failed_actions_24h??0)+'</div></div>'
      +'<div class="m"><div class="n">变更事件(24h)</div><div class="v">'+esc(m.change_events_24h??0)+'</div></div>';

    $('govApprovals').innerHTML=''
      +'<div style="font-size:12px;color:#334155;margin-bottom:8px">审批中心：<a href="/admin/approval" style="color:#1d4ed8">/admin/approval</a></div>'
      +'<div style="font-size:12px;color:#64748b;margin-bottom:8px">高危动作在动作执行中心发起 → 创建审批 → 审批通过后执行。</div>'
      +'<a class="project-ops-btn" href="/admin/projects/'+encodeURIComponent(state.projectId)+'/actions?env_key='+encodeURIComponent(state.envKey)+'">打开动作执行中心</a>';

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
    $('govWindow').innerHTML=''
      +'<div style="margin-bottom:8px">项目冻结（全部环境）：'+(frozen?chip('冻结中','high'):chip('可变更','low'))+'</div>'
      +'<div style="margin-bottom:8px">拓扑运行：'+esc(state.scope.topology_id)+' '+runtimeChip+'</div>'
      +'<div style="font-size:12px;color:#64748b;margin-bottom:8px">'+esc(state.window.freeze_reason||'可通过下方按钮开启/解除冻结窗口。')+'</div>'
      +'<div class="row" style="gap:8px;flex-wrap:wrap">'
      +'<button id="btnFreezeOn" class="project-ops-btn">开启冻结</button>'
      +'<button id="btnFreezeOff" class="project-ops-btn">解除冻结</button>'
      +'<button id="btnFlowStart" class="project-ops-btn success">拓扑启动</button>'
      +'<button id="btnFlowStop" class="project-ops-btn danger">拓扑停止</button>'
      +'<a class="project-ops-btn" href="/admin/projects/'+encodeURIComponent(state.projectId)+'/topologies?env_key='+encodeURIComponent(state.scope.env_key||state.envKey)+'&topology_id='+encodeURIComponent(state.scope.topology_id||'')+'">进入拓扑资产</a>'
      +'</div>'
      +'<div id="govFlowMeta" class="ops-note" style="margin-top:8px"></div>';

    const disabled = !d.can_edit || !state.scope.topology_id || transitioning;
    $("btnFreezeOn").disabled = !d.can_edit || frozen;
    $("btnFreezeOff").disabled = !d.can_edit || !frozen;
    $("btnFlowStart").disabled = disabled || frozen || runtimeLive || runtimeActive;
    $("btnFlowStop").disabled = disabled || !state.window.runtime_run_id || reason === "stopped_after_start";
    $("govFlowMeta").setAttribute("role", "status");
    $("govFlowMeta").textContent = message || (!d.can_edit ? "当前账号仅可查看" :
      !state.scope.topology_id ? "请在拓扑资产中设置默认拓扑" : frozen ? "冻结期间无法启动拓扑" : "启停仅影响当前环境的默认拓扑");
    $('btnFreezeOn').onclick=()=>setFreeze(true);
    $('btnFreezeOff').onclick=()=>setFreeze(false);
    $('btnFlowStart').onclick=()=>runFlow('start');
    $('btnFlowStop').onclick=()=>runFlow('stop');

    const events=Array.isArray(d.events)?d.events:[];
    if(!events.length){$('govEvents').innerHTML='<div class="preset-empty">暂无治理事件</div>';return;}
    $('govEvents').innerHTML=events.map(it=>'<div style="border:1px solid #e2e8f0;border-radius:8px;background:#f8fafc;padding:8px;margin-bottom:8px">'
      +'<div class="gov-event-heading '+(it.ok===false||it.severity==='critical'?'failed':'')+'"><b>'+esc(it.action||it.title||it.type||'-')+'</b><span style="font-size:11px;color:#64748b">'+esc(it.time||'-')+'</span></div>'
      +'<div style="font-size:12px;color:#475569">'+esc(it.message||'')+'</div></div>').join('');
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
