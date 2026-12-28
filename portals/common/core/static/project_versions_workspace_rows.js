/**
 * 版本工作台 — 行内 HTML / 抽屉 / CSV / 列表 render。
 */
(function (global) {
  "use strict";

  function create(ctx) {
    var projectId = ctx.projectId;
    var canEdit = !!ctx.canEdit;
    var esc = ctx.esc;
    var envLabels = ctx.envLabels || {};
    var statusLabels = ctx.statusLabels || {};
    var request = ctx.request;
    var toast = ctx.toast || function () {};
    var withReturnTo = ctx.withReturnTo;
    var scopeHref = ctx.scopeHref;
    var channelIdOf = ctx.channelIdOf;
    var channelNameOf = ctx.channelNameOf;
    var normalizedEnv = ctx.normalizedEnv;
    var activePlatform = ctx.activePlatform;
    var lockEnvKey = ctx.lockEnvKey || "";
    var isBuildInProgress = ctx.isBuildInProgress;
    var pipelineReadyOf = ctx.pipelineReadyOf;
    var releaseOrderDetailHref = ctx.releaseOrderDetailHref;
    var triggerBuildHref = ctx.triggerBuildHref;
    var isMinimalEnv = ctx.isMinimalEnv;
    var RELEASE_CONTINUE_STATUSES = ctx.RELEASE_CONTINUE_STATUSES;
    var getRows = ctx.getRows || function () { return []; };
    var getVersionGroups = ctx.getVersionGroups || function () { return []; };
    var getFilterVersionName = ctx.getFilterVersionName || function () { return ""; };
    var getReleaseOrderByVersion = ctx.getReleaseOrderByVersion || function () { return new Map(); };
    var getDeliveryActionsByVersion = ctx.getDeliveryActionsByVersion || function () { return new Map(); };
    var expandedPipelines = ctx.expandedPipelines;
    var expandedVcGroups = ctx.expandedVcGroups;
    var getListPage = ctx.getListPage || function () { return 1; };
    var setListPage = ctx.setListPage || function () {};
    var listPageSize = ctx.listPageSize || 20;
    var updateBuildHistoryLink = ctx.updateBuildHistoryLink || function () {};
    var updateBuildJourneyLink = ctx.updateBuildJourneyLink || function () {};
    var updateScopeBanner = ctx.updateScopeBanner || function () {};

    // late-bound
    var _groupRowHtml = function () { return ""; };
    var _emptyListHtml = function () { return ""; };
    var _deriveGroupPipeline = function () { return null; };
    var _openGroupDialog = function () {};
    var _deleteGroup = function () {};
    var _openVersionDialog = function () {};
    var _openAcceptDialog = function () {};
    var _enterPipelineStep = function () {};

    function bindList(deps) {
      deps = deps || {};
      if (deps.groupRowHtml) _groupRowHtml = deps.groupRowHtml;
      if (deps.emptyListHtml) _emptyListHtml = deps.emptyListHtml;
      if (deps.deriveGroupPipeline) _deriveGroupPipeline = deps.deriveGroupPipeline;
      if (deps.openGroupDialog) _openGroupDialog = deps.openGroupDialog;
      if (deps.deleteGroup) _deleteGroup = deps.deleteGroup;
      if (deps.openVersionDialog) _openVersionDialog = deps.openVersionDialog;
      if (deps.openAcceptDialog) _openAcceptDialog = deps.openAcceptDialog;
      if (deps.enterPipelineStep) _enterPipelineStep = deps.enterPipelineStep;
    }

    function rows() { return getRows(); }
    function versionGroups() { return getVersionGroups(); }
    function filterVersionName() { return getFilterVersionName(); }
    function releaseOrderByVersion() { return getReleaseOrderByVersion(); }
    function deliveryActionsByVersion() { return getDeliveryActionsByVersion(); }

  const downloadLabels = (row = {}) => ({
    env: envLabels[normalizedEnv(row)] || normalizedEnv(row),
    channel: row.channel_name || row.channel_label || channelNameOf(channelIdOf(row)),
    platform: row.platform_label || row.platform || "",
  });

  const handleDownloadClick = async (versionId) => {
    const vid = String(versionId || "").trim();
    if (!vid) {
      toast("缺少 VersionCode 标识，无法下载", "error");
      return;
    }
    const row = rows().find((item) => String(item.id || "") === vid) || { id: vid };
    const adl = window.ArtifactDownload;
    if (!adl) {
      toast("下载组件未加载，请刷新页面后重试", "error");
      return;
    }
    try {
      await adl.open({
        projectId,
        versionId: vid,
        row,
        request: (url) => request(url),
        labels: downloadLabels(row),
      });
    } catch (error) {
      toast(error.message || "下载信息加载失败", "error");
    }
  };

  const platformIconOf = (platform) => {
    const p = String(platform || "").toLowerCase();
    if (p.includes("ios") || p === "iphone") return "file_ios.svg";
    if (p.includes("win")) return "file_windows.svg";
    return "file_android.svg";
  };
  const formatUpdatedAt = (row) => {
    const raw = row.updated_at || row.build_time || row.created_at || "";
    if (!raw) return "—";
    const text = String(raw);
    if (text.length >= 16) return text.slice(0, 16).replace("T", " ");
    return text;
  };
  const versionStatusHtml = (row) => {
    if (row.active_bundle_id) return '<span class="version-pill active">已发布</span>';
    if (isBuildInProgress(row)) return '<span class="version-pill building">构建中</span>';
    if (row.version_status === "disabled") return '<span class="version-pill disabled">失效</span>';
    if (row.version_status === "archived") return '<span class="version-pill archived">归档</span>';
    const st = row.version_status || "draft";
    return `<span class="version-pill ${esc(st)}">${esc(row.version_status_label || statusLabels[st] || st)}</span>`;
  };
  const artifactStatusHtml = (row) => {
    if (row.apk_status === "found") return '<span class="version-artifact-status ready">完整</span>';
    if (isBuildInProgress(row)) return '<span class="version-artifact-status pending">构建中</span>';
    return '<span class="version-artifact-status missing">产物不完整</span>';
  };
  const latestBuildHtml = (row) => {
    const num = row.build_number || row.jenkins_build_number || (row.pipeline || {}).last_build_number;
    if (num) {
      const qs = new URLSearchParams({
        env_key: normalizedEnv(row),
        channel_id: channelIdOf(row),
        platform: row.platform || "",
        version_id: row.id || "",
        version_name: row.version_name || "",
        version_code: row.version_code || "",
        build_number: String(num),
        scoped: "1",
      });
      return `<a class="version-build-link" href="/admin/projects/${projectId}/build-history?${qs.toString()}">#${esc(num)}</a>`;
    }
    return '<span class="version-group-dash">—</span>';
  };
  const versionNameTagHtml = (row, group) => {
    const mode = group?.version_mode || row.version_mode || "general";
    if (mode === "commercial") return '<span class="pm-tag pm-tag--official">正式</span>';
    if (row.version_status === "draft") return '<span class="pm-tag pm-tag--draft">草稿</span>';
    if (row.version_status === "testing") return '<span class="pm-tag pm-tag--test">测试版</span>';
    return '<span class="pm-tag pm-tag--prerelease">预发布</span>';
  };

  const closeVcDrawer = () => {
    const drawer = document.getElementById("versionVcDrawer");
    if (!drawer) return;
    drawer.classList.add("is-hidden");
    drawer.setAttribute("aria-hidden", "true");
  };

  const openVcDrawer = async (row) => {
    if (!row) return;
    const drawer = document.getElementById("versionVcDrawer");
    const body = document.getElementById("versionVcDrawerBody");
    const foot = document.getElementById("versionVcDrawerFoot");
    if (!drawer || !body) return;
    document.getElementById("versionVcDrawerTitle").textContent = `${row.version_name || "-"} · VC ${row.version_code || "-"}`;
    document.getElementById("versionVcDrawerSubtitle").textContent = [
      envLabels[normalizedEnv(row)] || normalizedEnv(row),
      row.channel_name || channelNameOf(channelIdOf(row)),
      row.platform_label || row.platform || "-",
    ].join(" · ");
    body.innerHTML = `<div class="version-download-empty"><strong>正在加载详情…</strong></div>`;
    foot.innerHTML = "";
    drawer.classList.remove("is-hidden");
    drawer.setAttribute("aria-hidden", "false");
    let downloadInfo = row.apk_download || {};
    try {
      const data = await request(`/api/projects/${projectId}/versions/${encodeURIComponent(row.id)}/apk-download-info`);
      downloadInfo = { ...downloadInfo, ...data };
    } catch (_) { /* keep row data */ }
    if (!deliveryActionsByVersion().has(String(row.id || ""))) {
      await loadDeliveryActions([row.id]);
    }
    const cached = deliveryActionsByVersion().get(String(row.id || "")) || {};
    const building = isBuildInProgress(row);
    const artifactReady = row.apk_status === "found" || downloadInfo.public_download_url || downloadInfo.local_download_url;
    const buildHeadLabel = artifactReady ? "已完成" : (building ? "构建中" : "未构建");
    const progressWidth = artifactReady ? 100 : (building ? 55 : 0);
    const progressHtml = progressWidth > 0
      ? `<div class="current-progress" style="height:6px;background:#eef1f6;border-radius:3px;margin:10px 0"><span style="display:block;height:100%;width:${progressWidth}%;background:#1677ff;border-radius:3px"></span></div>`
      : "";
    body.innerHTML = `<div class="pm-drawer-tags">${versionNameTagHtml(row, null)}<span class="pm-tag pm-tag--muted">${esc(row.version_name || "")}</span><span class="pm-tag pm-tag--muted">${esc(envLabels[normalizedEnv(row)] || normalizedEnv(row))}</span><span class="pm-tag pm-tag--muted">${esc(row.channel_name || channelNameOf(channelIdOf(row)))}</span><span class="pm-tag pm-tag--muted">${esc(row.platform_label || row.platform || "")}</span></div>
    <div class="pm-drawer-section"><h3>当前构建</h3><div class="pm-drawer-build-head"><strong>${buildHeadLabel}</strong>${latestBuildHtml(row)}</div>
    ${progressHtml}</div>
    <div class="pm-drawer-section"><h3>产物完整性</h3><div class="pm-drawer-meta"><div><span>状态</span><b>${artifactReady ? "完整" : "不完整"}</b></div><div><span>发布</span><b>${row.active_bundle_id ? "已发布" : "未发布"}</b></div></div></div>
    <div class="pm-drawer-section"><h3>关联发布单</h3><div class="pm-drawer-meta"><div><span>Bundle</span><b>${row.active_bundle_id ? "活跃" : "无"}</b></div></div></div>`;
    const primary = cached.primary || {};
    const drawerPrimary = primary.api_action === "quick_build" && primary.version_id
      ? `<button class="pm-btn pm-btn--primary" type="button" data-quick-build="${esc(primary.version_id)}">${esc(primary.label || "触发构建")}</button>`
      : primary.href
        ? `<a class="pm-btn pm-btn--primary" href="${esc(primary.href)}">${esc(primary.label || "继续发版")}</a>`
        : `<a class="pm-btn pm-btn--primary" href="${releaseOrderDetailHref(row, releaseOrderByVersion().get(String(row.id || "")))}">继续发版</a>`;
    const journeyQs = new URLSearchParams({
      platform: String(row.platform || "android").toLowerCase(),
      version_id: String(row.id || ""),
    });
    const journeyHref = withReturnTo(`/admin/projects/${encodeURIComponent(projectId)}/environments/${encodeURIComponent(normalizedEnv(row))}/channels/${encodeURIComponent(channelIdOf(row) || "1001")}/build?${journeyQs}`);
    foot.innerHTML = `${drawerPrimary}
      <a class="pm-btn" href="${esc(journeyHref)}">构建流程</a>
      <button class="pm-btn" type="button" data-download-apk="${esc(row.id)}">查看产物</button>
      <a class="pm-btn" href="${scopeHref(`/admin/projects/${projectId}/build-history`, { env_key: normalizedEnv(row), channel_id: channelIdOf(row), platform: row.platform || "", version_id: row.id }, { scoped: "1" })}">构建历史</a>`;
  };

  const exportCsv = () => {
    const filterEnv = document.getElementById("versionEnv");
    const platformGate = activePlatform();
    const filtered = rows().filter((row) => {
      const rowChannel = channelIdOf(row);
      const envGate = lockEnvKey || filterEnv?.value || "";
      const channelGate = document.getElementById("versionChannel")?.value || "";
      const artifactGate = document.getElementById("versionArtifactStatus")?.value || "";
      const statusGate = document.getElementById("versionStatus")?.value || "";
      return (
        (!envGate || normalizedEnv(row) === envGate) &&
        (!channelGate || rowChannel === channelGate) &&
        (!platformGate || row.platform === platformGate) &&
        (!statusGate || row.version_status === statusGate) &&
        (!artifactGate || (artifactGate === "ready" ? row.apk_status === "found" : row.apk_status !== "found")) &&
        (!filterVersionName() || (row.version_name || "") === filterVersionName())
      );
    });
    const header = ["version_name", "version_code", "env", "channel", "platform", "status", "apk_status"];
    const lines = [header.join(",")].concat(
      filtered.map((r) => [
        r.version_name, r.version_code, normalizedEnv(r), channelIdOf(r), r.platform, r.version_status, r.apk_status,
      ].map((c) => `"${String(c || "").replace(/"/g, '""')}"`).join(",")),
    );
    const blob = new Blob([lines.join("\n")], { type: "text/csv;charset=utf-8" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `versions-${projectId}.csv`;
    a.click();
    URL.revokeObjectURL(a.href);
  };

  const openDownloadPicker = (candidates = []) => {
    const adl = window.ArtifactDownload;
    if (!adl) {
      toast("下载组件未加载，请刷新页面后重试", "error");
      return;
    }
    adl.openPicker({
      items: candidates,
      projectId,
      request: (url) => request(url),
      formatPickLabel: (row) => ({
        main: `VC ${row.version_code || "-"}`,
        sub: `${row.version_name || ""}${formatUpdatedAt(row) !== "—" ? ` · ${formatUpdatedAt(row)}` : ""}`,
      }),
      labels: downloadLabels(candidates[0] || {}),
    }).catch((error) => toast(error.message || "暂无可下载的产物", "error"));
  };

  const buildConfigHrefForRow = (row) => {
    const params = new URLSearchParams();
    params.set("from", "version-group");
    params.set("version_name", row.version_name || "");
    if (normalizedEnv(row)) params.set("env_key", normalizedEnv(row));
    if (row.platform) params.set("platform", row.platform);
    return `/admin/projects/${projectId}/versions/${encodeURIComponent(row.id || "")}/build-config?${params}`;
  };

  const resolveLocalRowActions = (row, group) => {
    const order = releaseOrderByVersion().get(String(row.id || ""));
    const orderStatus = order?.status || "";
    const artifactOk = row.apk_status === "found";
    const pipelineOk = pipelineReadyOf(row, group);
    const buildHistoryHref = scopeHref(
      `/admin/projects/${projectId}/build-history`,
      {
        env_key: normalizedEnv(row),
        channel_id: channelIdOf(row),
        platform: row.platform || "",
        version_id: row.id,
      },
      { scoped: "1" },
    );
    if (orderStatus === "building") {
      return {
        primary: { action: "view_build", label: "查看构建", href: releaseOrderDetailHref(row, order) },
        secondary: [{ action: "build_history", label: "构建日志", href: buildHistoryHref }],
      };
    }
    if (artifactOk || RELEASE_CONTINUE_STATUSES.has(orderStatus)) {
      return {
        primary: { action: "continue_release", label: "继续发版", href: releaseOrderDetailHref(row, order) },
        secondary: [{ action: "build_history", label: "构建产物", href: buildHistoryHref }],
      };
    }
    if (!pipelineOk) {
      return {
        primary: { action: "configure_pipeline", label: "配置管线", href: buildConfigHrefForRow(row) },
        secondary: [],
      };
    }
    if (isMinimalEnv(row)) {
      return {
        primary: { action: "trigger_build", label: "触发构建", api_action: "quick_build", version_id: row.id },
        secondary: [{ action: "build_history", label: "构建产物", href: buildHistoryHref }],
      };
    }
    return {
      primary: { action: "edit_plan", label: "填写计划", href: triggerBuildHref(row) },
      secondary: [{ action: "build_history", label: "构建产物", href: buildHistoryHref }],
    };
  };

  const rowActionsHtml = (row, group) => {
    const order = releaseOrderByVersion().get(String(row.id || ""));
    const orderStatus = order?.status || "";
    const vid = esc(row.id || "");
    const menuId = `vc-more-${vid}`;
    const canPublish = ["ready", "approved", "artifacts_ready"].includes(orderStatus);
    const canRollback = ["published", "verified", "verify_failed"].includes(orderStatus) || Boolean(row.active_bundle_id);
    const moreItems = [
      `<button type="button" class="version-action-link" data-release-action="edit" data-version-id="${vid}">发版编辑</button>`,
    ];
    if (canPublish) moreItems.push(`<button type="button" class="version-action-link" data-release-action="publish" data-version-id="${vid}">发布到线上</button>`);
    moreItems.push(`<button type="button" class="version-action-link" data-release-action="announce" data-version-id="${vid}">发布公告</button>`);
    if (canRollback) moreItems.push(`<button type="button" class="version-action-link" data-release-action="rollback" data-version-id="${vid}">回滚</button>`);
    moreItems.push(`<button type="button" class="version-action-link" data-release-action="server-pause" data-version-id="${vid}">服务器暂停</button>`);
    return `<div class="version-row-actions">
      <button type="button" class="version-btn release compact" data-edit-release="${vid}">发版编辑</button>
      <button type="button" class="version-btn build compact" data-quick-build="${vid}">构建</button>
      <div class="version-action-more-menu">
        <button type="button" class="version-action-more" data-toggle-vc-more="${menuId}" aria-expanded="false" aria-label="更多发版操作"><img src="/static/project_ui/svg/action_more.svg" alt=""></button>
        <div id="${menuId}" class="version-row-more-dropdown">${moreItems.join("")}</div>
      </div>
      <button type="button" class="version-btn neutral compact" data-open-vc-row="${vid}">详情</button>
    </div>`;
  };

  const loadDeliveryActions = async (versionIds = []) => {
    const ids = [...new Set((versionIds || []).map((id) => String(id || "").trim()).filter(Boolean))];
    await Promise.all(ids.map(async (vid) => {
      if (deliveryActionsByVersion().has(vid)) return;
      try {
        const data = await request(`/api/projects/${projectId}/versions/${encodeURIComponent(vid)}/delivery-actions`);
        deliveryActionsByVersion().set(vid, data.data || data);
      } catch (_error) {
        deliveryActionsByVersion().set(vid, null);
      }
    }));
  };



  const render = () => {
    const query = (document.getElementById("versionSearch")?.value || "").trim().toLowerCase();
    const filterEnv = document.getElementById("versionEnv");
    const filterChannel = document.getElementById("versionChannel");
    const filterStatus = document.getElementById("versionStatus");
    const artifactFilter = document.getElementById("versionArtifactStatus");
    const platformGate = activePlatform();
    const filtered = rows().filter((row) => {
      const rowChannel = channelIdOf(row);
      const envGate = lockEnvKey || filterEnv?.value || "";
      const channelGate = document.getElementById("versionChannel")?.value || "";
      const artifactGate = artifactFilter?.value || "";
      return (
        (!envGate || normalizedEnv(row) === envGate) &&
        (!channelGate || rowChannel === channelGate) &&
        (!platformGate || row.platform === platformGate) &&
        (!filterStatus?.value || row.version_status === filterStatus.value) &&
        (!artifactGate || (artifactGate === "ready" ? row.apk_status === "found" : row.apk_status !== "found")) &&
        (!filterVersionName() || (row.version_name || "") === filterVersionName()) &&
        (!query || JSON.stringify(row).toLowerCase().includes(query))
      );
    });
    const visibleGroups = versionGroups().filter((group) => {
      if (platformGate && group.platform && group.platform !== platformGate) return false;
      if (filterVersionName()) return group.version_name === filterVersionName();
      if (!query) return true;
      const name = (group.version_name || "").toLowerCase();
      if (name.includes(query)) return true;
      return filtered.some((row) => (row.version_name || "") === group.version_name);
    });
    const groupNames = visibleGroups.map((group) => group.version_name);
    const pages = Math.max(1, Math.ceil(visibleGroups.length / listPageSize));
    var listPage = Math.min(getListPage(), pages); setListPage(listPage);
    const pageGroups = visibleGroups.slice((listPage - 1) * listPageSize, listPage * listPageSize);
    const pagination = document.getElementById("versionPagination");
    if (pagination) {
      pagination.hidden = visibleGroups.length <= listPageSize;
      const countEl = pagination.querySelector("[data-version-count]");
      const pageText = pagination.querySelector("[data-version-page-text]");
      const prev = pagination.querySelector("[data-version-prev]");
      const next = pagination.querySelector("[data-version-next]");
      if (countEl) countEl.textContent = `共 ${visibleGroups.length} 个版本组，${filtered.length} 个 VersionCode`;
      if (pageText) pageText.textContent = `${listPage} / ${pages}`;
      if (prev) prev.disabled = listPage <= 1;
      if (next) next.disabled = listPage >= pages;
    }
    const groups = pageGroups.map((group) => {
      const children = filtered
        .filter((row) => (row.version_name || "") === group.version_name)
        .sort((a, b) => {
          const envCmp = normalizedEnv(a).localeCompare(normalizedEnv(b));
          if (envCmp) return envCmp;
          const channelCmp = channelIdOf(a).localeCompare(channelIdOf(b));
          if (channelCmp) return channelCmp;
          const platformCmp = String(a.platform || "").localeCompare(String(b.platform || ""));
          if (platformCmp) return platformCmp;
          return String(a.version_code || "").localeCompare(String(b.version_code || ""), undefined, { numeric: true });
        });
      return _groupRowHtml(group, children);
    });
    document.getElementById("versionGroups").innerHTML = groups.length
      ? groups.join("")
      : _emptyListHtml(platformGate, document.getElementById("versionChannel")?.value || "");
    document.querySelectorAll("[data-edit-group]").forEach((button) => {
      button.onclick = () => _openGroupDialog(button.dataset.editGroup);
    });
    document.querySelectorAll("[data-delete-group]").forEach((button) => {
      button.onclick = () => _deleteGroup(button.dataset.deleteGroup);
    });
    document.querySelectorAll("[data-add-vc]").forEach((button) => {
      button.onclick = () => _openVersionDialog(button.dataset.addVc);
    });
    document.querySelectorAll("[data-vgp-action]").forEach((button) => {
      button.onclick = () => {
        const action = button.getAttribute("data-vgp-action") || "";
        const vid = button.getAttribute("data-version-id") || "";
        const vname = button.getAttribute("data-version-name") || "";
        if (action === "add_vc") return _openVersionDialog(vname);
        if (action === "open_accept") return _openAcceptDialog(vid);
        if (action === "edit_release") {
          const row = rows().find((item) => String(item.id) === vid);
          const gname = button.getAttribute("data-group") || row?.version_name || "";
          const group = versionGroups().find((item) => item.version_name === gname);
          const children = rows().filter((item) => (item.version_name || "") === gname);
          const pipe = group ? _deriveGroupPipeline(group, children) : null;
          const opts = button.getAttribute("data-highlight") === "1" || (pipe && !pipe.prepareReady)
            ? {
                highlightFields: (pipe?.prepareBlockers || []).filter((b) => b.field).map((b) => b.field),
                blockers: pipe?.prepareBlockers || [],
              }
            : {};
          if (row && window.VersionReleaseEditor) window.VersionReleaseEditor.open(row, opts);
          else if (row) openVcDrawer(row);
        }
      };
    });
    document.querySelectorAll("[data-vgp-step]").forEach((button) => {
      button.onclick = () => {
        _enterPipelineStep(button.getAttribute("data-group") || "", button.getAttribute("data-vgp-step") || "");
      };
    });
    document.querySelectorAll("[data-toggle-vc-panel]").forEach((button) => {
      button.onclick = () => {
        const name = button.getAttribute("data-toggle-vc-panel") || "";
        if (!name) return;
        if (expandedVcGroups.has(name)) expandedVcGroups.delete(name);
        else expandedVcGroups.add(name);
        render();
      };
    });
    document.querySelectorAll("[data-toggle-pipeline]").forEach((button) => {
      button.onclick = () => {
        const name = button.getAttribute("data-toggle-pipeline") || "";
        if (!name) return;
        if (expandedPipelines.has(name)) expandedPipelines.delete(name);
        else expandedPipelines.add(name);
        render();
      };
    });
    document.querySelectorAll("[data-download-apk]").forEach((button) => {
      button.onclick = (event) => {
        event.preventDefault();
        event.stopPropagation();
        handleDownloadClick(button.getAttribute("data-download-apk") || "");
      };
    });
    document.querySelectorAll("[data-edit-release]").forEach((button) => {
      button.onclick = (event) => {
        event.preventDefault();
        event.stopPropagation();
        const vid = button.getAttribute("data-edit-release") || "";
        const row = rows().find((item) => String(item.id) === vid);
        if (row && window.VersionReleaseEditor) window.VersionReleaseEditor.open(row);
      };
    });
    document.querySelectorAll("[data-open-vc-row]").forEach((button) => {
      button.onclick = (event) => {
        event.preventDefault();
        event.stopPropagation();
        const vid = button.getAttribute("data-open-vc-row") || "";
        const row = rows().find((item) => String(item.id) === vid);
        if (row) openVcDrawer(row);
      };
    });
    document.querySelectorAll("[data-download-pick]").forEach((button) => {
      button.onclick = (event) => {
        event.preventDefault();
        event.stopPropagation();
        const groupName = button.getAttribute("data-download-pick") || "";
        const platformGate = activePlatform();
        const channelGate = document.getElementById("versionChannel")?.value || "";
        const picks = rows().filter((row) => {
          if ((row.version_name || "") !== groupName) return false;
          if (row.apk_status !== "found") return false;
          if (platformGate && row.platform !== platformGate) return false;
          if (channelGate && channelIdOf(row) !== channelGate) return false;
          return true;
        });
        openDownloadPicker(picks);
      };
    });
    document.querySelectorAll("[data-open-vc]").forEach((el) => {
      el.onclick = (event) => {
        if (event.target.closest("a, button, [data-download-apk], [data-download-pick], [data-toggle-vc-more], .version-row-more-dropdown")) return;
        const id = el.getAttribute("data-open-vc");
        const row = rows().find((item) => String(item.id || "") === String(id));
        if (row) openVcDrawer(row);
      };
    });
    updateBuildHistoryLink();
    updateBuildJourneyLink();
    updateScopeBanner();
  };



    return {
      bindList: bindList,
      downloadLabels: downloadLabels,
      handleDownloadClick: handleDownloadClick,
      platformIconOf: platformIconOf,
      formatUpdatedAt: formatUpdatedAt,
      versionStatusHtml: versionStatusHtml,
      artifactStatusHtml: artifactStatusHtml,
      latestBuildHtml: latestBuildHtml,
      versionNameTagHtml: versionNameTagHtml,
      closeVcDrawer: closeVcDrawer,
      openVcDrawer: openVcDrawer,
      exportCsv: exportCsv,
      openDownloadPicker: openDownloadPicker,
      buildConfigHrefForRow: buildConfigHrefForRow,
      resolveLocalRowActions: resolveLocalRowActions,
      rowActionsHtml: rowActionsHtml,
      loadDeliveryActions: loadDeliveryActions,
      render: render
    };
  }

  global.ProjectVersionsWorkspaceRows = { create: create };
})(window);
