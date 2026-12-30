(() => {
  const JC = window.JourneyCommon || {};
  const esc = JC.esc || ((v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])));
  const page = document.querySelector('[data-journey="build"]');
  if (!page) return;

  const projectId = page.dataset.projectId || "";
  const envKey = page.dataset.envKey || "";
  const channelId = page.dataset.channelId || "";
  const params = new URLSearchParams(location.search);
  let platform = params.get("platform") || "";
  let versionId = params.get("version_id") || "";
  let pollTimer = null;
  let buildEventSource = null;
  let requestController = null;
  let buildEventsEtag = "";
  let latestBuild = null;
  let journeyLinks = {};
  let detectionSkeleton = [];

  const toast = JC.toast || ((msg, type = "info") => {
    if (window.DeliveryScopeToast) window.DeliveryScopeToast(msg, type);
    else alert(msg);
  });

  const csrf = () => document.querySelector('meta[name="csrf-token"]')?.content || "";

  const api = JC.api || (async (url, options = {}) => {
    const resp = await fetch(url, {
      credentials: "same-origin",
      headers: { "Content-Type": "application/json", ...(options.headers || {}) },
      ...options,
    });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok || data.ok === false) throw new Error(data.error || `请求失败 (${resp.status})`);
    return data.data ?? data;
  });

  const dateText = (value) => (value ? String(value).replace("T", " ").slice(0, 19) : "—");

  const syncUrl = () => {
    const qs = new URLSearchParams({ detail: "1", env_key: envKey, channel_id: channelId });
    if (platform) qs.set("platform", platform);
    if (versionId) qs.set("version_id", versionId);
    const withReturn = JC.preserveReturnTo ? JC.preserveReturnTo(qs) : qs;
    history.replaceState(null, "", `${location.pathname}?${withReturn}`);
  };

  if (typeof JC.applyEntryBack === "function") {
    JC.applyEntryBack("#cjBackLink", { projectId, envKey });
  }

  const statusKey = (item) => (item?.building ? "building" : String(item?.result || "UNKNOWN").toUpperCase());
  const statusText = (item) => ({
    building: "构建中",
    SUCCESS: "成功",
    FAILURE: "失败",
    ABORTED: "已取消",
    UNSTABLE: "部分成功",
    UNKNOWN: "未知",
    "": "未知",
  }[statusKey(item)] || statusKey(item));
  const statusBadgeClass = (item) => ({
    building: "live",
    SUCCESS: "ready",
    FAILURE: "pending",
    ABORTED: "pending",
    UNSTABLE: "live",
    UNKNOWN: "pending",
    "": "pending",
  }[statusKey(item)] || "pending");
  const statusBadge = (item) => `<span class="cj-badge ${statusBadgeClass(item)}">${esc(statusText(item))}</span>`;

  const chip = JC.chip || ((label, value, ready = true) =>
    `<span class="cj-context-chip ${ready ? "is-ready" : "is-pending"}">${label} <strong>${esc(value)}</strong></span>`);

  const renderContext = (data, state) => {
    const host = document.getElementById("cjBuildContext");
    if (!host) return;
    const vc = state.version_name ? `${state.version_name} / ${state.version_code}` : versionId ? "已选 VC" : "待选";
    host.innerHTML = [
      chip("环境", data.env_label || envKey, true),
      chip("渠道", data.channel_name || channelId, true),
      chip("平台", platform || "待选", Boolean(platform)),
      chip("VersionCode", vc, Boolean(state.version_name || versionId)),
    ].join("");
  };

  const panel = JC.panel || ((title, desc, bodyHtml, actionsHtml = "", tone = "ready") => {
    const actionBlock = actionsHtml ? `<div class="cj-actions">${actionsHtml}</div>` : "";
    return `<div class="cj-main-inner is-${tone}${actionsHtml ? " has-actions" : ""}">
      <div class="cj-main-copy">
        <div class="cj-panel-head"><div><h3>${title}</h3><p>${desc}</p></div></div>
        <div class="cj-panel-body">${bodyHtml}</div>
      </div>
      ${actionBlock}
    </div>`;
  });

  const summaryGrid = (rows) => {
    const items = rows.filter((r) => r).map(([k, v, tone]) => {
      const cls = tone === "pending" ? " is-pending" : tone === "ready" ? " is-ready" : "";
      return `<div class="cj-kv${cls}"><dt>${esc(k)}</dt><dd>${v}</dd></div>`;
    }).join("");
    return items ? `<dl class="cj-kv-grid">${items}</dl>` : "";
  };

  const buildVersionGroups = (versions) => {
    const groups = new Map();
    (versions || []).forEach((v) => {
      const name = String(v.version_name || "未命名").trim() || "未命名";
      if (!groups.has(name)) groups.set(name, []);
      groups.get(name).push(v);
    });
    return groups;
  };

  const resolveSelectedGroupName = (groups, vid, state) => {
    if (vid) {
      for (const [name, items] of groups) {
        if (items.some((row) => row.version_id === vid)) return name;
      }
    }
    const fromState = String(state.version_name || "").trim();
    if (fromState && groups.has(fromState)) return fromState;
    return groups.keys().next().value || "";
  };

  const renderVersionPicker = (state, links) => {
    const host = document.getElementById("cjBuildVersionPicker");
    if (!host) return;
    const groups = buildVersionGroups(state.versions || []);
    if (!groups.size) {
      host.innerHTML = `<div class="cj-version-picker is-empty"><span class="cj-empty-hint">暂无 VersionCode，请先在版本页创建。</span><a class="cj-btn neutral" href="${esc(links?.versions || "#")}">去版本页</a></div>`;
      return;
    }
    const groupNames = [...groups.keys()];
    const selectedGroup = resolveSelectedGroupName(groups, versionId, state) || groupNames[0];
    const vcList = groups.get(selectedGroup) || [];
    const selectedVc = (versionId && vcList.find((row) => row.version_id === versionId)) || vcList[0];
    const groupOptions = groupNames.map((name) =>
      `<option value="${esc(name)}"${name === selectedGroup ? " selected" : ""}>${esc(name)}</option>`,
    ).join("");
    const vcOptions = vcList.map((row) => {
      const label = `${row.version_name} / ${row.version_code}`;
      const status = row.apk_status || row.release_order_status || "";
      return `<option value="${esc(row.version_id)}"${row.version_id === selectedVc?.version_id ? " selected" : ""}>${esc(label)}${status ? ` · ${esc(buildLabel(status))}` : ""}</option>`;
    }).join("");
    host.innerHTML = `<div class="cj-version-picker">
      <label class="cj-select-field"><span>版本组</span><select id="cjVersionGroupSelect">${groupOptions}</select></label>
      <label class="cj-select-field"><span>VersionCode</span><select id="cjVersionCodeSelect">${vcOptions}</select></label>
      <a class="cj-btn neutral cj-picker-link" href="${esc(links?.versions || "#")}">管理版本</a>
    </div>`;
  };

  const bindVersionPicker = (state) => {
    const groupSelect = document.getElementById("cjVersionGroupSelect");
    const vcSelect = document.getElementById("cjVersionCodeSelect");
    if (!groupSelect || !vcSelect) return;
    groupSelect.onchange = () => {
      const groups = buildVersionGroups(state.versions || []);
      const items = groups.get(groupSelect.value) || [];
      versionId = items[0]?.version_id || "";
      syncUrl();
      load();
    };
    vcSelect.onchange = () => {
      versionId = vcSelect.value || "";
      syncUrl();
      load();
    };
  };

  const ensureDefaultVersionId = (state) => {
    const rows = state.versions || [];
    if (!rows.length) return false;
    if (versionId) return false;
    versionId = rows[0].version_id;
    syncUrl();
    return true;
  };

  const mergeSelectedVersionState = (state) => {
    if (!versionId) return state;
    const selected = (state.versions || []).find((row) => row.version_id === versionId);
    if (!selected) return { ...state, version_id: versionId };
    return {
      ...state,
      version_id: versionId,
      version_name: selected.version_name || state.version_name,
      version_code: selected.version_code || state.version_code,
      release_order_id: selected.release_order_id || state.release_order_id,
      order_status: selected.release_order_status || state.order_status,
      artifact_ready: selected.artifacts_ready || state.artifact_ready,
    };
  };

  const renderPlatforms = (host, platforms, active) => {
    if (!host) return;
    host.innerHTML = platforms.map((p) => {
      const cls = p.value === active ? "cj-platform-tab active" : "cj-platform-tab";
      return `<button type="button" class="${cls}" data-platform="${esc(p.value)}">${esc(p.label)}</button>`;
    }).join("");
    host.querySelectorAll("[data-platform]").forEach((btn) => {
      btn.onclick = () => {
        platform = btn.getAttribute("data-platform") || "";
        versionId = "";
        syncUrl();
        load();
      };
    });
  };

  const buildRecordHref = (build, links, stepId = "") => {
    const base = links?.build_history || `/admin/projects/${encodeURIComponent(projectId)}/build-history`;
    try {
      const url = new URL(base, location.origin);
      if (build?.build_number) url.searchParams.set("build_number", String(build.build_number));
      if (versionId) url.searchParams.set("version_id", versionId);
      url.searchParams.set("scoped", "1");
      if (stepId) url.searchParams.set("step", String(stepId));
      url.searchParams.set("open_log", "1");
      return `${url.pathname}${url.search}`;
    } catch {
      return base;
    }
  };

  const detectionOverallPct = (build, steps) => {
    if (steps.some(step => step.status === "unknown") || steps.every(step => step.status === "pending")) return null;
    if (!steps.length) return 0;
    const done = steps.filter((step) => {
      const status = String(step.status || "pending");
      return status === "success" || status === "skipped";
    }).length;
    const failed = steps.some((step) => {
      const status = String(step.status || "pending");
      return status === "failed" || status === "stopped";
    });
    const running = steps.some((step) => String(step.status || "") === "running");
    let pct = Math.round((done / steps.length) * 100);
    if (running) {
      const fromBuild = Number(build?.detection_progress_pct);
      if (Number.isFinite(fromBuild) && fromBuild >= 0) {
        pct = Math.max(pct, Math.min(99, Math.round(fromBuild)));
      }
    }
    if (failed && !running) pct = Math.min(pct, 99);
    if (done === steps.length) pct = 100;
    return Math.max(0, Math.min(100, pct));
  };

  const defaultSkeletonSteps = (plat) => {
    const isIos = String(plat || "").toLowerCase() === "ios";
    const shared = [
      { id: "env_prep", stage_key: "0", label: "环境准备" },
      { id: "config_export", stage_key: "1", label: "配置导出" },
      { id: "resource_build", stage_key: "2", label: "资源打包" },
      { id: "hot_release", stage_key: "3", label: "热更发布" },
    ];
    const tail = isIos
      ? [
          { id: "ios_xcode_export", stage_key: "5", label: "iOS Xcode 导出" },
          { id: "ios_ipa_archive", stage_key: "6", label: "IPA 归档导出" },
          { id: "ios_artifact_land", stage_key: "7", label: "IPA 落盘/OSS" },
          { id: "ios_testflight", stage_key: "8", label: "TestFlight 上传" },
        ]
      : [{ id: "apk_build", stage_key: "4", label: "APK 打包" }];
    return [...shared, ...tail].map((row, idx) => ({
      ...row,
      index: idx + 1,
      status: "pending",
      status_label: "待开始",
      source: "skeleton",
    }));
  };

  const detectionStepsHtml = (build, links, { skeleton = false } = {}) => {
    const steps = Array.isArray(build?.detection_steps) && build.detection_steps.length
      ? build.detection_steps
      : (skeleton ? (detectionSkeleton.length ? detectionSkeleton : defaultSkeletonSteps(platform || build?.detection_platform)) : []);
    if (!steps.length) return "";
    const hasBuildNumber = Boolean(build?.build_number || build?.number);
    const isSkeleton = Boolean(skeleton) || (!hasBuildNumber && steps.every((step) => {
      const src = String(step.source || "");
      const st = String(step.status || "pending");
      return src === "skeleton" || st === "pending";
    }));
    const current = build?.building ? String(build.detection_current_label || "").trim() : "";
    const overall = isSkeleton ? null : detectionOverallPct(build, steps);
    const plat = String(build?.detection_platform || platform || "").toLowerCase() === "ios" ? "iOS" : "Android";
    const srcKey = String(build?.detection_source || (isSkeleton ? "skeleton" : ""));
    const src = srcKey === "jenkins_push" ? "步骤推送" : (srcKey === "skeleton" ? "待触发" : "日志解析");
    const srcTone = srcKey === "jenkins_push" ? "is-live" : (srcKey === "skeleton" ? "is-skeleton" : "is-fallback");
    const rows = steps.map((step, idx) => {
      const status = String(step.status || "pending");
      const href = (!isSkeleton && build) ? buildRecordHref(build, links, step.id || "") : "";
      const stage = step.stage_key != null && step.stage_key !== "" ? `阶段 ${step.stage_key}` : `步骤 ${step.index || idx + 1}`;
      const isLast = idx === steps.length - 1;
      const logHtml = href
        ? `<a class="cj-pipe-log" href="${esc(href)}">日志</a>`
        : `<span class="cj-pipe-log is-disabled">日志</span>`;
      return `<li class="cj-pipe-node is-${esc(status === "unknown" ? "pending" : status)}" data-step="${esc(step.id || "")}">
        <div class="cj-pipe-rail" aria-hidden="true">
          <span class="cj-pipe-dot"></span>
          ${isLast ? "" : `<span class="cj-pipe-line"></span>`}
        </div>
        <div class="cj-pipe-body">
          <div class="cj-pipe-main">
            <strong class="cj-pipe-name">${esc(step.label || step.id || "步骤")}</strong>
            <span class="cj-pipe-stage">${esc(stage)}</span>
          </div>
          <div class="cj-pipe-aside">
            <span class="cj-pipe-status">${esc(step.status_label || status)}</span>
            ${logHtml}
          </div>
        </div>
      </li>`;
    }).join("");
    const buildingClass = build?.building ? " is-building" : "";
    const skeletonClass = isSkeleton ? " is-skeleton" : "";
    return `<section class="cj-pipe${buildingClass}${skeletonClass}" aria-label="流水线步骤检测">
      <header class="cj-pipe-head">
        <div class="cj-pipe-head-copy">
          <h3>流水线步骤</h3>
          <div class="cj-pipe-chips">
            <span class="cj-pipe-chip">${esc(plat)}</span>
            <span class="cj-pipe-chip ${srcTone}">${esc(src)}</span>
            ${current ? `<span class="cj-pipe-chip is-current">当前 · ${esc(current)}</span>` : ""}
          </div>
        </div>
        ${overall === null ? "" : `<div class="cj-pipe-overall" title="整体进度">
          <div class="cj-pipe-overall-track" role="progressbar" aria-valuenow="${overall}" aria-valuemin="0" aria-valuemax="100" aria-label="流水线整体进度">
            <span style="width:${overall}%"></span>
          </div>
          <strong>${overall}%</strong>
        </div>`}
      </header>
      <ol class="cj-pipe-track">${rows}</ol>
    </section>`;
  };

  const activityKvGrid = (build) => {
    const num = build.build_number || build.number;
    return `<dl class="cj-activity-kv">
      <div class="cj-kv"><dt>构建号</dt><dd>#${esc(num)}</dd></div>
      <div class="cj-kv"><dt>状态</dt><dd>${statusBadge(build)}</dd></div>
      <div class="cj-kv"><dt>Jenkins 实例</dt><dd>${esc(build.instance_id || "—")}</dd></div>
      <div class="cj-kv"><dt>触发人</dt><dd>${esc(build.triggered_by || "—")}</dd></div>
      <div class="cj-kv"><dt>开始时间</dt><dd>${esc(dateText(build.started_at))}</dd></div>
      <div class="cj-kv"><dt>耗时</dt><dd>${esc(build.duration || (build.building ? "进行中" : "—"))}</dd></div>
      ${build.ended_at ? `<div class="cj-kv"><dt>结束时间</dt><dd>${esc(dateText(build.ended_at))}</dd></div>` : ""}
    </dl>`;
  };

  const matchScopeNote = (build) => {
    if (String(build?.match_scope || "") !== "channel") return "";
    const otherVid = String(build.version_id || "").trim();
    const label = build.version_name && build.version_code
      ? `${build.version_name} / ${build.version_code}`
      : (otherVid || "其他 VersionCode");
    return `<p class="cj-activity-note">当前 VersionCode 暂无本机构建记录，已自动带上同渠道最近一次 Jenkins 任务（${esc(label)}）。触发本 VC 构建后将切换为实时进度。</p>`;
  };

  const renderBuildActivity = (build, links, state) => {
    const host = document.getElementById("cjBuildActivity");
    const inner = document.getElementById("cjBuildActivityInner");
    if (!host || !inner) return;

    if (!versionId || !platform) {
      host.hidden = true;
      return;
    }
    host.hidden = false;

    if (!build) {
      const detectBlock = detectionStepsHtml({ detection_steps: detectionSkeleton, detection_platform: platform, detection_source: "skeleton" }, links, { skeleton: true });
      inner.innerHTML = `<div class="cj-activity-inner is-empty">
        <div class="cj-activity-head">
          <div>
            <h2>构建活动</h2>
            <p>本 VersionCode 尚未触发 Jenkins 构建。下方为流水线步骤骨架，触发后将实时更新进度与日志入口。</p>
          </div>
          <span class="cj-badge pending">待触发</span>
        </div>
        ${detectBlock}
        <div class="cj-activity-actions">
          <button type="button" class="cj-btn build" id="cjActivityTriggerBuild">触发构建</button>
          <button type="button" class="cj-btn neutral" id="cjRefreshActivity">刷新</button>
          <a class="cj-btn neutral" href="${esc(links?.build_history || "#")}">构建与产物</a>
        </div>
      </div>`;
      return;
    }

    const num = build.build_number || build.number;
    const progress = Number.isFinite(build.progress_pct)
      ? Math.max(0, Math.min(100, build.progress_pct)) : null;
    const recordHref = buildRecordHref(build, links);
    const consoleUrl = String(build.console_url || "").trim();
    const failureBlock = statusKey(build) === "FAILURE" && build.failure_summary
      ? `<div class="cj-activity-failure"><strong>失败摘要</strong><pre>${esc(build.failure_summary)}</pre></div>`
      : "";
    const scopeNote = matchScopeNote(build);

    const detectBlock = detectionStepsHtml(build, links);
    const coarseProgress = detectBlock || progress === null
      ? ""
      : `<div class="cj-activity-progress${build.building ? "" : " is-done"}" aria-hidden="true"><span style="width:${progress}%"></span></div>`;
    if (build.building) {
      inner.innerHTML = `<div class="cj-activity-inner is-building">
        <div class="cj-activity-head">
          <div>
            <h2>构建 #${esc(num)} · 进行中</h2>
            <p>按本次启用的流水线步骤跟踪进度；任一步可打开对应日志。</p>
          </div>
          ${statusBadge(build)}
        </div>
        ${scopeNote}
        ${coarseProgress}
        ${detectBlock}
        ${activityKvGrid(build)}
        ${failureBlock}
        <div class="cj-activity-actions">
          <button type="button" class="cj-btn warn" id="cjStopBuild">停止构建</button>
          ${consoleUrl ? `<a class="cj-btn build" href="${esc(consoleUrl)}" target="_blank" rel="noopener">打开控制台</a>` : `<button type="button" class="cj-btn build" disabled>控制台不可用</button>`}
          <button type="button" class="cj-btn neutral" id="cjRefreshActivity">刷新进度</button>
          <a class="cj-btn neutral" href="${esc(recordHref)}">构建与产物</a>
        </div>
      </div>`;
      return;
    }

    inner.innerHTML = `<div class="cj-activity-inner is-history">
      <div class="cj-activity-head">
        <div>
          <h2>构建 #${esc(num)} · 最近一次</h2>
          <p>展示最近一次构建的流水线步骤结果，失败时可按步骤打开日志定位。</p>
        </div>
        ${statusBadge(build)}
      </div>
      ${scopeNote}
      ${coarseProgress}
      ${detectBlock}
      ${activityKvGrid(build)}
      ${failureBlock}
      <div class="cj-activity-actions">
        <a class="cj-btn build" href="${esc(recordHref)}">查看构建记录</a>
        ${consoleUrl ? `<a class="cj-btn neutral" href="${esc(consoleUrl)}" target="_blank" rel="noopener">打开控制台</a>` : `<button type="button" class="cj-btn neutral" disabled>控制台不可用</button>`}
        <a class="cj-btn neutral" href="${esc(links?.build_history || recordHref)}">全部构建记录</a>
        <button type="button" class="cj-btn neutral" id="cjRefreshActivity">刷新</button>
      </div>
    </div>`;
  };

  const bindActivityActions = (_state = {}) => {
    document.getElementById("cjRefreshActivity")?.addEventListener("click", () => load(true));
    document.getElementById("cjActivityTriggerBuild")?.addEventListener("click", () => {
      const trigger = document.getElementById("cjTriggerBuild") || document.getElementById("cjRebuildBuild");
      if (trigger) trigger.click();
      else toast("请先在下方产物区触发构建", "error");
    });
    document.getElementById("cjStopBuild")?.addEventListener("click", async (event) => {
      const btn = event.currentTarget;
      const build = latestBuild;
      if (!build) return;
      const num = build.build_number || build.number;
      if (!num) return toast("缺少构建号", "error");
      if (!window.confirm(`确认停止构建 #${num}？`)) return;
      try {
        btn.disabled = true;
        const qs = build.instance_id ? `?instance_id=${encodeURIComponent(build.instance_id)}` : "";
        const resp = await fetch(`/api/build/${encodeURIComponent(num)}/stop${qs}`, {
          method: "POST",
          credentials: "same-origin",
          headers: { "Content-Type": "application/json", "X-CSRFToken": csrf() },
          body: JSON.stringify({ instance_id: build.instance_id || "" }),
        });
        const data = await resp.json().catch(() => ({}));
        if (!resp.ok || data.success === false) throw new Error(data.error || "停止构建失败");
        toast("已请求停止构建");
        load(true);
      } catch (e) {
        toast(e.message, "error");
      } finally {
        btn.disabled = false;
      }
    });
  };

  const fetchBuildActivity = async (vid, state, signal) => {
    const qs = new URLSearchParams({
      version_id: vid,
      env_key: envKey,
      platform: platform || "",
      channel_id: channelId || "",
      version_name: String(state.version_name || ""),
    });
    const headers = {};
    if (buildEventsEtag) headers["If-None-Match"] = buildEventsEtag;
    const resp = await fetch(`/api/projects/${encodeURIComponent(projectId)}/build-events?${qs}`, {
      credentials: "same-origin",
      headers, signal,
    });
    if (resp.status === 304) return latestBuild;
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok || data.ok === false) throw new Error(data.error || "构建活动加载失败");
    if (signal.aborted) return null;
    const etag = resp.headers.get("ETag");
    if (etag) buildEventsEtag = etag;
    const build = data.data?.build || null;
    return build;
  };

  const stopBuildEventStream = () => {
    if (buildEventSource) {
      buildEventSource.close();
      buildEventSource = null;
    }
  };

  const applyBuildSnapshot = (snapshot, state, links) => {
    if (!snapshot || typeof snapshot !== "object") return;
    latestBuild = snapshot.build || null;
    if (snapshot.order_status && state) state.order_status = snapshot.order_status;
    renderBuildActivity(latestBuild, links || journeyLinks, state || {});
    bindActivityActions();
  };

  const startBuildEventStream = (vid, state, links) => {
    stopBuildEventStream();
    if (!vid || typeof EventSource === "undefined") return false;
    const qs = new URLSearchParams({
      version_id: vid,
      env_key: envKey,
      platform: platform || "",
      channel_id: channelId || "",
      version_name: String(state?.version_name || ""),
    });
    const es = new EventSource(`/api/projects/${encodeURIComponent(projectId)}/build-events/stream?${qs}`);
    buildEventSource = es;
    es.addEventListener("build", (event) => {
      if (buildEventSource !== es) return;
      try {
        const snapshot = JSON.parse(event.data || "{}");
        applyBuildSnapshot(snapshot, state, links);
        if (!snapshot.building) {
          stopBuildEventStream();
          load(true);
        }
      } catch (_e) { /* ignore malformed SSE payload */ }
    });
    es.addEventListener("done", () => {
      if (buildEventSource !== es) return;
      stopBuildEventStream();
      load(true);
    });
    es.onerror = () => {
      if (buildEventSource !== es) return;
      stopBuildEventStream();
      pollTimer = setTimeout(() => load(true), 3000);
    };
    return true;
  };

  const selectedVersionRow = (state) => (state.versions || []).find((row) => row.version_id === versionId) || null;

  const orderBuildFromResponse = (result, vid) => {
    const payload = result?.payload || {};
    const bnRaw = String(payload.build_job_id || "").trim();
    const iid = String(payload.jenkins_instance_id || "").trim();
    if (!bnRaw.match(/^\d+$/) || !iid) return null;
    return {
      build_number: Number(bnRaw),
      number: Number(bnRaw),
      instance_id: iid,
      version_id: vid,
      project_id: projectId,
      building: String(result?.status || "") === "building",
      status_label: String(result?.status || "") === "building" ? "构建中" : "未知",
      triggered_by: result?.created_by || "",
      started_at: result?.updated_at || result?.created_at || "",
      console_url: "",
    };
  };

  const buildLabel = value => ({
    draft: "草稿", building: "构建中", build_failed: "构建失败", artifacts_ready: "产物就绪",
    prechecking: "预检中", precheck_failed: "预检失败", ready: "待发布", awaiting_approval: "待审批",
    approved: "已审批", publishing: "发布中", published: "已发布", publish_failed: "发布失败",
    verified: "已验证", verify_failed: "验证失败", cancelled: "已取消", rolled_back: "已回滚",
  })[value] || value;

  const renderWorkspace = (data, state) => {
    const links = data.links || {};
    const vc = state.version_name && state.version_code ? `${state.version_name} / ${state.version_code}` : "未选择";
    const status = String(state.order_status || "");
    const isBuilding = Boolean(latestBuild?.building) || status === "building";
    const isBuildFailed = status === "build_failed" || statusKey(latestBuild) === "FAILURE";
    const artifactHref = latestBuild ? buildRecordHref(latestBuild, links) : (links.build_history || "#");
    const rows = [
      ["版本组", esc(state.version_name || "—"), state.version_name ? "ready" : "pending"],
      ["VersionCode", esc(vc), versionId ? "ready" : "pending"],
      ["管线", state.pipeline_ready ? '<span class="cj-badge ready">已就绪</span>' : '<span class="cj-badge pending">未配置</span>', state.pipeline_ready ? "ready" : "pending"],
      ["构建状态", esc(isBuilding ? "构建中" : (isBuildFailed ? "构建失败" : (buildLabel(status) || "待触发"))), isBuilding ? "pending" : isBuildFailed ? "pending" : state.artifact_ready ? "ready" : "pending"],
      ["发布单", esc(state.release_order_id || "—")],
    ];

    if (!platform) {
      return panel("选择平台", "请在右上角切换 Android / iOS 平台。", summaryGrid(rows.slice(0, 3)), "", "pending");
    }
    if (!state.pipeline_ready) {
      return panel(
        "管线未配置",
        "请先在版本组层级完成 Jenkins 管线配置，再触发构建。",
        summaryGrid(rows),
        `<a class="cj-btn build" href="${esc(state.build_config_href || links.versions || "#")}">配置管线</a>
        <a class="cj-btn neutral" href="${esc(links.versions || "#")}">管理版本</a>`,
        "pending",
      );
    }
    if (!versionId) {
      return panel("请选择 VersionCode", "在上方选择版本组与 VersionCode 后再触发构建。", summaryGrid(rows), `<a class="cj-btn neutral" href="${esc(links.versions || "#")}">管理版本</a>`, "pending");
    }
    if (isBuildFailed && !isBuilding) {
      return panel(
        "构建失败",
        "Jenkins 构建未成功，请查看失败摘要后重新触发构建。",
        summaryGrid([...rows, ["失败摘要", esc(latestBuild?.failure_summary || "—"), "pending"]]),
        `<button type="button" class="cj-btn build" id="cjRebuildBuild">重新构建</button>
        <a class="cj-btn neutral" href="${esc(artifactHref)}">查看构建记录</a>`,
        "pending",
      );
    }
    if (isBuilding) {
      return panel(
        "构建已触发",
        "Jenkins 正在执行，进度与控制台入口见上方「构建活动」区域。",
        summaryGrid(rows),
        `<button type="button" class="cj-btn neutral" id="cjRefreshBuild">刷新状态</button>`,
        "pending",
      );
    }
    if (state.artifact_ready || status === "artifacts_ready") {
      return panel(
        "产物就绪",
        "构建已完成，可查看产物或重新构建。发版请从环境详情平台卡「发版」入口进入。",
        summaryGrid([...rows, ["产物", '<span class="cj-badge ready">产物就绪</span>', "ready"]]),
        `<a class="cj-btn neutral" href="${esc(artifactHref)}">查看产物</a>
        <button type="button" class="cj-btn build" id="cjRebuildBuild">重新构建</button>`,
        "ready",
      );
    }
    return panel(
      "待触发构建",
      "已选定 VersionCode，确认后可触发 Jenkins 构建。",
      summaryGrid(rows),
      `<button type="button" class="cj-btn build" id="cjTriggerBuild">触发构建</button>
      <button type="button" class="cj-btn build" id="cjRebuildBuild">重新构建</button>`,
      "pending",
    );
  };

  const bindPanelActions = (state) => {
    const selected = selectedVersionRow(state);
    const orderIdForSelected = selected?.release_order_id || state.release_order_id;
    document.getElementById("cjTriggerBuild")?.addEventListener("click", async (event) => {
      const btn = event.currentTarget;
      const vid = versionId || state.version_id;
      if (!vid) return toast("请先选择 VersionCode", "error");
      try {
        btn.disabled = true;
        const result = await api(`/api/projects/${encodeURIComponent(projectId)}/versions/${encodeURIComponent(vid)}/quick-build`, { method: "POST", body: "{}" });
        if (String(result?.status || "") === "building") {
          latestBuild = orderBuildFromResponse(result, vid) || latestBuild;
          toast("构建已触发");
        } else if (String(result?.status || "") === "artifacts_ready") {
          toast("当前 VersionCode 产物已就绪，请使用「重新构建」", "error");
        } else {
          toast("构建已触发");
        }
        load(true);
      } catch (e) {
        toast(e.message, "error");
      } finally {
        btn.disabled = false;
      }
    });
    document.getElementById("cjRebuildBuild")?.addEventListener("click", async (event) => {
      const btn = event.currentTarget;
      const vid = versionId || state.version_id;
      const oid = orderIdForSelected;
      try {
        btn.disabled = true;
        let result = null;
        if (oid) {
          result = await api(`/api/projects/${encodeURIComponent(projectId)}/release-orders/${encodeURIComponent(oid)}/build`, { method: "POST", body: "{}" });
        } else if (vid) {
          result = await api(`/api/projects/${encodeURIComponent(projectId)}/versions/${encodeURIComponent(vid)}/quick-build`, { method: "POST", body: "{}" });
        } else {
          throw new Error("缺少 VersionCode");
        }
        latestBuild = orderBuildFromResponse(result, vid) || latestBuild;
        toast("重新构建已触发");
        load(true);
      } catch (e) {
        toast(e.message, "error");
      } finally {
        btn.disabled = false;
      }
    });
    document.getElementById("cjRefreshBuild")?.addEventListener("click", () => load(true));
  };

  const shouldPoll = (state) => Boolean(latestBuild?.building) || state.order_status === "building";

  const stopUpdates = () => {
    requestController?.abort();
    clearTimeout(pollTimer);
    pollTimer = null;
    stopBuildEventStream();
  };

  const load = async (polling = false) => {
    stopUpdates();
    requestController = new AbortController();
    const { signal } = requestController;
    if (!polling) {
      buildEventsEtag = "";
      latestBuild = null;
    }
    const main = document.getElementById("cjBuildMain");
    try {
      const qs = new URLSearchParams();
      if (platform) qs.set("platform", platform);
      if (versionId) qs.set("version_id", versionId);
      const data = await api(`/api/projects/${encodeURIComponent(projectId)}/environments/${encodeURIComponent(envKey)}/channels/${encodeURIComponent(channelId)}/build-journey?${qs}`, {signal});
      if (signal.aborted) return;
      platform = data.platform || platform;
      journeyLinks = data.links || {};
      detectionSkeleton = Array.isArray(data.detection_skeleton) ? data.detection_skeleton : [];
      if (data.selected_version_id && versionId !== data.selected_version_id) {
        versionId = data.selected_version_id;
        syncUrl();
      }
      let state = (data.per_platform || {})[platform] || {};
      if (ensureDefaultVersionId(state)) return load(polling);
      state = mergeSelectedVersionState(state);

      if (versionId && platform) {
        try {
          const build = await fetchBuildActivity(versionId, state, signal);
          if (signal.aborted) return;
          latestBuild = build;
        } catch (e) {
          if (signal.aborted) return;
          latestBuild = state.latest_build?.version_id === versionId ? state.latest_build : null;
          if (!polling) toast(e.message, "error");
        }
      } else {
        latestBuild = null;
      }

      document.getElementById("cjBuildTitle").textContent = `构建流程 · ${data.channel_name || channelId}`;
      document.getElementById("cjBuildSubtitle").textContent = `${data.env_label || envKey} · ${data.channel_name || channelId}`;
      renderPlatforms(document.getElementById("cjBuildPlatforms"), data.platforms || [], platform);
      renderContext(data, state);
      renderVersionPicker(state, data.links || {});
      bindVersionPicker(state);
      if (main) main.innerHTML = renderWorkspace(data, state);
      bindPanelActions(state);
      renderBuildActivity(latestBuild, journeyLinks, state);
      bindActivityActions(state);

      if (shouldPoll(state) && versionId) {
        if (!startBuildEventStream(versionId, state, journeyLinks)) {
          pollTimer = setTimeout(() => load(true), 3000);
        }
      }
    } catch (e) {
      if (signal.aborted) return;
      document.getElementById("cjBuildActivity").hidden = true;
      document.getElementById("cjBuildVersionPicker").replaceChildren();
      document.getElementById("cjBuildContext").replaceChildren();
      if (main) main.innerHTML = `<div class="ui-empty">${esc(e.message)}</div>`;
    }
  };

  window.addEventListener("pagehide", stopUpdates);
  window.addEventListener("pageshow", (event) => { if (event.persisted) load(); });
  load();
})();
