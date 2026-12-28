/**
 * 版本工作台 — DOM 事件绑定与启动流程。
 */
(function (global) {
  "use strict";

  function create(ctx) {
    var root = ctx.root;
    var projectId = ctx.projectId;
    var canEdit = ctx.canEdit;
    var createVcAction = ctx.createVcAction;
    var urlParams = ctx.urlParams;
    var request = ctx.request;
    var toast = ctx.toast;
    var lockEnvKey = ctx.lockEnvKey;
    var lockDeliveryLine = ctx.lockDeliveryLine;
    var form = ctx.form;
    var groupForm = ctx.groupForm;
    var scopeApi = ctx.scopeApi;
    var versionIdsMatch = ctx.versionIdsMatch;

    var openGroupDialog = ctx.openGroupDialog;
    var openVersionDialog = ctx.openVersionDialog;
    var closeGroupDialog = ctx.closeGroupDialog;
    var closeVersionDialog = ctx.closeVersionDialog;
    var closeVcDrawer = ctx.closeVcDrawer;
    var exportCsv = ctx.exportCsv;
    var render = ctx.render;
    var load = ctx.load;
    var handleDownloadClick = ctx.handleDownloadClick;
    var openDownloadPicker = ctx.openDownloadPicker;
    var openVcDrawer = ctx.openVcDrawer;
    var channelIdOf = ctx.channelIdOf;
    var activePlatform = ctx.activePlatform;
    var applyLineSelection = ctx.applyLineSelection;
    var syncScopeUrl = ctx.syncScopeUrl;
    var applyEnvScopedUi = ctx.applyEnvScopedUi;
    var buildVersionFormPayload = ctx.buildVersionFormPayload;
    var contextOptionsUrl = ctx.contextOptionsUrl;
    var applyContextOptions = ctx.applyContextOptions;
    var isGroupEditMode = ctx.isGroupEditMode;
    var scopedPayload = ctx.scopedPayload;
    var closeAcceptDialog = ctx.closeAcceptDialog;
    var submitAcceptance = ctx.submitAcceptance;
    var releaseOrderDetailHref = ctx.releaseOrderDetailHref;
    var startReleaseHref = ctx.startReleaseHref;
    var getRows = ctx.getRows;
    var getReleaseOrderByVersion = ctx.getReleaseOrderByVersion;
    var getDeliveryActionsByVersion = ctx.getDeliveryActionsByVersion;
    var getListPage = ctx.getListPage;
    var setListPage = ctx.setListPage;
    var getSelectedChannelId = ctx.getSelectedChannelId;
    var setSelectedChannelId = ctx.setSelectedChannelId;
    var getSuppressChannelChange = ctx.getSuppressChannelChange;
    var getMatrixExpanded = ctx.getMatrixExpanded;
    var setMatrixExpanded = ctx.setMatrixExpanded;

    function rows() { return getRows(); }
    function releaseOrderByVersion() { return getReleaseOrderByVersion(); }
    function deliveryActionsByVersion() { return getDeliveryActionsByVersion(); }

    function bind() {
    document.getElementById("btnCreateVersionGroup")?.addEventListener("click", () => openGroupDialog());
    document.getElementById("btnCreateVersionCode")?.addEventListener("click", () => openVersionDialog());
    document.getElementById("btnExportVersions")?.addEventListener("click", exportCsv);
    document.getElementById("btnResetVersionFilters")?.addEventListener("click", () => {
      const search = document.getElementById("versionSearch");
      if (search) search.value = "";
      ["versionChannel", "versionStatus", "versionArtifactStatus"].forEach((id) => {
        const el = document.getElementById(id);
        if (el && id !== "versionChannel") el.value = "";
      });
      setListPage(1);
      render();
    });
    document.getElementById("versionPagination")?.addEventListener("click", (event) => {
      if (event.target.closest("[data-version-prev]")) {
        setListPage(Math.max(1, getListPage() - 1));
        render();
      }
      if (event.target.closest("[data-version-next]")) {
        setListPage(getListPage() + 1);
        render();
      }
    });
    document.querySelectorAll("[data-vc-drawer-close]").forEach((el) => el.addEventListener("click", closeVcDrawer));
    document.addEventListener("pm-shell-search", (event) => {
      const search = document.getElementById("versionSearch");
      if (search) {
        search.value = event.detail?.query || "";
        setListPage(1);
        render();
      }
    });
    document.getElementById("btnCloseVersionGroupDialog").onclick = closeGroupDialog;
    document.getElementById("btnCancelVersionGroupDialog").onclick = closeGroupDialog;
    document.getElementById("btnCloseVersionDialog").onclick = closeVersionDialog;
    document.getElementById("btnCancelVersionDialog").onclick = closeVersionDialog;
    document.getElementById("btnRefreshVersions").onclick = () => {
      root.dispatchEvent(new CustomEvent("vw-matrix-refresh"));
      load().catch((error) => toast(error.message, "error"));
    };

    groupForm.addEventListener("submit", async (event) => {
      event.preventDefault();
      if (!canEdit) return;
      const payload = {
        version_name: groupForm.version_name.value.trim(),
        version_mode: groupForm.version_mode.value,
        status: groupForm.status.value,
        notes: groupForm.notes.value.trim(),
        recommended: groupForm.recommended.checked,
      };
      try {
        if (isGroupEditMode()) {
          await request(`/admin/projects/${projectId}/version-groups/update`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(scopedPayload(payload)),
          });
          toast("版本组已更新");
        } else {
          await request(`/admin/projects/${projectId}/version-groups/create`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(scopedPayload(payload)),
          });
          toast("版本组已创建");
        }
        closeGroupDialog();
        await load();
      } catch (error) {
        toast(error.message, "error");
      }
    });

    document.getElementById("versionNameSelect")?.addEventListener("change", (event) => {
      if (event.target.value === "__new__") {
        closeVersionDialog();
        openGroupDialog();
      }
    });

    document.getElementById("versionFormEnv")?.addEventListener("change", async (event) => {
      if (lockEnvKey) return;
      try {
        const context = await request(contextOptionsUrl(event.target.value));
        applyContextOptions(context, {
          env: event.target.value,
          channelSelect: document.getElementById("versionFormChannel"),
          platformSelect: document.getElementById("versionFormPlatform"),
        });
      } catch (error) {
        toast(error.message, "error");
      }
    });

    const showJourneyHint = () => {
      const hint = urlParams.get("hint") || "";
      if (!hint) return;
      const panel = document.querySelector(".version-panel");
      if (!panel || document.getElementById("versionJourneyHint")) return;
      const banner = document.createElement("div");
      banner.id = "versionJourneyHint";
      banner.className = "version-hint-banner";
      const error = urlParams.get("error");
      if (hint === "pick_env") {
        banner.textContent = "请先在「环境配置」中选择要操作的交付环境，再进入版本与管线。";
      } else if (hint === "use_versions_hub") {
        banner.textContent = "下载与产物管理已并入版本与管线。请在本环境筛选 VersionCode，使用行内「下载」或顶部「构建与产物」。";
      } else if (hint === "pick_vc") {
        banner.textContent = error
          ? `无法继续：${error}。请先配置版本组管线，再使用行内「触发构建」或「继续发版」。`
          : "请在本页选择 VersionCode，使用行内「触发构建」或「继续发版」。";
      } else {
        return;
      }
      panel.insertBefore(banner, panel.firstChild);
    };

    document.getElementById("vgpAcceptClose")?.addEventListener("click", closeAcceptDialog);
    document.getElementById("vgpAcceptPass")?.addEventListener("click", () => submitAcceptance("passed"));
    document.getElementById("vgpAcceptFail")?.addEventListener("click", () => submitAcceptance("failed"));
    document.getElementById("vgpAcceptMask")?.addEventListener("click", (event) => {
      if (event.target === event.currentTarget) closeAcceptDialog();
    });

    const syncMatrixCollapse = () => {
      const section = document.getElementById("vwMatrixSection");
      const toggle = document.getElementById("vwMatrixToggle");
      if (!section || !toggle) return;
      section.classList.toggle("is-collapsed", !getMatrixExpanded());
      toggle.setAttribute("aria-expanded", getMatrixExpanded() ? "true" : "false");
    };
    document.getElementById("vwMatrixToggle")?.addEventListener("click", () => {
      setMatrixExpanded(!getMatrixExpanded());
      syncMatrixCollapse();
    });
    syncMatrixCollapse();

    applyEnvScopedUi();
    showJourneyHint();

    ["versionSearch", "versionStatus", "versionArtifactStatus"].forEach((id) => {
      const node = document.getElementById(id);
      if (!node) return;
      if (id === "versionSearch") {
        node.addEventListener("input", () => { setListPage(1); render(); });
        return;
      }
      node.addEventListener("change", () => { setListPage(1); render(); });
    });

    const envFilter = document.getElementById("versionEnv");
    if (envFilter) {
      if (lockEnvKey) envFilter.value = lockEnvKey;
      envFilter.addEventListener("change", () => {
        const env = envFilter.value || "development";
        location.href = `/admin/projects/${encodeURIComponent(projectId)}/versions?env_key=${encodeURIComponent(env)}`;
      });
    }

    document.getElementById("versionChannel")?.addEventListener("change", () => {
      if (lockDeliveryLine || getSuppressChannelChange()) return;
      setSelectedChannelId(document.getElementById("versionChannel")?.value || "");
      setListPage(1);
      syncScopeUrl();
      render();
    });

    root.addEventListener("vw-select-line", async (event) => {
      const detail = event.detail || {};
      applyLineSelection({
        channel_id: detail.channel_id || "",
        platform: detail.platform || "",
      });
      setListPage(1);
      syncScopeUrl();
      try {
        await load();
      } catch (error) {
        toast(error.message, "error");
      }
    });

    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      if (!canEdit) return;
      const versionNameSelect = document.getElementById("versionNameSelect");
      if (versionNameSelect?.value === "__new__") {
        toast("请先创建版本组", "error");
        return;
      }
      try {
        const payload = buildVersionFormPayload();
        const result = await request(`/admin/projects/${projectId}/versions/create`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
        const created = Number(result.created_count || 0) || (result.version ? 1 : 0);
        const skipped = Number(result.skipped_count || 0);
        if (created > 1) {
          toast(skipped ? `已为 ${created} 个渠道创建，${skipped} 个渠道已存在已跳过` : `已为 ${created} 个渠道创建 VersionCode`);
        } else {
          toast("VersionCode 已创建");
        }
        closeVersionDialog();
        await load();
        const createdVersion = result.version || (result.versions && result.versions[0]) || rows().find((r) => String(r.version_code) === String(payload.version_code));
        const target = createdVersion || rows().find((r) => String(r.id) === String(result.version_id || ""));
        if (target && window.VersionReleaseEditor) {
          window.VersionReleaseEditor.open({ ...target, release_order_id: releaseOrderByVersion().get(String(target.id))?.release_order_id });
        }
      } catch (error) {
        toast(error.message, "error");
      }
    });

    window.__versionToast = toast;
    window.__versionReload = load;

    load()
      .then(async () => {
        if (createVcAction && canEdit) {
          await openVersionDialog();
          urlParams.delete("action");
          const qs = urlParams.toString();
          history.replaceState({}, "", qs ? `${location.pathname}?${qs}` : location.pathname);
        }
        const editReleaseId = urlParams.get("version_id");
        if (urlParams.get("action") === "edit_release" && editReleaseId) {
          const row = rows().find((item) => versionIdsMatch(item.id, editReleaseId));
          if (row && window.VersionReleaseEditor) {
            window.VersionReleaseEditor.open(row);
            urlParams.delete("action");
            const qs = urlParams.toString();
            history.replaceState({}, "", qs ? `${location.pathname}?${qs}` : location.pathname);
          }
        }
        if (urlParams.get("action") === "open_build" || urlParams.get("action") === "focus_build") {
          const buildId = urlParams.get("version_id") || "";
          const row = buildId
            ? rows().find((item) => versionIdsMatch(item.id, buildId))
            : rows()[0];
          if (row) {
            const card = root.querySelector(`.vgp-card[data-group="${CSS.escape(String(row.version_name || ""))}"]`)
              || root.querySelector(".vgp-card");
            if (card) {
              card.scrollIntoView({ behavior: "smooth", block: "center" });
              card.classList.add("is-focus-build");
              const buildNode = card.querySelector('[data-step="build"], .vgp-step[data-id="build"]');
              if (buildNode) buildNode.classList.add("is-pulse");
            }
            toast("已定位到打包节点；需要进度详情时再点「进入打包流程」", "info");
          }
          urlParams.delete("action");
          const qs = urlParams.toString();
          history.replaceState({}, "", qs ? `${location.pathname}?${qs}` : location.pathname);
        }
        const drawerId = urlParams.get("vc_drawer");
        if (drawerId) {
          const row = rows().find((item) => versionIdsMatch(item.id, drawerId));
          if (row) openVcDrawer(row);
        }
        const downloadVc = urlParams.get("download_vc");
        if (downloadVc) {
          await handleDownloadClick(downloadVc);
          urlParams.delete("download_vc");
          const qs = urlParams.toString();
          history.replaceState(null, "", `${location.pathname}${qs ? `?${qs}` : ""}`);
        }
      })
      .catch((error) => toast(error.message, "error"));

    root.addEventListener("click", (event) => {
      const releaseBtn = event.target.closest("[data-release-action]");
      if (releaseBtn) {
        event.preventDefault();
        event.stopPropagation();
        document.querySelectorAll(".version-row-more-dropdown.open").forEach((node) => node.classList.remove("open"));
        const vid = releaseBtn.getAttribute("data-version-id") || "";
        const action = releaseBtn.getAttribute("data-release-action") || "";
        const row = rows().find((item) => String(item.id) === vid);
        if (!row || !window.VersionReleaseEditor) return;
        const apiAction = action === "server-pause" ? "server-maintenance" : action;
        if (action === "edit") {
          window.VersionReleaseEditor.open(row);
          return;
        }
        window.VersionReleaseEditor.runRowAction(row, apiAction, { tab: action === "announce" ? "announce" : "" }).catch((error) => toast(error.message || "操作失败", "error"));
        return;
      }
      const moreBtn = event.target.closest("[data-toggle-vc-more]");
      if (moreBtn) {
        event.preventDefault();
        event.stopPropagation();
        const menuId = moreBtn.getAttribute("data-toggle-vc-more") || "";
        const menu = menuId ? document.getElementById(menuId) : null;
        const willOpen = !menu?.classList.contains("open");
        document.querySelectorAll(".version-row-more-dropdown.open").forEach((node) => node.classList.remove("open"));
        document.querySelectorAll("[data-toggle-vc-more]").forEach((node) => node.setAttribute("aria-expanded", "false"));
        if (willOpen && menu) {
          menu.classList.add("open");
          moreBtn.setAttribute("aria-expanded", "true");
        }
        return;
      }
      if (!event.target.closest(".version-action-more-menu")) {
        document.querySelectorAll(".version-row-more-dropdown.open").forEach((node) => node.classList.remove("open"));
        document.querySelectorAll("[data-toggle-vc-more]").forEach((node) => node.setAttribute("aria-expanded", "false"));
      }
    });
    root.addEventListener("click", (event) => {
      const btn = event.target.closest("[data-download-apk]");
      if (!btn) return;
      event.preventDefault();
      event.stopPropagation();
      handleDownloadClick(btn.getAttribute("data-download-apk") || "");
    });
    root.addEventListener("click", (event) => {
      const pickBtn = event.target.closest("[data-download-pick]");
      if (!pickBtn) return;
      event.preventDefault();
      event.stopPropagation();
      const groupName = pickBtn.getAttribute("data-download-pick") || "";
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
    });
    if (scopeApi.bindQuickBuild) {
      scopeApi.bindQuickBuild(root, {
        projectId,
        request,
        onSuccess: (order, versionId) => {
          toast(order.status === "building" ? "构建已触发" : order.status === "artifacts_ready" ? "产物已就绪，可继续发版" : "操作已提交");
          deliveryActionsByVersion().delete(String(versionId || order.version_id || ""));
          if (order.release_order_id) {
            const row = rows().find((item) => String(item.id || "") === String(versionId || order.version_id || ""));
            location.href = releaseOrderDetailHref(row || { id: order.version_id, env_key: order.env_key, channel_id: order.channel_id, platform: order.platform }, order);
            return;
          }
          load().catch((error) => toast(error.message, "error"));
        },
        onError: (error, versionId) => {
          toast(error.message || "操作失败", "error");
          if (/发布计划/.test(error.message || "")) {
            const row = rows().find((item) => String(item.id || "") === String(versionId || ""));
            if (row) location.href = startReleaseHref(row);
          }
        },
      });
    }

    }

    return { bind: bind };
  }

  global.ProjectVersionsWorkspaceEvents = { create: create };
})(window);
