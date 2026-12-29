/* Discard stale diagnostic links and keep execution bound to the displayed selection. */
window.actionSelection = function actionSelection(state, submit) {
  const $ = id => document.getElementById(id);
  const page = document.querySelector("[data-ops-actions-page]");
  const writable = page.dataset.canExecute === "yes";
  const key = $("actTargetKey"), kind = $("actTargetType"), action = $("actType");
  const hint = $("actTargetMeta"), risk = $("actRisk");
  const target = () => state.targets.find(item => item.target_key === key.value);
  const drafts = new Map();
  const approvalFields = ["actTicket", "actApprover", "actReason"].map($);
  let draftKey = "";
  let pending = false;

  function syncApprovalDraft(item, option) {
    const requires = option?.dataset.approval === "true";
    const form = $("actTicketForm");
    const next = requires && item ? JSON.stringify([state.projectId, state.envKey,
      item.topology_id, item.target_key, item.node_id, item.agent_id, item.service_id, option.value]) : "";
    if (next !== draftKey) {
      const values = drafts.get(next);
      approvalFields.forEach((field, i) => { field.value = values?.[i] || ""; });
      draftKey = next;
    }
    form.hidden = !next;
    form.open = !!next;
  }

  function syncButtons() {
    const high = action.selectedOptions[0]?.dataset.approval === "true";
    const disabled = !writable || pending || !target() || !action.value;
    $("btnValidate").disabled = $("btnRisk").disabled = $("btnExecute").disabled = disabled;
    $("btnCreateApproval").hidden = !high;
    $("btnCreateApproval").disabled = disabled || !high;
    $("btnExecute").classList.toggle("danger", high);
    $("btnCreateApproval").title = high ? "" : "该动作无需审批";
  }

  function sync() {
    syncButtons();
    const item = target();
    const option = action.selectedOptions[0];
    $("actTarget").value = item?.service_id || item?.node_id || "";
    risk.dataset.level = option?.dataset.risk || "";
    risk.textContent = option?.dataset.observe === "true" && risk.dataset.level === "low"
      ? "当前动作为只读检查，不会修改节点状态。" : ({high:"高风险，需填写变更单、审批人和原因，审批通过后执行。",
      medium:"中风险，执行前请核对目标和影响范围。", low:"低风险，执行前请核对目标。"
    })[risk.dataset.level] || "请选择动作";
    syncApprovalDraft(item, option);
    hint.dataset.error = "false";
    hint.textContent = item && action.value
      ? [state.projectId, state.envKey, item.topology_id, item.node_id, item.agent_id].filter(Boolean).join(" · ")
      : !item ? (key.options.length > 1 ? "请选择动作目标" : "当前范围暂无匹配目标") : "请选择动作类型";
  }

  function resetResult() {
    $("execMeta").textContent = target() && action.value
      ? "已选择动作和目标，执行前请先预检查。" : "请选择动作和目标，执行前请先预检查。";
    $("execMeta").dataset.tone = "";
    $("execStatus").hidden = true;
    $("execStatus").textContent = "";
    $("execSummary").replaceChildren();
    $("execRawWrap").open = false;
    $("execRawWrap").hidden = true;
    $("execOutput").textContent = "";
  }

  function options() {
    const list = state.targets.filter(item => !kind.value || kind.value === item.target_type);
    key.replaceChildren(new Option(list.length ? "请选择动作目标" : "暂无匹配目标", ""));
    for (const item of list) key.add(new Option(item.label || item.target_key, item.target_key));
  }

  function invalidate(text) {
    drafts.delete(draftKey);
    key.value = "";
    sync();
    hint.textContent = text;
    hint.dataset.error = "true";
  }

  function initialize(ok) {
    const qs = new URLSearchParams(location.search);
    const requested = qs.get("target_key"), type = qs.get("target_type"), tid = qs.get("topology_id");
    const operation = qs.get("action_type");
    kind.value = type || "";
    options();
    if (operation) action.value = operation;
    if (requested) key.value = requested;
    const selected = target();
    const ambiguous = ["target_type", "target_key", "action_type", "topology_id", "env_key",
      "node_id", "agent_id", "service_id", "launch_visible_console"].some(name => qs.getAll(name).length > 1);
    const stale = ambiguous || (qs.has("launch_visible_console") && !["0", "1"].includes(qs.get("launch_visible_console")))
      || (type && type !== kind.value) || (operation && operation !== action.value)
      || (requested && !selected) || (tid && tid !== selected?.topology_id)
      || (selected?.target_type === "topology" && !tid)
      || ["node_id", "agent_id", "service_id"].some(name => qs.has(name) && qs.get(name) !== (selected?.[name] || ""));
    if (!ok) invalidate("获取动作或目标失败，请刷新页面重试");
    else if (stale) invalidate("链接已失效，请重新选择动作和目标");
    else { sync(); resetResult(); }
  }

  function changed() {
    resetResult();
    sync();
    const url = new URL(location.href);
    url.searchParams.delete("launch_visible_console");
    const params = {env_key:state.envKey, node_id:target()?.node_id, target_key:key.value, target_type:kind.value, action_type:action.value,
      topology_id:target()?.topology_id, agent_id:target()?.agent_id, service_id:target()?.service_id};
    for (const [name, value] of Object.entries(params)) {
      if (value) url.searchParams.set(name, value);
      else url.searchParams.delete(name);
    }
    history.replaceState(null, "", url);
  }

  async function run(mode) {
    if (!writable || pending || !target() || !action.value) return;
    pending = true;
    const selected = target();
    const label = action.selectedOptions[0].text;
    const high = action.selectedOptions[0].dataset.approval === "true";
    const fields = [...$("opFields").querySelectorAll("input,select,textarea")];
    fields.forEach(field => { field.disabled = true; });
    syncButtons();
    try {
      if (mode === "execute") {
        const answer = await PortalUI.confirmAction({
          title:"执行动作", action:"确认执行", danger:high,
          message:"请核对本次执行的目标和动作。",
          details:{"项目":state.projectId, "环境":state.envKey, "拓扑":selected.topology_id || "—",
            "目标":selected.target_key, "Agent":selected.agent_id || "—", "服务":selected.service_id || "—", "动作":label}
        });
        if (!answer) return;
      }
      sync();
      resetResult();
      $("execMeta").textContent = mode === "risk" ? "正在分析风险…" : "正在提交…";
      const result = await submit(mode);
      if (["action_target_changed", "topology_mismatch", "topology_node_not_found",
          "agent_dispatch_node_not_found", "service_not_found", "legacy_node_not_found"].includes(result.error)) {
        const fresh = await OpsApi.loadActionTargets(state.projectId, state.envKey);
        state.targets = fresh.ok && Array.isArray(fresh.targets) ? fresh.targets : [];
        options();
        invalidate("目标已失效，请重新选择或刷新页面");
      }
    } catch {
      $("execMeta").dataset.tone = "error";
      $("execMeta").textContent = "操作结果未知，请先检查任务队列。";
    } finally {
      pending = false;
      fields.forEach(field => { field.disabled = false; });
      syncButtons();
    }
  }

  kind.onchange = () => { options(); changed(); };
  key.onchange = action.onchange = changed;
  $("actTicketForm").oninput = () => {
    if (draftKey) drafts.set(draftKey, approvalFields.map(field => field.value));
    resetResult();
    sync();
  };
  $("btnRisk").onclick = () => run("risk");
  $("btnValidate").onclick = () => run("validate");
  $("btnExecute").onclick = () => run("execute");
  $("btnCreateApproval").onclick = () => run("approval");
  return {initialize, target};
};
