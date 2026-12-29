(() => {
  "use strict";
  const $ = id => document.getElementById(id);
  const {projectId, envKey} = document.querySelector(".diag-page").dataset;
  const statusText = {ONLINE:"在线", DEGRADED:"异常", OFFLINE:"离线", UNKNOWN:"未知", PASS:"通过",
    FAILED:"失败", SUCCESS:"成功", READY:"就绪", RUNNING:"运行中", MAINTENANCE:"维护中", STOPPED:"已停止"};
  const levels = {ok:["健康", "green"], warning:["警告", "amber"], critical:["严重", "red"]};
  const state = {rows:[], filtered:[], ready:false, revision:0};

  function actionHref(action) {
    if (action.href) return action.href;
    const query = new URLSearchParams({project_id:projectId, env_key:envKey});
    if (action.topology_id) query.set("topology_id", action.topology_id);
    if (action.target_key) query.set("target_key", action.target_key);
    if (action.action_type) query.set("action_type", action.action_type);
    return "/admin/projects/" + encodeURIComponent(projectId) + "/actions?" + query;
  }

  function element(type, text, cls) {
    const node = document.createElement(type);
    node.textContent = text;
    if (cls) node.className = cls;
    return node;
  }

  function issues(row) {
    const messages = (row.issues || []).filter(Boolean);
    return messages.length ? messages.join("；") : row.message || row.onboarding_check || "暂无";
  }

  function sampleTime(value) {
    const stamp = new Date(value);
    return value && Number.isFinite(stamp.getTime()) ? stamp.toLocaleString("sv-SE", {hour12:false}) : "—";
  }

  function showDetails(row) {
    const dialog = $("diagDetail");
    const list = dialog.querySelector("dl");
    const links = dialog.querySelector(".op-repairs");
    list.replaceChildren();
    links.replaceChildren();
    for (const [label, value] of [
      ["节点", row.id], ["名称", row.name], ["拓扑", row.topology], ["角色", row.role],
      ["运行状态", statusText[row.status] || row.status], ["Agent", row.agent_id],
      ["探活结果", statusText[row.probe_status] || row.probe_status],
      ["检查结果", issues(row)], ["采样时间", row.sampledAt]
    ]) list.append(element("dt", label), element("dd", value || "—"));
    for (const action of row.fix_actions || []) {
      const link = element("a", action.label || action.action_type, "record-btn");
      link.href = actionHref(action);
      if (action.risk === "high") link.classList.add("danger");
      links.append(link);
    }
    dialog.showModal();
  }

  function applyFilters() {
    if (!state.ready) return;
    const q = $("fNode").value.trim().toLowerCase();
    const role = $("fRole").value, status = $("fStatus").value;
    state.filtered = state.rows.filter(row =>
      (!q || [row.id, row.agent_id].some(v => String(v || "").toLowerCase().includes(q))) &&
      (!role || role === row.role) && (!status || status === row.status));
    const body = document.querySelector("#diagTableWrap tbody");
    body.replaceChildren();
    for (const row of state.filtered) {
      const tr = body.insertRow();
      const open = () => showDetails(row);
      const node = element("button", row.id, "detail-link");
      node.type = "button";
      node.onclick = open;
      tr.insertCell().append(node);
      tr.insertCell().textContent = row.topology;
      tr.insertCell().textContent = row.role || "—";
      const [label, tone] = levels[row.severity] || ["未知", "muted"];
      const badge = element("span", label, "record-tag " + tone);
      badge.title = statusText[row.status] || row.status;
      tr.insertCell().append(badge);
      const time = tr.insertCell();
      time.textContent = row.sampledAt.split(" ").at(-1);
      time.title = row.sampledAt;
      const button = element("button", "查看详情", "detail-link");
      button.type = "button";
      button.onclick = open;
      tr.insertCell().append(button);
    }
    $("btnExportDiag").disabled = !state.filtered.length;
    $("diagResult").textContent = state.filtered.length ? "" : state.rows.length
      ? "暂无匹配节点，请调整筛选条件。" : "当前环境暂无诊断节点。";
  }

  function csvValue(value) {
    let text = String(value ?? "");
    if (/^\s*[=+@-]/.test(text)) text = "'" + text;
    return '"' + text.replaceAll('"', '""') + '"';
  }

  function exportCsv() {
    if (!state.ready || !state.filtered.length) return;
    const lines = ["id,role,agent_id,probe_status,status,message,topology_id,severity,sampled_at"];
    for (const row of state.filtered) {
      lines.push([row.id, row.role, row.agent_id, row.probe_status, row.status, issues(row),
        row.topology_id, row.severity, row.sampledAt].map(csvValue).join(","));
    }
    const link = document.createElement("a");
    link.href = URL.createObjectURL(new Blob(["\uFEFF", lines.join("\r\n")], {type:"text/csv;charset=utf-8"}));
    link.download = "ops_diagnostics_" + Date.now() + ".csv";
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  }

  function renderMetrics(summary) {
    const fields = ["total_nodes", "ok_nodes", "warning", "critical"];
    document.querySelectorAll("#diagMetrics strong").forEach((el, index) => {
      el.textContent = summary?.[fields[index]] ?? "—";
    });
  }

  function options(select, values, labels = {}) {
    const selected = select.value;
    select.replaceChildren(select.options[0]);
    for (const value of new Set([...values, selected].filter(Boolean))) select.add(new Option(labels[value] || value, value));
    select.value = selected;
  }

  async function refresh() {
    const id = ++state.revision;
    state.ready = false;
    $("diagDetail").close();
    $("btnRefreshDiag").disabled = $("btnExportDiag").disabled = true;
    document.querySelector("#diagTableWrap tbody").replaceChildren();
    renderMetrics();
    $("diagResult").textContent = "正在读取诊断数据…";
    try {
      const data = await OpsApi.loadDiagnosticsSummary(projectId, envKey);
      if (id !== state.revision) return;
      if (!data.ok || !Array.isArray(data.checks)) throw new Error("诊断失败");
      state.rows = data.checks.map(row => ({...row, sampledAt:sampleTime(row.sampled_at), id:row.node_id || row.id || row.name,
        status:String(row.status || "UNKNOWN").toUpperCase(),
        topology:row.topology_id && row.topology_id === data.topology_id
          ? data.topology_name || row.topology_id : row.topology_id || "—"}));
      options($("fRole"), state.rows.map(row => row.role));
      options($("fStatus"), state.rows.map(row => row.status), statusText);
      renderMetrics(data.summary);
      state.ready = true;
      applyFilters();
    } catch {
      if (id !== state.revision) return;
      state.ready = false;
      state.rows = state.filtered = [];
      renderMetrics();
      $("diagResult").textContent = "诊断数据加载失败，请刷新重试。";
    } finally {
      if (id === state.revision) $("btnRefreshDiag").disabled = false;
    }
  }

  $("diagFilter").onsubmit = event => { event.preventDefault(); applyFilters(); };
  $("diagFilter").oninput = applyFilters;
  $("diagFilter").onreset = () => setTimeout(applyFilters, 0);
  $("btnRefreshDiag").onclick = refresh;
  $("btnExportDiag").onclick = exportCsv;
  window.addEventListener("pagehide", () => state.revision++);
  window.addEventListener("pageshow", event => { if (event.persisted) refresh(); });
  refresh();
})();
