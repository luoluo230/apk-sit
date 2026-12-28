(() => {
  const root = document.querySelector(".version-workspace");
  if (!root) return;
  const projectId = root.dataset.projectId;
  const canEdit = root.dataset.canEdit === "true";
  const envKey = root.dataset.envKey;
  const labelsApi = window.ProjectVersionsWorkspaceLabels || {};
  const esc = labelsApi.esc || ((v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])));
  const withReturnTo = (href) => {
    try {
      const url = new URL(String(href || ""), location.origin);
      if (!url.searchParams.get("return_to")) {
        url.searchParams.set("return_to", `${location.pathname}${location.search || ""}`);
      }
      return `${url.pathname}${url.search}`;
    } catch {
      return String(href || "");
    }
  };
  const envLabels = labelsApi.ENV_LABELS || { development: "开发环境", testing: "测试环境", staging: "预发环境", production: "生产环境" };
  const statusLabels = labelsApi.STATUS_LABELS || { active: "有效", testing: "测试中", draft: "草稿", disabled: "失效", archived: "归档" };
  const bareVersionId = labelsApi.bareVersionId || ((value) => String(value || "").split("::").pop());
  const versionIdsMatch = labelsApi.versionIdsMatch || ((a, b) => {
    const left = String(a || "").trim();
    const right = String(b || "").trim();
    if (!left || !right) return false;
    return left === right || bareVersionId(left) === bareVersionId(right);
  });
  const groupModeLabels = labelsApi.GROUP_MODE_LABELS || { general: "通用", commercial: "商业化" };
  const urlParams = new URLSearchParams(location.search);
  const lockChannelId = urlParams.get("channel_id") || root.dataset.channelFilter || "";
  const lockPlatform = urlParams.get("platform") || root.dataset.platformFilter || "";
  const lockEnvKey = urlParams.get("env_key") || root.dataset.envKey || document.getElementById("versionEnvHidden")?.value || "";
  const lockDeliveryLine = urlParams.get("action") === "create_vc" && lockChannelId && lockPlatform;
  const envScoped = Boolean(lockEnvKey);
  const createVcAction = urlParams.get("action") === "create_vc";
  let rows = [];
  let versionGroups = [];
  let channels = [];
  let platforms = [];
  let filterVersionName = urlParams.get("version_name") || "";
  let activePlatformKey = lockPlatform || "";
  let selectedChannelId = lockChannelId || "";
  // 默认折叠：仅当用户点开时加入 expanded 集合
  const expandedPipelines = new Set();
  const expandedVcGroups = new Set();
  let matrixExpanded = false;
  let listPage = 1;
  const listPageSize = 20;
  let loadSeq = 0;
  let suppressChannelChange = false;
  let releaseOrderByVersion = new Map();
  let deliveryActionsByVersion = new Map();
  const scopeApi = window.DeliveryScope || {};
  const buildScopeQuery = (scope = {}, extra = {}) => (scopeApi.buildQuery ? scopeApi.buildQuery(scope, extra) : "");
  const scopeHref = (path, scope = {}, extra = {}) => (scopeApi.href ? scopeApi.href(path, scope, extra) : path);
  const startReleaseHref = (row) => scopeHref(`/admin/projects/${projectId}/versions`, {
    env_key: normalizedEnv(row),
    channel_id: channelIdOf(row),
    platform: row.platform || "",
    version_id: row.id,
    action: "edit_release",
  });
  const continueReleaseHref = startReleaseHref;
  const releaseOrderDetailHref = (row, order) => {
    if (!order?.release_order_id) return continueReleaseHref(row);
    return scopeHref(`/admin/projects/${projectId}/release-orders/${order.release_order_id}`, {
      env_key: normalizedEnv(row),
      channel_id: channelIdOf(row),
      platform: row.platform || "",
      version_id: row.id,
      version_name: row.version_name || "",
      version_code: row.version_code || "",
      release_order_id: order.release_order_id,
    });
  };
  const triggerBuildHref = (row) => scopeHref(`/admin/projects/${projectId}/release-orders/start`, {
    env_key: normalizedEnv(row),
    channel_id: channelIdOf(row),
    platform: row.platform || "",
    version_id: row.id,
    intent: "build",
  });
  const isMinimalEnv = labelsApi.isMinimalEnv || ((row) => ["development", "testing"].includes(normalizedEnv(row)));
  const releaseOrderForRow = (row) => {
    const raw = String(row?.id || "");
    return releaseOrderByVersion.get(raw) || releaseOrderByVersion.get(bareVersionId(raw)) || null;
  };
  const isBuildInProgress = (row) => releaseOrderForRow(row)?.status === "building";
  const pipelineReadyOf = (row, group) => Boolean(group?.pipeline_ready || row.pipeline_ready || row.jenkins_job_id || (row.pipeline || {}).jenkins_job_id);
  const RELEASE_CONTINUE_STATUSES = new Set(
    Object.keys(labelsApi.RELEASE_CONTINUE_STATUSES || {
      artifacts_ready: 1, precheck_failed: 1, ready: 1, awaiting_approval: 1, approved: 1, published: 1
    })
  );
  const releaseStatusLabels = labelsApi.RELEASE_STATUS_LABELS || {
    draft: "草稿", building: "构建中", artifacts_ready: "产物就绪", precheck_failed: "预检失败",
    ready: "待发布", awaiting_approval: "待审批", approved: "已审批", published: "已发布"
  };

  const httpApi = window.ProjectVersionsWorkspaceHttp || {};
  const csrfHeaders = httpApi.csrfHeaders || (() => {
    const token = document.querySelector('meta[name="csrf-token"]');
    return token && token.content ? { "X-CSRFToken": token.content } : {};
  });
  const request = httpApi.request
    ? (url, options = {}) => httpApi.request(url, options)
    : async (url, options = {}) => {
      const method = String(options.method || "GET").toUpperCase();
      const headers = { ...(options.headers || {}), ...(["POST", "PUT", "PATCH", "DELETE"].includes(method) ? csrfHeaders() : {}) };
      const response = await fetch(url, { ...options, headers, credentials: "same-origin" });
      const text = await response.text();
      let data = null;
      try {
        data = JSON.parse(text);
      } catch (_error) {
        if (text.trim().startsWith("<")) throw new Error("会话已过期，请重新登录后重试");
        throw new Error(response.status === 400 && /CSRF/i.test(text) ? "安全校验失败，请刷新页面后重试" : `请求失败 (${response.status})`);
      }
      if (!response.ok || data.error || data.ok === false) throw new Error(typeof data.error === "string" ? data.error : data.error?.message || "请求失败");
      return data;
    };
  const toast = httpApi.toast || ((message, type = "success") => {
    let host = document.querySelector(".toast-stack");
    if (!host) {
      host = document.createElement("div");
      host.className = "toast-stack";
      document.body.append(host);
    }
    const node = document.createElement("div");
    node.className = `toast ${type}`;
    node.textContent = message;
    host.append(node);
    setTimeout(() => node.remove(), 3500);
  });
  const normalizedEnv = labelsApi.normalizedEnv || ((row) => row.env_key || ({ dev: "development", test: "testing", staging: "staging", production: "production" }[row.stage] || row.stage || "development"));
  const channelIdOf = (row) => String(row.channel_id || row.channel || "").trim();
  const deliveryKey = (row) => `${normalizedEnv(row)}:${channelIdOf(row)}:${row.platform || "android"}`;
  const channelNameOf = (channelId) => {
    const hit = channels.find((item) => item.channel_id === channelId);
    return hit?.channel_name || channelId || "-";
  };
  const channelFilterValue = () =>
    document.getElementById("versionChannel")?.value || selectedChannelId || "";
  const platformLabelOf = (platformValue) => {
    const hit = platforms.find((item) => item.value === platformValue);
    return hit?.label || platformValue || "-";
  };
  const activeEnvKey = () => {
    const sel = document.getElementById("versionEnv");
    if (sel?.value) return sel.value;
    return lockEnvKey || document.getElementById("versionEnvHidden")?.value || "";
  };
  const activePlatform = () => {
    const tab = document.querySelector(".version-platform-tab.active");
    if (tab?.dataset.platform) return tab.dataset.platform;
    if (activePlatformKey) return activePlatformKey;
    return document.getElementById("versionPlatform")?.value || "";
  };
  const activeChannelId = () => {
    const filterValue = document.getElementById("versionChannel")?.value || "";
    if (lockDeliveryLine && lockChannelId) return lockChannelId;
    if (filterValue) return filterValue;
    return channels[0]?.channel_id || "";
  };
  const platformTabsVisible = () => false;
  const scopeQueryString = () => {
    const parts = [];
    const env = activeEnvKey();
    const platform = activePlatform();
    const channel = document.getElementById("versionChannel")?.value || "";
    if (env) parts.push(`env_key=${encodeURIComponent(env)}`);
    if (platform) parts.push(`platform=${encodeURIComponent(platform)}`);
    if (channel) parts.push(`channel_id=${encodeURIComponent(channel)}`);
    if (filterVersionName) parts.push(`version_name=${encodeURIComponent(filterVersionName)}`);
    return parts.join("&");
  };
  const syncScopeUrl = () => {
    const env = activeEnvKey();
    const platform = activePlatform();
    const channel = document.getElementById("versionChannel")?.value || "";
    if (env) urlParams.set("env_key", env);
    else urlParams.delete("env_key");
    if (platform) urlParams.set("platform", platform);
    else urlParams.delete("platform");
    if (channel) urlParams.set("channel_id", channel);
    else urlParams.delete("channel_id");
    if (filterVersionName) urlParams.set("version_name", filterVersionName);
    else urlParams.delete("version_name");
    urlParams.delete("action");
    const qs = urlParams.toString();
    history.replaceState(null, "", `${location.pathname}${qs ? `?${qs}` : ""}`);
  };
  const useAllEnvChannels = () => false;
  const currentScope = () => ({
    env_key: activeEnvKey() || envKey || "production",
    channel_id: document.getElementById("versionChannel")?.value || "",
    platform: activePlatform(),
  });

  const updateScopeBanner = () => {
    const env = activeEnvKey() || envKey || "production";
    const envLink = document.getElementById("versionScopeEnvLink");
    if (envLink) envLink.href = `/admin/projects/${projectId}/environments/${encodeURIComponent(env)}`;
  };

  const updateBuildHistoryLink = () => {
    const link = document.getElementById("versionBuildHistoryLink");
    if (!link) return;
    const scope = currentScope();
    link.href = scopeHref(`/admin/projects/${projectId}/build-history`, scope, { scoped: "1" });
  };

  const updateBuildJourneyLink = () => {
    const link = document.getElementById("versionBuildJourneyLink");
    if (!link) return;
    const scope = currentScope();
    const env = scope.env_key || envKey || "development";
    const channel = scope.channel_id || lockChannelId || "1001";
    const qs = new URLSearchParams();
    if (scope.platform) qs.set("platform", scope.platform);
    const query = qs.toString();
    link.href = withReturnTo(`/admin/projects/${encodeURIComponent(projectId)}/environments/${encodeURIComponent(env)}/channels/${encodeURIComponent(channel)}/build${query ? `?${query}` : ""}`);
  };

  const scopeSummaryText = () => {
    const env = activeEnvKey();
    const platform = activePlatform();
    if (env && platform && useAllEnvChannels()) {
      const names = channels.map((item) => item.channel_name).filter(Boolean);
      return [envLabels[env] || env, platformLabelOf(platform), names.join("、") || "-"].join(" · ");
    }
    const channel = activeChannelId();
    const parts = [];
    if (env) parts.push(envLabels[env] || env);
    if (platform) parts.push(platformLabelOf(platform));
    if (channel) parts.push(channelNameOf(channel));
    return parts.join(" · ");
  };

  let openGroupDialog = () => {};
  let deleteGroup = () => {};
  let openVersionDialog = () => {};
  let closeGroupDialog = () => {};
  let closeVersionDialog = () => {};
  let openAcceptDialog = () => {};
  let closeAcceptDialog = () => {};
  let submitAcceptance = () => {};
  let enterPipelineStep = () => {};

  const rowsApi = window.ProjectVersionsWorkspaceRows
    ? window.ProjectVersionsWorkspaceRows.create({
        projectId, canEdit, esc, envLabels, statusLabels, request, toast, withReturnTo, scopeHref,
        channelIdOf, channelNameOf, normalizedEnv, activePlatform, lockEnvKey,
        isBuildInProgress, pipelineReadyOf, releaseOrderDetailHref, triggerBuildHref, isMinimalEnv,
        RELEASE_CONTINUE_STATUSES, expandedPipelines, expandedVcGroups, listPageSize,
        updateBuildHistoryLink, updateBuildJourneyLink, updateScopeBanner,
        getRows: () => rows, getVersionGroups: () => versionGroups,
        getFilterVersionName: () => filterVersionName,
        getReleaseOrderByVersion: () => releaseOrderByVersion,
        getDeliveryActionsByVersion: () => deliveryActionsByVersion,
        getListPage: () => listPage, setListPage: (v) => { listPage = v; },
      })
    : null;
  const handleDownloadClick = (...args) => rowsApi.handleDownloadClick(...args);
  const versionStatusHtml = (...args) => rowsApi.versionStatusHtml(...args);
  const artifactStatusHtml = (...args) => rowsApi.artifactStatusHtml(...args);
  const latestBuildHtml = (...args) => rowsApi.latestBuildHtml(...args);
  const closeVcDrawer = (...args) => rowsApi.closeVcDrawer(...args);
  const openVcDrawer = (...args) => rowsApi.openVcDrawer(...args);
  const exportCsv = (...args) => rowsApi.exportCsv(...args);
  const openDownloadPicker = (...args) => rowsApi.openDownloadPicker(...args);
  const loadDeliveryActions = (...args) => rowsApi.loadDeliveryActions(...args);
  const render = (...args) => rowsApi.render(...args);

  const pipelineApi = window.ProjectVersionsWorkspacePipeline
    ? window.ProjectVersionsWorkspacePipeline.create({
        projectId, canEdit, esc, envKey, withReturnTo, scopeHref, channelFilterValue,
        channelIdOf, channelNameOf, platformLabelOf, normalizedEnv, activeEnvKey, activePlatform,
        lockEnvKey, envScoped, statusLabels, pipelineReadyOf, isBuildInProgress,
        expandedPipelines, expandedVcGroups, versionStatusHtml, artifactStatusHtml, latestBuildHtml,
        toast, request,
        getReleaseOrderByVersion: () => releaseOrderByVersion,
        getRows: () => rows, getVersionGroups: () => versionGroups, getRender: () => render,
        openVersionDialog: (...a) => openVersionDialog(...a),
        openVcDrawer: (...a) => openVcDrawer(...a),
      })
    : null;
  openAcceptDialog = (...args) => pipelineApi.openAcceptDialog(...args);
  closeAcceptDialog = (...args) => pipelineApi.closeAcceptDialog(...args);
  submitAcceptance = (...args) => pipelineApi.submitAcceptance(...args);
  enterPipelineStep = (...args) => pipelineApi.enterPipelineStep(...args);

  if (rowsApi) {
    rowsApi.bindList({
      groupRowHtml: (...a) => pipelineApi.groupRowHtml(...a),
      emptyListHtml: (...a) => pipelineApi.emptyListHtml(...a),
      deriveGroupPipeline: (...a) => pipelineApi.deriveGroupPipeline(...a),
      openGroupDialog: (...a) => openGroupDialog(...a),
      deleteGroup: (...a) => deleteGroup(...a),
      openVersionDialog: (...a) => openVersionDialog(...a),
      openAcceptDialog: (...a) => openAcceptDialog(...a),
      enterPipelineStep: (...a) => enterPipelineStep(...a),
    });
  }

  const scopeUi = window.ProjectVersionsWorkspaceScope
    ? window.ProjectVersionsWorkspaceScope.create({
        projectId,
        canEdit,
        esc,
        envLabels,
        lockEnvKey,
        lockChannelId,
        lockPlatform,
        lockDeliveryLine,
        toast,
        syncScopeUrl,
        scopeSummaryText,
        activeEnvKey,
        activePlatform,
        activeChannelId,
        platformTabsVisible,
        useAllEnvChannels,
        getChannels: () => channels,
        setChannels: (v) => { channels = v; },
        getPlatforms: () => platforms,
        setPlatforms: (v) => { platforms = v; },
        getVersionGroups: () => versionGroups,
        getSelectedChannelId: () => selectedChannelId,
        setSelectedChannelId: (v) => { selectedChannelId = v; },
        getActivePlatformKey: () => activePlatformKey,
        setActivePlatformKey: (v) => { activePlatformKey = v; },
        setSuppressChannelChange: (v) => { suppressChannelChange = v; },
        getRoot: () => root,
        load: () => load(),
        getForm: () => document.getElementById("versionForm"),
      })
    : null;
  const contextOptionsUrl = (...a) => scopeUi.contextOptionsUrl(...a);
  const ensureEnvSelectOption = (...a) => scopeUi.ensureEnvSelectOption(...a);
  const applyContextOptions = (...a) => scopeUi.applyContextOptions(...a);
  const refreshVersionNameSelect = (...a) => scopeUi.refreshVersionNameSelect(...a);
  const renderPlatformTabs = (...a) => scopeUi.renderPlatformTabs(...a);
  const applyLineSelection = (...a) => scopeUi.applyLineSelection(...a);
  const applyEnvScopedUi = (...a) => scopeUi.applyEnvScopedUi(...a);
  const versionGroupsUrl = (...a) => scopeUi.versionGroupsUrl(...a);
  const scopedPayload = (...a) => scopeUi.scopedPayload(...a);
  const buildVersionFormPayload = (...a) => scopeUi.buildVersionFormPayload(...a);
  const updateScopeFormUi = (...a) => scopeUi.updateScopeFormUi(...a);

  const load = async () => {
    const host = document.getElementById("versionGroups");
    const seq = ++loadSeq;
    try {
      const envFilterValue = lockEnvKey || document.getElementById("versionEnv")?.value || envKey || "";
      const [versionData, groupData, context, releaseOrdersRes] = await Promise.all([
        request(`/admin/projects/${projectId}/versions/list`),
        request(versionGroupsUrl()),
        request(contextOptionsUrl(envFilterValue)),
        request(`/api/projects/${projectId}/release-orders`).catch(() => ({ data: [] })),
      ]);
      if (seq !== loadSeq) return;
      rows = versionData.versions || [];
      versionGroups = groupData.version_groups || [];
      releaseOrderByVersion = new Map();
      (releaseOrdersRes.data || []).forEach((order) => {
        const vid = String(order.version_id || "");
        if (!vid) return;
        const keys = [vid, bareVersionId(vid)].filter(Boolean);
        keys.forEach((key) => {
          const existing = releaseOrderByVersion.get(key);
          if (!existing || String(order.updated_at || "") > String(existing.updated_at || "")) {
            releaseOrderByVersion.set(key, order);
          }
        });
      });
      deliveryActionsByVersion = new Map();
      await loadDeliveryActions(rows.map((row) => row.id));
      applyContextOptions(context, {
        env: envFilterValue,
        filterPlatformSelect: document.getElementById("versionPlatform"),
      });
      const filterChannel = document.getElementById("versionChannel");
      if (filterChannel && !envFilterValue) {
        const uniq = new Map();
        rows.forEach((row) => {
          const cid = channelIdOf(row);
          if (cid) uniq.set(cid, channelNameOf(cid));
        });
        const current = filterChannel.value;
        filterChannel.innerHTML = '<option value="">全部渠道</option>' + [...uniq.entries()].map(([cid, name]) => `<option value="${esc(cid)}">${esc(name)}</option>`).join("");
        if (current && (current === "" || uniq.has(current))) filterChannel.value = current;
        filterChannel.disabled = Boolean(lockDeliveryLine);
      }
      renderPlatformTabs();
      refreshVersionNameSelect();
      render();
      syncScopeUrl();
    } catch (error) {
      if (host) host.innerHTML = `<div class="version-empty">${esc(error.message || "加载失败")}</div>`;
      toast(error.message || "加载失败", "error");
    }
  };

  const dialogsApi = window.ProjectVersionsWorkspaceDialogs
    ? window.ProjectVersionsWorkspaceDialogs.create({
        projectId,
        canEdit,
        envKey,
        envLabels,
        lockEnvKey,
        lockDeliveryLine,
        envScoped,
        request,
        toast,
        activeEnvKey,
        activePlatform,
        activeChannelId,
        getVersionGroups: () => versionGroups,
        getFilterVersionName: () => filterVersionName,
        setFilterVersionName: (v) => { filterVersionName = v; },
        load: () => load(),
        scopedPayload,
        refreshVersionNameSelect,
        ensureEnvSelectOption,
        contextOptionsUrl,
        applyContextOptions,
        updateScopeFormUi,
      })
    : null;
  closeGroupDialog = (...args) => dialogsApi.closeGroupDialog(...args);
  openGroupDialog = (...args) => dialogsApi.openGroupDialog(...args);
  deleteGroup = (...args) => dialogsApi.deleteGroup(...args);
  closeVersionDialog = (...args) => dialogsApi.closeVersionDialog(...args);
  openVersionDialog = (...args) => dialogsApi.openVersionDialog(...args);
  const form = dialogsApi ? dialogsApi.getForm() : document.getElementById("versionForm");
  const groupForm = dialogsApi ? dialogsApi.getGroupForm() : document.getElementById("versionGroupForm");
  const isGroupEditMode = () => dialogsApi.isGroupEditMode();

  const eventsApi = window.ProjectVersionsWorkspaceEvents
    ? window.ProjectVersionsWorkspaceEvents.create({
        root, projectId, canEdit, createVcAction, urlParams, request, toast,
        lockEnvKey, lockDeliveryLine, form, groupForm, scopeApi, versionIdsMatch,
        channelIdOf, activePlatform, isGroupEditMode, releaseOrderDetailHref, startReleaseHref,
        openGroupDialog: (...a) => openGroupDialog(...a),
        openVersionDialog: (...a) => openVersionDialog(...a),
        closeGroupDialog: (...a) => closeGroupDialog(...a),
        closeVersionDialog: (...a) => closeVersionDialog(...a),
        closeVcDrawer: (...a) => closeVcDrawer(...a),
        exportCsv: (...a) => exportCsv(...a),
        render: (...a) => render(...a),
        load: (...a) => load(...a),
        handleDownloadClick: (...a) => handleDownloadClick(...a),
        openDownloadPicker: (...a) => openDownloadPicker(...a),
        openVcDrawer: (...a) => openVcDrawer(...a),
        applyLineSelection: (...a) => applyLineSelection(...a),
        syncScopeUrl: (...a) => syncScopeUrl(...a),
        applyEnvScopedUi: (...a) => applyEnvScopedUi(...a),
        buildVersionFormPayload: (...a) => buildVersionFormPayload(...a),
        contextOptionsUrl: (...a) => contextOptionsUrl(...a),
        applyContextOptions: (...a) => applyContextOptions(...a),
        scopedPayload: (...a) => scopedPayload(...a),
        closeAcceptDialog: (...a) => closeAcceptDialog(...a),
        submitAcceptance: (...a) => submitAcceptance(...a),
        getRows: () => rows,
        getReleaseOrderByVersion: () => releaseOrderByVersion,
        getDeliveryActionsByVersion: () => deliveryActionsByVersion,
        getListPage: () => listPage,
        setListPage: (v) => { listPage = v; },
        getSelectedChannelId: () => selectedChannelId,
        setSelectedChannelId: (v) => { selectedChannelId = v; },
        getSuppressChannelChange: () => suppressChannelChange,
        getMatrixExpanded: () => matrixExpanded,
        setMatrixExpanded: (v) => { matrixExpanded = v; },
      })
    : null;
  if (eventsApi) eventsApi.bind();

})();
