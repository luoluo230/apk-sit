(() => {
  "use strict";
  const root = document.querySelector("[data-versions-workspace]");
  const project = root.dataset.projectId;
  const segment = encodeURIComponent;
  const admin = `/admin/projects/${segment(project)}`;
  const api = `/api/projects/${segment(project)}`;
  const {esc, normalizedEnv, versionIdsMatch, STATUS_LABELS} = window.ProjectVersionsWorkspaceLabels;
  const state = {scope: {}, ready: false, writing: false};
  const el = selector => root.querySelector(selector);
  const dialog = el("#vwDialog");
  const canEdit = root.dataset.canEdit === "true";
  const query = values => new URLSearchParams(Object.entries(values).filter(([, value]) =>
    value !== "" && value != null)).toString();
  const get = (url, signal = state.controller?.signal) =>
    PortalUI.request(url, {signal, cache: "no-store"});
  const versionApi = row => `${api}/versions/${segment(row.id)}`;
  const orderApi = order => `${api}/release-orders/${segment(order.release_order_id)}`;
  const sameScope = (row, scope) => normalizedEnv(row) === scope.env_key &&
    String(row.channel_id || row.channel || "") === scope.channel_id &&
    String(row.platform || "android").toLowerCase() === scope.platform;

  function links(group, row, order) {
    const params = {...state.scope, version_name: group?.version_name, version_id: row?.id, version_code: row?.version_code};
    const configPath = row ? `versions/${segment(row.id)}` : "version-groups";
    const {env_key, channel_id} = state.scope;
    const missing = group?.pipeline_readiness?.checks || {};
    const highlight = ["git_branch", "unity_version", "app_name", "unity_project_path", "output_base_dir"];
    if (!missing.jenkins_instance) highlight.push("jenkins_instance_id");
    if (!missing.jenkins_job) highlight.push("jenkins_job_id");
    if (!missing.pipeline) highlight.push("config_export_enabled", "resource_build_enabled", "hot_release_enabled", "apk_build_enabled");
    return {
      config: `${admin}/${configPath}/build-config?${query({...params, from: "version-group"})}`,
      fix: `${admin}/${configPath}/build-config?${query({...params, from: "prepare-gate", section: "jenkins",
        highlight: highlight.join(","), focus_reason: group?.pipeline_readiness?.blocker_hint})}`,
      journey: `${admin}/environments/${segment(env_key)}/channels/${segment(channel_id)}/build?${query({
        ...params, detail: 1, return_to: location.pathname + location.search})}`,
      history: `${admin}/build-history?${query({...params, scoped: 1})}`,
      release: order ? `${admin}/release-orders/${segment(order.release_order_id)}?${query({
        ...params, release_order_id: order.release_order_id})}` : "",
    };
  }

  function errorText(error) {
    return navigator.onLine ? error.message : "当前离线，请连接网络后重试";
  }

  function report(error, retry) {
    const message = errorText(error);
    if (!dialog.open) return PortalUI.notify(message, "error", {retry});
    const box = el("[data-error]");
    box.textContent = message;
    box.hidden = false;
    if (retry) {
      const button = document.createElement("button");
      button.type = "button";
      button.textContent = "刷新核实";
      button.onclick = retry;
      box.append(button);
    }
    box.focus();
  }

  function lock(locked) {
    state.writing = locked;
    root.inert = locked && !dialog.open;
    if (dialog.open) dialog.setAttribute("aria-busy", String(locked));
    for (const control of dialog.querySelectorAll("button, input, select, textarea")) {
      if (locked && !control.disabled) {
        control.disabled = true;
        control.dataset.locked = "";
      } else if (!locked && control.hasAttribute("data-locked")) {
        control.disabled = false;
        delete control.dataset.locked;
      }
    }
  }

  async function submit(button, task, success, selection) {
    if (!canEdit || !state.ready || state.writing) return;
    lock(true);
    try {
      const result = await PortalUI.run("versions:write", button, task);
      lock(false);
      dialog.close();
      PortalUI.notify(typeof success === "function" ? success(result) : success);
      await window.VersionWorkspace.load(typeof selection === "function" ? selection(result) : selection);
    } catch (error) {
      lock(false);
      if (!error.status || error.status >= 500) {
        state.ready = false;
        if (!dialog.open) root.inert = true;
        report(error, () => { dialog.close(); window.VersionWorkspace.load(); });
      } else report(error);
    }
  }

  async function write(url, payload = {}, method = "POST") {
    const result = await PortalUI.request(url, {
      method, headers: {"Content-Type": "application/json"}, body: JSON.stringify(payload),
    });
    return result.data ?? result;
  }

  window.VersionWorkspace = {
    root, project, admin, api, state, el, dialog, canEdit, query, segment, get, write, submit,
    errorText, report, versionApi, orderApi, sameScope, links, esc, normalizedEnv, versionIdsMatch, STATUS_LABELS,
  };
})();
