(function(){
  const $=(id)=>document.getElementById(id);
  const esc=(v)=>String(v==null?'':v).replace(/[&<>"']/g,s=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[s]));
  const state={projectId:'', envKey:'production', jobStatus:'', targets:[], catalog:[]};
  const GROUP_ZH={
    observe:'观测巡检',
    lifecycle:'生命周期',
    incident:'故障处置',
    operation:'运维控制',
    special:'专项作业'
  };
  const ACTION_ZH={
    health_check:'健康检查',
    ready_check:'就绪检查',
    status:'运行快照',
    runtime_snapshot:'运行态详情',
    log_tail:'日志尾部',
    start:'启动',
    stop:'停止',
    restart:'重启',
    start_all:'全量启动',
    stop_all:'全量停止',
    smoke_test:'冒烟测试',
    stress_test:'压力测试'
  };
  const STATUS_ZH={
    ONLINE:'在线',
    OFFLINE:'离线',
    DEGRADED:'异常',
    UNKNOWN:'未知',
    PENDING:'待执行',
    RUNNING:'运行中',
    SUCCESS:'成功',
    FAILED:'失败',
    CANCELED:'已取消',
    TIMEOUT:'超时',
    PASS:'通过'
  };
  const controls = actionSelection(state, run);
  let queueRevision = 0;

  function renderCatalog(){
    const actions=state.catalog||[];
    if(!actions.length){
      $('actType').innerHTML='<option value="">暂无可用动作</option>';
      return;
    }
    const byGroup={};
    actions.forEach(a=>{
      const gid=String(a.groupId||a.group_id||'other');
      if(!byGroup[gid]) byGroup[gid]=[];
      byGroup[gid].push(a);
    });
    $('actType').innerHTML=Object.keys(byGroup).map(gid=>{
      const first=byGroup[gid][0]||{};
      const opts=byGroup[gid].map(a=>{
        const val=String(a.value||a.action||a.action_type||'');
        const label=ACTION_ZH[val]||a.label||val;
        const risk=String(a.risk||'low');
        return '<option value="'+esc(val)+'" data-observe="'+String(gid==="observe")+'" data-risk="'+esc(risk)+'" data-approval="'+String(a.require_approval === true)+'">'+esc(label)+'</option>';
      }).join('');
      return '<optgroup label="'+esc(GROUP_ZH[gid]||first.group||gid)+'">'+opts+'</optgroup>';
    }).join('');
  }

  function buildRequest(extra){
    const t=controls.target();
    const req={
      project_id:state.projectId,
      env_key:state.envKey,
      topology_id:t?.topology_id || "",
      target_key:String(($('actTargetKey')||{}).value||''),
      target_type:t?String(t.target_type||''):String(($('actTargetType')||{}).value||''),
      node_id:t?String(t.node_id||''):'',
      service_id:t?String(t.service_id||''):'',
      agent_id:t?String(t.agent_id||''):'',
      action_type:$('actType').value,
      target:$('actTarget').value,
      via_agent:true,
      run_mode:'agent'
    };
    if ($('actType').selectedOptions[0]?.dataset.approval === "true") {
      req.reason = $('actReason').value;
      req.ticket_id = $('actTicket').value;
      req.approver = $('actApprover').value;
    }
    const query = new URLSearchParams(location.search);
    if (req.target_type === "topology" && ["start", "restart"].includes(req.action_type)
        && query.has("launch_visible_console")) {
      req.payload = {launch_visible_console: query.get("launch_visible_console") === "1", switch_required: true};
    }
    return Object.assign(req, extra||{});
  }

  async function loadBasics(){
    const [targetsResp,catalog]=await Promise.all([
      OpsApi.loadActionTargets(state.projectId, state.envKey),
      OpsApi.loadActionCatalog()
    ]);
    state.targets=(targetsResp&&targetsResp.targets)||[];
    state.catalog=(catalog.actions||catalog.catalog||catalog.data||[]);
    renderCatalog();
    controls.initialize(targetsResp.ok && catalog.ok);
  }

  async function refreshEvents(){
    const button = $("refreshEvents");
    if (button.disabled) return;
    button.disabled = true;
    $("execEvents").textContent = "正在加载最近事件…";
    try {
      renderEvents(await OpsApi.loadEvents(30, state));
    } catch {
      renderEvents({ok:false});
    } finally {
      button.disabled = false;
    }
  }

  function renderEvents(events){
    const list=$('execEvents'); list.innerHTML='';
    const items=(events.events||[]).slice(0,12);
    if(!events.ok) {
      list.textContent = "事件加载失败，请刷新重试";
      return;
    }
    if(!items.length){
      list.innerHTML='<div class="ops-workspace-empty"><strong>暂无执行事件</strong><span>执行动作后，可在这里查看事件。</span></div>';
      return;
    }
    items.forEach(it=>{
      const row=document.createElement('div');
      row.className='ops-exec-event';
      const level=String(it.ok===false?'error':it.level||it.severity||(it.risk==='high'?'warn':'info')).toLowerCase();
      const levelCls=level==='critical'||level==='error'||level==='err'?'err':(level==='warn'||level==='warning'?'warn':'ok');
      const levelZh={critical:'严重',info:'信息',warn:'警告',warning:'警告',error:'错误',err:'错误',success:'成功'}[level]||it.level||'信息';
      row.innerHTML='<div class="ops-exec-event-head"><b>'+esc(ACTION_ZH[it.action]||it.action||it.title||it.type||'-')+'</b><span class="badge '+levelCls+'">'+esc(levelZh)+'</span></div><div class="ops-exec-event-msg">'+esc(it.message||'')+'</div>';
      list.appendChild(row);
    });
  }

  async function run(mode){
    const req=buildRequest();
    const preflight = mode === "validate" || mode === "risk";
    const operation = {validate:OpsApi.validateAction, risk:OpsApi.validateAction,
      approval:OpsApi.createActionApproval, execute:OpsApi.executeAction}[mode];
    const d = await operation(req);
    const raw=JSON.stringify(d,null,2);
    const out=$('execOutput');
    if(out){
      const tone=d.degraded?'warn':(d.ok?'ok':'error');
      out.className='ops-exec-output ops-exec-output--'+tone;
      out.textContent=raw;
    }
    $("execRawWrap").hidden = false;
    const queued = d.ok && mode === "execute" && (d.result?.queued || d.data?.status === "PENDING");
    const awaitingApproval = d.ok && preflight && d.require_approval && !d.approved;
    const frozen = preflight && d.require_approval && d.project_frozen === true;
    const unknown = mode === "execute" && (!d._http_status || d.error === "non_json_response" || d.ok == null);
    const status = unknown ? "结果未知" : !d.ok ? "失败" : queued ? "已入队" :
      frozen ? "变更冻结" : d.degraded ? "降级执行" : awaitingApproval ? "未获批准" :
      ({validate:"预检通过", risk:"已分析", approval:"待审批", execute:"执行成功"})[mode];
    const tone = unknown ? "warn" : !d.ok ? "error" :
      queued || frozen || d.degraded || awaitingApproval || mode === "approval" ? "warn" : "ok";
    const labels = {ticket_id:"变更单", reason:"原因", approver:"审批人", target:"目标"};
    const missing = (d.missing || []).map(field => labels[field] || field).join("、");
    const detail = unknown ? "请先核对任务队列，避免重复执行。" :
      frozen && d.ok ? "项目变更已冻结，当前动作无法执行。" :
      mode === "risk" && d.ok ? "已核对当前目标的风险和审批要求，尚未执行动作。" :
      mode === "risk" && !d._http_status ? "风险分析失败，请重试。" :
      mode === "validate" && d.ok && !awaitingApproval && d.message === "预检通过"
        ? "已校验目标和参数，尚未执行动作。" :
      queued ? "等待 Agent 执行，请在任务队列核对最终结果。" : d.error === "approval_required" ? "请先完成审批，再重新预检。"
      : missing ? "请补充" + missing : d.message || d.error || "请查看原始响应";
    const badge = $("execStatus");
    badge.hidden = false;
    badge.textContent = status;
    badge.dataset.tone = $("execMeta").dataset.tone = tone;
    $("execMeta").textContent = [...new Set([status, detail, d.trace_id, d.approval_id].filter(Boolean))].join(" · ");
    if (queued && d.validation?.approved && d.validation.require_approval) {
      $("actRisk").textContent = "高风险，提交时审批已通过。请核对任务的最终执行结果。";
    }
    if (preflight && d.risk && typeof d.project_frozen === "boolean") {
      const risk = $("actRisk");
      const grade = {high:"高风险", medium:"中风险", low:"低风险"}[d.risk] || "风险等级未知";
      const approval = !d.require_approval ? "无需审批" : d.approved ? "审批已通过" : "尚未通过审批";
      risk.dataset.level = d.risk;
      if (mode === "risk" || d.require_approval || d.project_frozen) {
        const freeze = frozen ? "项目变更已冻结，不能执行" :
          d.project_frozen ? "项目冻结不限制此动作" : "项目未冻结";
        risk.textContent = [grade, approval, freeze].join("，") + "。";
      }
    } else if (d.error === "approval_required") {
      $("actRisk").textContent = "高风险，当前变更尚未通过审批。";
    } else if (mode === "risk") {
      $("actRisk").textContent = "本次未取得风险分析结果，请重试。";
    }
    const sum=$('execSummary');
    if(sum){
      const steps=Array.isArray(d.steps)?d.steps:(Array.isArray(d.effects)?d.effects:[]);
      const rows=steps.map(function(s){
        const name=s.name||s.action||s.step||s.type||'-';
        const st=s.ok===false||s.status==='failed'?'FAIL':(s.ok||s.status==='ok'||s.status==='success'?'PASS':(s.status||'—'));
        const msg=s.message||s.detail||s.error||'';
        return '<tr><td>'+esc(name)+'</td><td>'+esc(st)+'</td><td>'+esc(msg)+'</td></tr>';
      }).join('');
      const time = Date.parse(d.response_at);
      const stamp = Number.isFinite(time) ? new Date(time).toLocaleString("zh-CN", {hour12:false}) : "—";
      const job = queued ? d.data?.job_id || d.result?.job_id : "";
      sum.innerHTML = '<dl><dt>目标节点</dt><dd>'+esc(req.node_id || req.agent_id || req.target)+'</dd>'
        +'<dt>动作类型</dt><dd>'+esc($("actType").selectedOptions[0].text)+'</dd>'
        +'<dt>响应时间</dt><dd>'+esc(stamp)+'</dd>'
        +(job ? '<dt>任务编号</dt><dd>'+esc(job)+'</dd>' : '')
        +'<dt>返回结果</dt><dd><span class="op-note" data-tone="'+tone+'">'+esc(status)+'</span></dd></dl>'
        +(rows ? '<table class="ops-exec-table"><thead><tr><th>步骤</th><th>结果</th><th>说明</th></tr></thead><tbody>'+rows+'</tbody></table>' : '');
    }
    if (mode === "execute") {
      await Promise.allSettled([loadAgentRegistryAndQueue()]);
    }
    return d;
  }

  function parseBool(v){return String(v)==='true'||v===true;}
  function toNum(v,d){const n=Number(v);return Number.isFinite(n)?n:d;}

  let policyRevision = 0;
  async function loadPolicy(){
    const revision = ++policyRevision;
    $("btnSavePolicy").disabled = true;
    const d=await OpsApi.agentPolicy();
    if (revision !== policyRevision) return;
    if (!d.ok || !d.policy) {
      $("policyResult").textContent = "策略读取失败，请刷新后再保存";
      return;
    }
    $("policyResult").textContent = "";
    $("btnSavePolicy").disabled = false;
    const p = d.policy;
    const r=(p.rollout&&typeof p.rollout==='object')?p.rollout:{};
    $('polMtls').value=String(!!p.mtls_required);
    $('polConc').value=String(p.default_node_concurrency??1);
    $('polLease').value=String(p.lease_timeout_sec??60);
    $('polRetry').value=String(p.max_retries??2);
    $('polRollEnable').value=String(!!r.enabled);
    $('polVersion').value=String(r.desired_version||'');
    $('polChannel').value=String(r.channel||'stable');
    $('polPercent').value=String(r.percent??0);
    $('polAllowIds').value=Array.isArray(r.allow_ids)?r.allow_ids.join(','):'';
  }

  async function savePolicy(){
    const payload={
      mtls_required: parseBool($('polMtls').value),
      default_node_concurrency: Math.max(1, Math.min(20, toNum($('polConc').value,1))),
      lease_timeout_sec: Math.max(5, Math.min(3600, toNum($('polLease').value,60))),
      max_retries: Math.max(0, Math.min(10, toNum($('polRetry').value,2))),
      rollout:{
        enabled: parseBool($('polRollEnable').value),
        desired_version: String($('polVersion').value||'').trim(),
        channel: String($('polChannel').value||'stable').trim()||'stable',
        percent: Math.max(0, Math.min(100, toNum($('polPercent').value,0))),
        allow_ids: String($('polAllowIds').value||'').split(',').map(x=>x.trim()).filter(Boolean)
      }
    };
    const fields = [...document.querySelectorAll("[data-ops-act-panel=policy] input,[data-ops-act-panel=policy] select,#btnSavePolicy,#btnRefreshPolicy")];
    fields.forEach(field => { field.disabled = true; });
    try {
      const d = await OpsApi.updateAgentPolicy(payload);
      $("policyResult").textContent = d.ok ? "策略已保存" : "策略保存失败，已保留输入，请检查后重试";
    } finally {
      fields.forEach(field => { field.disabled = false; });
    }
  }

  async function loadAgentRegistryAndQueue(){
    const revision = ++queueRevision;
    const status=String($('qStatus').value||'').trim();
    const d=await OpsApi.agentJobs('',status,120,state.projectId,state.envKey);
    if (revision !== queueRevision) return;
    if (!d.ok) {
      $("queueSummary").replaceChildren();
      $("queueTableWrap").textContent = $("agentRegistryWrap").textContent = "队列读取失败，请刷新重试";
      return;
    }
    const jobs=Array.isArray(d.jobs)?d.jobs:[];
    const agents=(d.agents && typeof d.agents==='object')?d.agents:{};
    const regWrap=$('agentRegistryWrap');
    const keys=Object.keys(agents);
    if(!keys.length){regWrap.innerHTML='<div class="ops-workspace-empty">暂无 Agent</div>';} else {
      regWrap.innerHTML='<div class="env-line-cards">'+keys.map(k=>{
        const a=agents[k]||{};
        const st=String(a.status||'').toUpperCase();
        const cls=(st==='ONLINE'||st==='SUCCESS')?'configured':'unconfigured';
        return '<article class="env-line-card '+cls+'"><div class="env-line-card-head"><span class="env-line-platform-icon"><img src="/static/project_ui/svg/nav_agent_server.svg" alt=""></span><div class="env-line-card-title"><span class="env-line-platform">'+esc(a.agent_id||k)+'</span><span class="env-line-badge '+(cls==='configured'?'ready':'pending')+'">'+esc(STATUS_ZH[st]||st||'-')+'</span></div></div>'
          +'<dl class="env-line-fields"><div><dt>节点</dt><dd>'+esc(a.node_id||k)+'</dd></div><div><dt>版本</dt><dd>'+esc(a.version||'-')+'</dd></div><div><dt>IP</dt><dd>'+esc(a.ip||'-')+'</dd></div></dl></article>';
      }).join('')+'</div>';
    }

    const c={PENDING:0,RUNNING:0,SUCCESS:0,FAILED:0,CANCELED:0,TIMEOUT:0};
    jobs.forEach(j=>{const s=String(j.status||'').toUpperCase(); if(c[s]!==undefined)c[s]++;});
    $('queueSummary').innerHTML=''
      +'<div class="project-ops-queue-card is-pending">待执行 <b>'+c.PENDING+'</b></div>'
      +'<div class="project-ops-queue-card is-pending">运行中 <b>'+c.RUNNING+'</b></div>'
      +'<div class="project-ops-queue-card is-ready">已结束 <b>'+(c.SUCCESS+c.FAILED+c.CANCELED+c.TIMEOUT)+'</b></div>';

    if(!jobs.length){$('queueTableWrap').innerHTML='<div class="ops-workspace-empty">暂无队列任务</div>'; return;}
    function queueCardClass(st){
      const s=String(st||'').toUpperCase();
      if(s==='SUCCESS') return 'is-success';
      if(s==='FAILED'||s==='TIMEOUT'||s==='CANCELED') return 'is-failed';
      if(s==='RUNNING') return 'is-running';
      return '';
    }
    function queueBadgeClass(st){
      const s=String(st||'').toUpperCase();
      if(s==='SUCCESS') return 'success';
      if(s==='FAILED'||s==='TIMEOUT'||s==='CANCELED') return 'failed';
      if(s==='RUNNING') return 'running';
      return 'pending';
    }
    $('queueTableWrap').innerHTML=jobs.map(function(j){
      const st=String(j.status||'').toUpperCase();
      return '<article class="ops-queue-card '+queueCardClass(st)+'"><div class="ops-queue-card-head"><strong title="'+esc(j.job_id||'-')+'">'+esc(j.job_id||'-')+'</strong><span class="ops-queue-badge '+queueBadgeClass(st)+'">'+esc(STATUS_ZH[st]||st||'-')+'</span></div>'
        +'<dl class="ops-queue-fields"><div><dt>节点</dt><dd title="'+esc(j.node_id||'-')+'">'+esc(j.node_id||'-')+'</dd></div>'
        +'<div><dt>动作</dt><dd>'+esc(ACTION_ZH[j.action_type]||j.action_type||'-')+'</dd></div>'
        +'<div><dt>尝试</dt><dd>'+esc(j.attempt??0)+'</dd></div>'
        +'<div><dt>更新</dt><dd>'+esc(j.updated_at||'暂无')+'</dd></div></dl></article>';
    }).join('');
  }

  async function boot(){
    const page=document.querySelector('.ops-page')||{};
    state.projectId=page.dataset?.projectId||'';
    state.envKey=page.dataset?.envKey||document.querySelector('.ops-shell-app')?.dataset?.envKey||'production';
    state.jobStatus=(new URLSearchParams(window.location.search).get('job_status')||'').trim().toUpperCase();
    const tabs = [...page.querySelectorAll("[data-ops-act-tab]")];
    $("refreshEvents").onclick = refreshEvents;
    function showTab(key) {
      if (key === "related") refreshEvents();
      for (const button of tabs) button.setAttribute("aria-selected", String(button.dataset.opsActTab === key));
      for (const panel of page.querySelectorAll("[data-ops-act-panel]")) panel.hidden = panel.dataset.opsActPanel !== key;
    }
    for (const button of tabs) button.onclick = () => {
      showTab(button.dataset.opsActTab);
      history.replaceState(null, "", "#" + button.dataset.opsActTab);
    };
    if (tabs.some(button => "#" + button.dataset.opsActTab === location.hash)) showTab(location.hash.slice(1));
    if ($('btnRefreshPolicy')) $('btnRefreshPolicy').onclick=loadPolicy;
    if ($('btnSavePolicy')) $('btnSavePolicy').onclick=savePolicy;
    $('btnRefreshAgents').onclick=loadAgentRegistryAndQueue;
    $('btnRefreshQueue').onclick=loadAgentRegistryAndQueue;
    $('qStatus').onchange=loadAgentRegistryAndQueue;
    if(state.jobStatus && $('qStatus')) $('qStatus').value=state.jobStatus;
    await loadBasics();
    if ($('btnRefreshPolicy')) await loadPolicy();
    await loadAgentRegistryAndQueue();
    if(window.location.hash==='#queue'){
      const queueWrap=$('queueTableWrap');
      if(queueWrap && typeof queueWrap.scrollIntoView==='function') queueWrap.scrollIntoView({behavior:'smooth', block:'start'});
    }
  }
  boot();
})();
