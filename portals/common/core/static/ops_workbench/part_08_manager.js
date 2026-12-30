  function clearManagerCopy() {
    const source = $("topologyCopySource");
    delete source.dataset.pendingId;
    delete source.dataset.reselect;
    source.value = "";
    refreshCopySources();
    $("topologyCreateError").textContent = "";
  }

  async function loadManagerRows() {
    const request = ++managerRequest;
    const body = $("topologyRegistryRows");
    state.managerTopologies = null;
    refreshCopySources();
    $("topologyManagerPageInfo").textContent = "";
    $("topologyManagerPageNum").textContent = "—";
    for (const id of ["topologyManagerPrev", "topologyManagerNext", "topologyManagerPageSize"]) {
      $(id).disabled = true;
    }
    body.innerHTML = '<tr><td colspan="9" role="status">正在加载拓扑列表…</td></tr>';
    const resp = await OpsApi.loadTopologies({project_id:state.projectId, env_key:state.envKey});
    if (request !== managerRequest) return;
    if (!resp?.ok || !Array.isArray(resp.topologies)) {
      body.innerHTML = '<tr><td colspan="9" class="manager-load-error" role="alert">'
        + '拓扑列表加载失败 <button type="button" class="btn">重新加载列表</button></td></tr>';
      body.querySelector("button").onclick = () => {
        $("btnCloseTopologyManager").focus();
        loadManagerRows();
      };
      return;
    }
    state.managerTopologies = resp.topologies.filter(item => item.env_key === state.envKey);
    state.topologies = state.managerTopologies;
    renderScopeSelectors();
    if ($("topologyCopySource").dataset.pendingId) $("topologyCreateError").textContent = "";
    refreshCopySources();
    renderTopologyManagerList();
  }
