/**
 * 版本工作台 — 管线推导与版本组列表 HTML。
 * 由 project_versions_workspace.js 注入依赖。
 */
(function (global) {
  "use strict";

  function create(ctx) {
    var projectId = ctx.projectId;
    var canEdit = !!ctx.canEdit;
    var esc = ctx.esc;
    var envKey = ctx.envKey || "";
    var withReturnTo = ctx.withReturnTo;
    var scopeHref = ctx.scopeHref;
    var channelFilterValue = ctx.channelFilterValue;
    var channelIdOf = ctx.channelIdOf;
    var channelNameOf = ctx.channelNameOf;
    var platformLabelOf = ctx.platformLabelOf;
    var normalizedEnv = ctx.normalizedEnv;
    var activeEnvKey = ctx.activeEnvKey;
    var activePlatform = ctx.activePlatform;
    var lockEnvKey = ctx.lockEnvKey || "";
    var envScoped = !!ctx.envScoped;
    var statusLabels = ctx.statusLabels || {};
    var pipelineReadyOf = ctx.pipelineReadyOf;
    var isBuildInProgress = ctx.isBuildInProgress;
    var getReleaseOrderByVersion = ctx.getReleaseOrderByVersion || function () { return new Map(); };
    var expandedPipelines = ctx.expandedPipelines;
    var expandedVcGroups = ctx.expandedVcGroups;
    var versionStatusHtml = ctx.versionStatusHtml;
    var artifactStatusHtml = ctx.artifactStatusHtml;
    var latestBuildHtml = ctx.latestBuildHtml;
    var getRows = ctx.getRows || function () { return []; };
    var getVersionGroups = ctx.getVersionGroups || function () { return []; };
    var toast = ctx.toast || function () {};
    var request = ctx.request;
    var getRender = ctx.getRender || function () { return function () {}; };
    var openVersionDialog = ctx.openVersionDialog || function () {};
    var openVcDrawer = ctx.openVcDrawer || function () {};

    function rows() { return getRows(); }
    function versionGroups() { return getVersionGroups(); }
    function render() { return getRender()(); }

    function releaseOrderByVersion() {
      return getReleaseOrderByVersion();
    }

      const pickPrimaryVc = (children) => {
        if (!children.length) return null;
        const ranked = [...children].sort((a, b) => {
          const score = (row) => {
            let n = 0;
            if (row.active_bundle_id) n += 40;
            if (row.apk_status === "found") n += 20;
            if (isBuildInProgress(row)) n += 15;
            return n;
          };
          const diff = score(b) - score(a);
          if (diff) return diff;
          return String(b.updated_at || "").localeCompare(String(a.updated_at || ""));
        });
        return ranked[0];
      };

      const groupBuildConfigHref = (group, children, options = {}) => {
        const params = new URLSearchParams();
        params.set("from", options.highlightGate ? "prepare-gate" : "version-group");
        params.set("version_name", group.version_name || "");
        if (group.env_key) params.set("env_key", group.env_key);
        if (group.platform) params.set("platform", group.platform);
        if (options.highlightGate) {
          const readiness = group.pipeline_readiness || {};
          const checks = readiness.checks || {};
          const fields = [];
          if (checks.jenkins_instance === false || !String(group.jenkins_instance_id || readiness.jenkins_instance_id || "").trim()) {
            fields.push("jenkins_instance_id");
          }
          if (checks.jenkins_job === false || !String(group.jenkins_job_id || readiness.jenkins_job_id || "").trim()) {
            fields.push("jenkins_job_id");
          }
          if (
            checks.pipeline === false
            || (Array.isArray(readiness.missing_pipeline_steps) && readiness.missing_pipeline_steps.length)
          ) {
            fields.push("config_export_enabled", "resource_build_enabled", "hot_release_enabled", "apk_build_enabled");
          }
          // 打包实操常用必填：空着一并标红，避免进来后不知道改哪里
          ["git_branch", "unity_version", "app_name", "unity_project_path", "output_base_dir"].forEach((name) => fields.push(name));
          params.set("highlight", [...new Set(fields)].join(","));
          params.set("section", "jenkins");
          params.set(
            "focus_reason",
            readiness.blocker_hint
              || (Array.isArray(readiness.missing) && readiness.missing.length
                ? `待完善：${readiness.missing.join("、")}`
                : "请补全红色高亮的必填项并保存配置，准备通过后才会点亮「打包」。"),
          );
        }
        const anchorId = children[0]?.id || group.anchor_version_id || "";
        return anchorId
          ? `/admin/projects/${projectId}/versions/${encodeURIComponent(anchorId)}/build-config?${params}`
          : `/admin/projects/${projectId}/version-groups/build-config?${params}`;
      };

      const acceptanceOf = (row) => {
        const raw = row?.client_acceptance;
        if (!raw || typeof raw !== "object") return { status: "pending" };
        const status = String(raw.status || "pending").toLowerCase();
        return { status: ["passed", "failed", "pending"].includes(status) ? status : "pending", ...raw };
      };

      const planFieldLabels = {
        owner: "负责人",
        reason: "发布原因",
        release_window: "发布窗口",
        release_description: "对内说明",
        validation_plan: "验证计划",
        rollback_plan: "回滚计划",
      };

      const collectPrepareBlockers = (group, primary, order) => {
        const readiness = group?.pipeline_readiness || primary?.pipeline_readiness || {};
        const blockers = [];
        const missing = Array.isArray(readiness.missing) ? readiness.missing.filter(Boolean) : [];
        missing.forEach((item) => blockers.push({ kind: "pipeline", label: String(item), field: "" }));
        if (!Boolean(group?.pipeline_ready || readiness.ready || (primary && pipelineReadyOf(primary, group)))) {
          if (!missing.length) blockers.push({ kind: "pipeline", label: "管线未配置完整", field: "" });
        }
        if (readiness.can_trigger_build === false && readiness.checks && readiness.checks.build_node === false) {
          if (!blockers.some((b) => String(b.label).includes("构建节点"))) {
            blockers.push({ kind: "jenkins", label: "构建节点离线，无法触发打包", field: "" });
          }
        }
        if (!primary) {
          blockers.push({ kind: "vc", label: "当前交付线缺少 VersionCode", field: "" });
        }
        const payload = order?.payload || {};
        const planVals = {
          owner: String(payload.owner || order?.created_by || "").trim(),
          reason: String(order?.reason || payload.reason || "").trim(),
          release_window: String(payload.release_window || "").trim(),
          release_description: String(payload.release_description || "").trim(),
        };
        const env = String(primary?.env_key || group?.env_key || activeEnvKey() || "development");
        const required = ["owner", "reason"];
        if (["staging", "production", "canary"].includes(env)) required.push("release_window", "release_description");
        required.forEach((field) => {
          if (!planVals[field]) {
            blockers.push({ kind: "plan", label: `${planFieldLabels[field] || field}未填写`, field });
          }
        });
        return blockers;
      };

      const buildJourneyHref = (group, primary) => {
        const env = group.env_key || activeEnvKey() || envKey || "development";
        const channel = channelFilterValue() || (primary ? channelIdOf(primary) : "") || "1001";
        const platform = group.platform || activePlatform() || (primary?.platform || "android");
        const qs = new URLSearchParams({ platform, detail: "1" });
        if (primary?.id) qs.set("version_id", primary.id);
        return withReturnTo(`/admin/projects/${encodeURIComponent(projectId)}/environments/${encodeURIComponent(env)}/channels/${encodeURIComponent(channel)}/build?${qs}`);
      };

      const deriveGroupPipeline = (group, children) => {
        const channelGate = channelFilterValue();
        const scoped = channelGate ? children.filter((row) => channelIdOf(row) === channelGate) : children;
        const primary = pickPrimaryVc(scoped);
        const readiness = group?.pipeline_readiness || {};
        const pipelineOk = Boolean(group.pipeline_ready) || (primary ? pipelineReadyOf(primary, group) : false);
        const canTriggerBuild = readiness.can_trigger_build !== undefined
          ? Boolean(readiness.can_trigger_build)
          : (Boolean(group.can_trigger_build) || pipelineOk);
        const hasVc = scoped.length > 0;
        const order = primary ? releaseOrderByVersion().get(String(primary.id || "")) : null;
        const orderStatus = String(order?.status || "");
        const building = primary ? isBuildInProgress(primary) : false;
        const artifactOk = Boolean(primary && primary.apk_status === "found") || orderStatus === "artifacts_ready";
        const buildFailed = Boolean(
          primary && !building && !artifactOk && (orderStatus === "failed" || orderStatus === "build_failed" || primary.version_status === "disabled"),
        );
        const published = Boolean(primary?.active_bundle_id) || ["published", "verified"].includes(orderStatus);
        const accept = acceptanceOf(primary);
        const accepted = published || accept.status === "passed";
        const acceptFailed = !published && accept.status === "failed";
        const prepareBlockers = collectPrepareBlockers(group, primary, order);
        const prepareReady = prepareBlockers.length === 0 && canTriggerBuild && hasVc && pipelineOk;
        const prepareStatus = prepareReady ? "success" : "failed";
        const buildComplete = Boolean(published || artifactOk);
        let buildStatus = "pending";
        if (building) buildStatus = "running";
        else if (buildFailed) buildStatus = "failed";
        else if (buildComplete) buildStatus = "success";
        else if (prepareReady) buildStatus = "current";
        let verifyStatus = "pending";
        if (accepted) verifyStatus = "success";
        else if (acceptFailed) verifyStatus = "failed";
        else if (buildStatus === "success") verifyStatus = "current";
        let releaseStatus = "pending";
        if (published) releaseStatus = "success";
        else if (verifyStatus === "success") releaseStatus = "current";
        const prepareDesc = prepareReady
          ? "准备完成，可进入打包"
          : (prepareBlockers.slice(0, 2).map((b) => b.label).join("；") || "请完善管线、Jenkins 与发版必填项");
        const steps = [
          {
            id: "prepare",
            label: "准备",
            status: prepareStatus,
            desc: prepareDesc,
            blockers: prepareBlockers,
          },
          {
            id: "build",
            label: "打包",
            status: buildStatus,
            desc: building
              ? "Jenkins 构建中，需完整跑完准备阶段启用的步骤"
              : (buildFailed
                ? "打包未完整成功，请修复后重试"
                : (buildComplete ? "产物已就绪，可进入验收" : "触发并完成完整打包流程")),
          },
          {
            id: "verify",
            label: "验收",
            status: verifyStatus,
            desc: accepted
              ? "已通过验收"
              : (acceptFailed ? "验收未通过，请修复后重验" : (buildComplete ? "基于完整产物进行测试并标记结果" : "等待完整打包产物")),
          },
          {
            id: "release",
            label: "上线",
            status: releaseStatus,
            desc: published ? "已发布到线上" : (verifyStatus === "success" ? "填写上线信息并发布" : "验收通过后可上线"),
          },
        ];
        // 上一步未完成则锁定；已有进度的节点仍可回看。
        const openIndex = steps.findIndex((step) => step.status !== "success");
        const currentIndex = openIndex < 0 ? steps.length - 1 : openIndex;
        steps.forEach((step, index) => {
          if (index === 0) {
            step.locked = false;
            return;
          }
          const prevOk = steps[index - 1].status === "success";
          step.locked = !prevOk && step.status === "pending";
        });
        const current = steps[currentIndex] || steps[steps.length - 1];
        return {
          steps,
          current,
          primary,
          scoped,
          pipelineOk,
          canTriggerBuild,
          prepareReady,
          prepareBlockers,
          hasVc,
          building,
          artifactOk,
          buildFailed,
          published,
          accepted,
          acceptFailed,
          order,
        };
      };

      const groupPrimaryAction = (group, children, pipe) => {
        const { current, primary, pipelineOk, hasVc, building, buildFailed, published, accepted, prepareBlockers } = pipe;
        if (current.id === "prepare") {
          const needPipeline = !pipelineOk || prepareBlockers.some((b) => b.kind === "pipeline" || b.kind === "jenkins");
          if (needPipeline) {
            return {
              label: canEdit ? "去修正配置" : "查看管线",
              href: groupBuildConfigHref(group, children, { highlightGate: true }),
              warn: true,
            };
          }
          if (!hasVc) return { label: "添加 VersionCode", action: "add_vc", version_name: group.version_name };
          return { label: "修正发版信息", action: "edit_release", version_id: primary.id, highlight: true, warn: true };
        }
        if (current.id === "build") {
          if (building && primary) return { label: "查看打包进度", href: buildJourneyHref(group, primary) };
          if (buildFailed && primary) return { label: "进入打包流程", href: buildJourneyHref(group, primary), warn: true };
          if (primary) return { label: "进入打包流程", href: buildJourneyHref(group, primary) };
          return { label: "添加 VersionCode", action: "add_vc", version_name: group.version_name };
        }
        if (current.id === "verify") {
          if (primary) return { label: accepted ? "查看验收" : "产物验收", action: "open_accept", version_id: primary.id };
          return { label: "添加 VersionCode", action: "add_vc", version_name: group.version_name };
        }
        if (published && primary) return { label: "查看上线信息", action: "edit_release", version_id: primary.id };
        if (primary) return { label: "填写上线信息", action: "edit_release", version_id: primary.id };
        return { label: "添加 VersionCode", action: "add_vc", version_name: group.version_name };
      };

      const openAcceptDialog = (versionId) => {
        const row = rows().find((item) => String(item.id) === String(versionId));
        const mask = document.getElementById("vgpAcceptMask");
        const body = document.getElementById("vgpAcceptBody");
        if (!row || !mask || !body) return toast("请先选择 VersionCode", "error");
        const env = normalizedEnv(row);
        const historyHref = scopeHref(`/admin/projects/${projectId}/build-history`, {
          env_key: env,
          channel_id: channelIdOf(row),
          platform: row.platform || "",
          version_id: row.id,
        }, { scoped: "1" });
        const accept = acceptanceOf(row);
        const artifactOk = row.apk_status === "found";
        body.innerHTML = `<div class="vgp-vc-row">
            <div class="vgp-vc-main">
              <strong>${esc(row.version_name || "")} / VC ${esc(row.version_code || "-")}</strong>
              ${versionStatusHtml(row)}
              ${artifactStatusHtml(row)}
              ${latestBuildHtml(row)}
            </div>
          </div>
          <p>当前验收状态：<strong>${esc({ pending: "待验收", passed: "已通过", failed: "未通过" }[accept.status] || accept.status)}</strong>${accept.updated_at ? ` · ${esc(String(accept.updated_at).replace("T", " ").slice(0, 19))}` : ""}</p>
          <div class="vgp-accept-actions" style="justify-content:flex-start">
            <a class="vgp-link" href="${esc(historyHref)}">打开构建与产物</a>
            <a class="vgp-link" href="${esc(buildJourneyHref({ env_key: env, platform: row.platform }, row))}">打包流程</a>
            ${artifactOk ? `<button type="button" class="vgp-link" data-download-apk="${esc(row.id)}">下载产物</button>` : '<span class="vgp-hint">暂无产物可下载</span>'}
          </div>`;
        mask.hidden = false;
        mask.dataset.versionId = String(row.id || "");
        document.getElementById("vgpAcceptPass").disabled = !canEdit || (!artifactOk && !row.active_bundle_id);
        document.getElementById("vgpAcceptFail").disabled = !canEdit;
      };

      const closeAcceptDialog = () => {
        const mask = document.getElementById("vgpAcceptMask");
        if (mask) {
          mask.hidden = true;
          delete mask.dataset.versionId;
        }
      };

      const submitAcceptance = async (status) => {
        const mask = document.getElementById("vgpAcceptMask");
        const vid = mask?.dataset.versionId || "";
        if (!vid) return;
        try {
          const data = await request(`/api/projects/${encodeURIComponent(projectId)}/versions/${encodeURIComponent(vid)}/client-acceptance`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ status }),
          });
          if (data?.ok === false) throw new Error(data.error || "验收提交失败");
          const row = rows().find((item) => String(item.id) === String(vid));
          if (row) row.client_acceptance = data?.data?.client_acceptance || { status };
          toast(status === "passed" ? "已标记验收通过" : status === "failed" ? "已标记验收不通过" : "已更新验收状态");
          closeAcceptDialog();
          render();
        } catch (error) {
          toast(error.message || "验收提交失败", "error");
        }
      };

      const enterPipelineStep = (groupName, stepId) => {
        const group = versionGroups().find((item) => item.version_name === groupName);
        if (!group) return;
        const platformGate = activePlatform();
        const children = rows().filter((row) => {
          if ((row.version_name || "") !== groupName) return false;
          if (platformGate && row.platform !== platformGate) return false;
          const channelGate = channelFilterValue();
          if (channelGate && channelIdOf(row) !== channelGate) return false;
          const envGate = lockEnvKey || document.getElementById("versionEnv")?.value || "";
          if (envGate && normalizedEnv(row) !== envGate) return false;
          return true;
        });
        const pipe = deriveGroupPipeline(group, children);
        const step = pipe.steps.find((item) => item.id === stepId);
        if (!step) return;
        if (step.locked) {
          toast("请先完成上一步，再进入该流程", "error");
          return;
        }
        if (stepId === "prepare") {
          const needPipelineFix = !pipe.pipelineOk || pipe.prepareBlockers.some((b) => b.kind === "pipeline" || b.kind === "jenkins");
          if (needPipelineFix) {
            if (pipe.prepareBlockers.length) {
              toast(`准备未就绪：${pipe.prepareBlockers.slice(0, 3).map((b) => b.label).join("；")}`, "error");
            }
            location.href = groupBuildConfigHref(group, children, { highlightGate: true });
            return;
          }
          if (!pipe.primary) return openVersionDialog(groupName);
          if (window.VersionReleaseEditor) {
            window.VersionReleaseEditor.open(pipe.primary, {
              highlightFields: pipe.prepareBlockers.filter((b) => b.field).map((b) => b.field),
              blockers: pipe.prepareBlockers,
            });
          } else openVcDrawer(pipe.primary);
          return;
        }
        if (stepId === "build") {
          if (pipe.prepareReady === false) {
            toast("请先完成准备节点全部校验，再进入打包", "error");
            return;
          }
          if (!pipe.primary) return openVersionDialog(groupName);
          location.href = buildJourneyHref(group, pipe.primary);
          return;
        }
        if (stepId === "verify") {
          if (pipe.steps.find((s) => s.id === "build")?.status !== "success") {
            toast("请先完成完整打包并产出可测产物，再进入验收", "error");
            return;
          }
          if (!pipe.primary) return openVersionDialog(groupName);
          openAcceptDialog(pipe.primary.id);
          return;
        }
        if (stepId === "release") {
          if (!pipe.primary) return openVersionDialog(groupName);
          if (pipe.steps.find((s) => s.id === "verify")?.status !== "success") {
            toast("请先完成验收，再进入上线", "error");
            return;
          }
          if (window.VersionReleaseEditor) window.VersionReleaseEditor.open(pipe.primary);
          else openVcDrawer(pipe.primary);
        }
      };

      const groupRowHtml = (group, children) => {
        const groupName = group.version_name;
        const pipe = deriveGroupPipeline(group, children);
        const primaryAct = groupPrimaryAction(group, children, pipe);
        const buildConfigHref = groupBuildConfigHref(group, children);
        const env = group.env_key || activeEnvKey() || envKey || "development";
        const channel = channelFilterValue() || (pipe.primary ? channelIdOf(pipe.primary) : "") || "";
        const platform = group.platform || activePlatform() || "android";
        const historyHref = scopeHref(`/admin/projects/${projectId}/build-history`, {
          env_key: env,
          channel_id: channel,
          platform,
          version_id: pipe.primary?.id || "",
          version_name: groupName,
        }, { scoped: "1" });
        const stepsHtml = pipe.steps.map((step, index) => {
          const cls = ["success", "running", "failed", "current", "pending"].includes(step.status) ? step.status : "pending";
          const lockedCls = step.locked ? " is-locked" : "";
          return `<button type="button" class="vgp-step is-${esc(cls)}${lockedCls}" data-vgp-step="${esc(step.id)}" data-group="${esc(groupName)}" ${step.locked ? 'aria-disabled="true"' : ""}>
            <span class="vgp-step-index">0${index + 1}</span>
            <strong class="vgp-step-name">${esc(step.label)}</strong>
            <span class="vgp-step-desc">${esc(step.desc)}</span>
            <span class="vgp-step-status">${esc({
              success: "已完成",
              running: "进行中",
              failed: step.id === "prepare" ? "待修正" : (step.id === "verify" ? "未通过" : "失败"),
              current: "当前 · 可进入",
              pending: step.locked ? "未解锁" : "未开始",
            }[step.status] || step.status)}</span>
          </button>`;
        }).join("");
        let primaryBtn = "";
        if (primaryAct.href) {
          primaryBtn = `<a class="vgp-primary${primaryAct.warn ? " is-warn" : ""}" href="${esc(primaryAct.href)}">${esc(primaryAct.label)}</a>`;
        } else if (primaryAct.action === "quick_build" && primaryAct.version_id) {
          primaryBtn = `<button type="button" class="vgp-primary${primaryAct.warn ? " is-warn" : ""}" data-quick-build="${esc(primaryAct.version_id)}">${esc(primaryAct.label)}</button>`;
        } else {
          primaryBtn = `<button type="button" class="vgp-primary${primaryAct.warn ? " is-warn" : ""}" data-vgp-action="${esc(primaryAct.action || "")}" data-version-id="${esc(primaryAct.version_id || "")}" data-version-name="${esc(primaryAct.version_name || groupName)}" data-group="${esc(groupName)}" data-highlight="${primaryAct.highlight ? "1" : "0"}">${esc(primaryAct.label)}</button>`;
        }
        const vcCollapsed = !expandedVcGroups.has(groupName);
        const vcRows = pipe.scoped.length
          ? pipe.scoped.slice(0, 6).map((row) => `<div class="vgp-vc-row">
              <div class="vgp-vc-main">
                <strong>VC ${esc(row.version_code || "-")}</strong>
                ${versionStatusHtml(row)}
                ${latestBuildHtml(row)}
              </div>
              <div class="vgp-vc-actions">
                <button type="button" class="version-btn neutral compact" data-open-vc-row="${esc(row.id || "")}">详情</button>
                ${canEdit ? `<button type="button" class="version-btn build compact" data-quick-build="${esc(row.id || "")}">构建</button>` : ""}
                <button type="button" class="version-btn release compact" data-edit-release="${esc(row.id || "")}">发版</button>
              </div>
            </div>`).join("")
          : `<div class="version-empty-inline">该交付线尚无 VersionCode。<button type="button" class="version-link-btn" data-add-vc="${esc(groupName)}">立即添加</button></div>`;
        const metaParts = [
          statusLabels[group.status] || group.status || "有效",
          platformLabelOf(platform),
          channel ? channelNameOf(channel) : "全部渠道",
          `${pipe.scoped.length} 个 VC`,
        ];
        const cardCollapsed = !expandedPipelines.has(groupName);
        const currentHint = `${pipe.current.label} · ${pipe.current.desc}`;
        return `<article class="vgp-card${cardCollapsed ? " is-collapsed" : ""}" data-group="${esc(groupName)}">
          <div class="vgp-side" aria-hidden="true">客户端</div>
          <div class="vgp-main">
            <div class="vgp-top">
              <div class="vgp-title">
                <div class="vgp-title-row">
                  <button type="button" class="vgp-card-toggle" data-toggle-pipeline="${esc(groupName)}" aria-expanded="${cardCollapsed ? "false" : "true"}" aria-label="${cardCollapsed ? "展开管线" : "折叠管线"}">
                    <img src="/static/project_ui/svg/action_next.svg" alt="">
                  </button>
                  <strong>${esc(groupName)}</strong>
                  <span class="pm-tag pm-tag--muted">版本组</span>
                  ${group.pipeline_ready ? '<span class="version-pill pipeline-ready">管线就绪</span>' : '<span class="version-pill pipeline-missing">管线未配置</span>'}
                  ${cardCollapsed ? `<span class="vgp-hint">当前：${esc(currentHint)}</span>` : ""}
                </div>
                <div class="vgp-meta">${esc(metaParts.join(" · "))}</div>
              </div>
              <div class="vgp-links">
                <a class="vgp-link" href="${esc(buildConfigHref)}">配置管线</a>
                <a class="vgp-link" href="${esc(historyHref)}">发版记录</a>
                <a class="vgp-link" href="${esc(historyHref)}">产物</a>
                ${canEdit ? `<button type="button" class="vgp-link" data-edit-group="${esc(groupName)}">编辑</button>
                <button type="button" class="vgp-link is-danger" data-delete-group="${esc(groupName)}">删除</button>` : ""}
              </div>
            </div>
            <div class="vgp-body">
              <div class="vgp-track" aria-label="发版四步">${stepsHtml}</div>
              <div class="vgp-foot">
                ${primaryBtn}
                <span class="vgp-hint">当前：${esc(currentHint)}</span>
              </div>
              <div class="vgp-vc${vcCollapsed ? " is-collapsed" : ""}" data-vc-panel="${esc(groupName)}">
                <div class="vgp-vc-head">
                  <div class="vgp-vc-head-left">
                    <button type="button" class="vgp-vc-toggle" data-toggle-vc-panel="${esc(groupName)}" aria-expanded="${vcCollapsed ? "false" : "true"}">
                      <img src="/static/project_ui/svg/action_next.svg" alt="">本交付线 VersionCode
                    </button>
                    <span class="vgp-hint">${pipe.scoped.length} 个</span>
                  </div>
                  <button type="button" class="version-link-btn" data-add-vc="${esc(groupName)}">添加 VC</button>
                </div>
                <div class="vgp-vc-list">${vcRows}</div>
              </div>
            </div>
          </div>
        </article>`;
      };

      const emptyListHtml = (platformGate, channelGate) => {
        if (channelGate && platformGate) {
          return `<div class="vgp-empty">当前交付线（${esc(channelNameOf(channelGate))} · ${esc(platformLabelOf(platformGate))}）还没有版本组。<br>请先「新建版本组」，再按 准备 → 打包 → 验收 → 上线 推进。</div>`;
        }
        if (envScoped) {
          return `<div class="vgp-empty">本环境${platformGate ? ` · ${esc(platformLabelOf(platformGate))}` : ""}尚无版本组。请先「新建版本组」。</div>`;
        }
        return '<div class="vgp-empty">当前筛选条件下暂无版本组。</div>';
      };


    return {
      pickPrimaryVc: pickPrimaryVc,
      groupBuildConfigHref: groupBuildConfigHref,
      acceptanceOf: acceptanceOf,
      collectPrepareBlockers: collectPrepareBlockers,
      buildJourneyHref: buildJourneyHref,
      deriveGroupPipeline: deriveGroupPipeline,
      groupPrimaryAction: groupPrimaryAction,
      groupRowHtml: groupRowHtml,
      emptyListHtml: emptyListHtml,
      openAcceptDialog: openAcceptDialog,
      closeAcceptDialog: closeAcceptDialog,
      submitAcceptance: submitAcceptance,
      enterPipelineStep: enterPipelineStep
    };
  }

  global.ProjectVersionsWorkspacePipeline = { create: create };
})(window);
