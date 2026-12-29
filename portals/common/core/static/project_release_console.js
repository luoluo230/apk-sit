(function () {
  "use strict";

  var root = document.querySelector("[data-release-console]");
  if (!root) return;

  var projectId = root.getAttribute("data-project-id") || "";
  var state = {
    envKey: root.getAttribute("data-env-key") || "",
    matrix: [],
    selected: {},
    batch: null,
    console: null,
    dirty: false,
    revision: 0,
    autosaveTimer: null,
  };

  var qs = new URLSearchParams(window.location.search);

  const actions = window.ReleaseBatchActions;
  const writable = root.dataset.canEdit === "true";
  const canBuild = root.dataset.canBuild === "true";
  function api(path, options = {}) {
    return PortalUI.request(path, {
      method: options.method || "GET", headers: {"Content-Type": "application/json"},
      body: options.body ? JSON.stringify(options.body) : undefined,
    }).then(result => result.data);
  }

  const toast = message => PortalUI.notify(message, "info");

  var STATUS_ZH = {
    draft: "草稿",
    building: "构建中",
    build_failed: "构建失败",
    artifacts_ready: "产物就绪",
    prechecking: "预检中",
    precheck_failed: "预检失败",
    ready: "待发布",
    awaiting_approval: "待审批",
    approved: "待发布",
    publishing: "发布中",
    published: "已发布",
    publish_failed: "发布失败",
    verifying: "验证中",
    verified: "验证通过",
    verify_failed: "验证失败",
    rolled_back: "已回滚",
    cancelled: "已取消",
    completed: "批次已完成",
    partial_failed: "部分失败",
    failed: "失败",
    ok: "成功",
  };

  function statusLabel(value) {
    var key = String(value || "").trim();
    if (!key) return "暂无";
    return STATUS_ZH[key] || key.replace(/_/g, " ");
  }

  function lineKey(line) {
    return (line.channel_id || line.channelId) + ":" + (line.platform || "android");
  }

  function selectedLines() {
    return state.matrix.filter(function (line) {
      return state.selected[lineKey(line)];
    });
  }

  function readFormSharedPlan() {
    return {
      release_reason_type: val("rcReasonType"),
      owner: val("rcOwner"),
      release_window: val("rcReleaseWindow"),
      release_description: val("rcReleaseDescription"),
      server_release_id: val("rcServerArtifact"),
      target_topology_id: val("rcTargetTopology"),
      deploy_server_with_client: chk("rcDeployServer"),
      rollback_with_server: chk("rcRollbackWithServer"),
      min_server_version: val("rcMinServerVersion"),
      release_strategy: val("rcReleaseStrategy"),
      gray_ratio: val("rcGrayRatio"),
      validation_plan: val("rcValidationPlan"),
      rollback_plan: val("rcRollbackPlan"),
    };
  }

  function readAnnouncement() {
    return {
      title: val("rcAnnTitle"),
      body: val("rcAnnBody"),
      effective_at: val("rcAnnEffective"),
      audience: val("rcAnnAudience") || "all",
      sync_to_gm: chk("rcAnnSyncGm"),
    };
  }

  function val(id) {
    var el = document.getElementById(id);
    return el ? String(el.value || "").trim() : "";
  }

  function chk(id) {
    var el = document.getElementById(id);
    return !!(el && el.checked);
  }

  function setVal(id, value) {
    var el = document.getElementById(id);
    if (el) el.value = value == null ? "" : String(value);
  }

  function setChk(id, value) {
    var el = document.getElementById(id);
    if (el) el.checked = !!value;
  }

  function renderEnvSelect(envDefs) {
    var sel = document.getElementById("rcEnvSelect");
    if (!sel) return;
    sel.innerHTML = "";
    (envDefs || []).forEach(function (env) {
      if (env.enabled === false) return;
      var opt = document.createElement("option");
      opt.value = env.env_key;
      opt.textContent = env.label || env.env_key;
      sel.appendChild(opt);
    });
    if (state.envKey) sel.value = state.envKey;
  }

  function renderMatrix() {
    var host = document.getElementById("rcLineMatrix");
    if (!host) return;
    document.getElementById("rcCreateBatchBtn").disabled = !writable || !selectedLines().length;
    document.getElementById("rcSelectAllLines").disabled = !writable || !state.matrix.length;
    if (!state.envKey) {
      host.innerHTML = '<div class="rc-empty">请先选择环境</div>';
      return;
    }
    if (!state.matrix.length) {
      host.innerHTML = '<div class="rc-empty">当前环境无可用交付线</div>';
      return;
    }
    host.innerHTML = state.matrix.map(function (line) {
      var key = lineKey(line);
      var sel = state.selected[key];
      var dotClass = "rc-dot--" + (line.readiness || "empty");
      var vc = line.version_code || line.line_version_code || "—";
      return (
        '<label class="rc-line-row' + (sel ? " is-selected" : "") + '" data-line-key="' + esc(key) + '">' +
        '<input type="checkbox"' + (sel ? " checked" : "") + ' aria-label="' + esc(line.channel_name || line.channel_id) + '">' +
        '<span><strong>' + esc(line.channel_name || line.channel_id) + '</strong> · ' + esc(line.platform || "") +
        '<div class="rc-line-meta">线上 VC: ' + esc(vc) + '</div></span>' +
        '<span class="rc-dot ' + esc(dotClass) + '" title="' + esc(line.readiness || "") + '"></span>' +
        "</label>"
      );
    }).join("");
    host.querySelectorAll(".rc-line-row").forEach(function (row) {
      const cb = row.querySelector("input");
      cb.disabled = !writable;
      cb.addEventListener("change", function () {
        var key = row.getAttribute("data-line-key");
        state.selected[key] = cb.checked;
        row.classList.toggle("is-selected", cb.checked);
        document.getElementById("rcCreateBatchBtn").disabled = !writable || !selectedLines().length;
      });
    });
    document.getElementById("rcCreateBatchBtn").disabled = !writable || !selectedLines().length;
  }

  function esc(text) {
    return String(text || "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/"/g, "&quot;");
  }

  function fillFormFromBatch(batch) {
    var plan = batch.shared_plan || {};
    setVal("rcReasonType", plan.release_reason_type || "regular");
    setVal("rcOwner", plan.owner || batch.created_by || "");
    setVal("rcReleaseWindow", plan.release_window || "");
    setVal("rcReleaseDescription", plan.release_description || "");
    setVal("rcServerArtifact", plan.server_release_id || plan.linked_server_release_id || "");
    setVal("rcTargetTopology", plan.target_topology_id || "");
    setChk("rcDeployServer", plan.deploy_server_with_client);
    setChk("rcRollbackWithServer", plan.rollback_with_server !== false);
    setVal("rcMinServerVersion", plan.min_server_version || "");
    setVal("rcReleaseStrategy", plan.release_strategy || "full");
    setVal("rcGrayRatio", plan.gray_ratio || "");
    setVal("rcValidationPlan", plan.validation_plan || "");
    setVal("rcRollbackPlan", plan.rollback_plan || "");
    var ann = batch.announcement || {};
    setVal("rcAnnTitle", ann.title || "");
    setVal("rcAnnBody", ann.body || "");
    setVal("rcAnnEffective", ann.effective_at || "");
    setVal("rcAnnAudience", ann.audience || "all");
    setChk("rcAnnSyncGm", ann.sync_to_gm);
    document.getElementById("rcConfigPlaceholder").hidden = true;
    var label = document.getElementById("rcBatchIdLabel");
    if (label) {
      label.hidden = false;
      label.textContent = batch.batch_id || "";
    }
    var summary = document.getElementById("rcBatchSummary");
    var title = document.getElementById("rcSummaryTitle");
    var meta = document.getElementById("rcSummaryMeta");
    var plan = batch.shared_plan || {};
    if (summary) summary.hidden = false;
    if (title) title.textContent = "批次 " + (batch.batch_id || "");
    if (meta) {
      meta.textContent =
        statusLabel(batch.status || "draft") +
        " · " +
        (plan.release_reason_type || "regular") +
        " · 负责人 " +
        (plan.owner || batch.created_by || "未填");
    }
    // 默认摘要态：不展开说明书式配置，执行轨仍可用
    var body = document.getElementById("rcConfigBody");
    body.hidden = !body.dataset.forceOpen;
    summary.hidden = !body.hidden;
    const editable = writable && ["draft", "artifacts_ready", "precheck_failed", "partial_failed", "ready"].includes(batch.status);
    body.querySelectorAll("input, select, textarea").forEach(input => { input.disabled = !editable; });
    renderClientTabs(batch);
    renderExecPreview(batch);
  }

  function expandReleaseConfig() {
    var body = document.getElementById("rcConfigBody");
    var summary = document.getElementById("rcBatchSummary");
    if (body) {
      body.hidden = false;
      body.dataset.forceOpen = "1";
    }
    if (summary) summary.hidden = true;
  }

  function renderClientTabs(batch) {
    var host = document.getElementById("rcClientTabs");
    if (!host) return;
    var orders = batch.orders || [];
    if (!orders.length) {
      host.innerHTML = '<div class="rc-empty">暂无子发布单</div>';
      return;
    }
    var active = orders[0];
    host.innerHTML =
      orders.map(function (o, i) {
        return '<button type="button" class="rc-tab' + (i === 0 ? " active" : "") + '" data-oid="' + esc(o.release_order_id) + '">' +
          esc(o.channel_name || o.channel_id) + " · " + esc(o.platform) + "</button>";
      }).join("") +
      '<div class="rc-client-panel" id="rcClientPanel">' + clientPanelHtml(active) + "</div>";
    host.querySelectorAll(".rc-tab").forEach(function (tab) {
      tab.addEventListener("click", function () {
        host.querySelectorAll(".rc-tab").forEach(function (t) { t.classList.remove("active"); });
        tab.classList.add("active");
        var oid = tab.getAttribute("data-oid");
        var order = orders.find(function (o) { return o.release_order_id === oid; });
        document.getElementById("rcClientPanel").innerHTML = clientPanelHtml(order || {});
      });
    });
  }

  function clientPanelHtml(order) {
    var qs =
      "from=release-order" +
      "&env_key=" + encodeURIComponent(order.env_key || state.envKey) +
      "&channel_id=" + encodeURIComponent(order.channel_id || "") +
      "&platform=" + encodeURIComponent(order.platform || "android") +
      (order.release_order_id ? "&release_order_id=" + encodeURIComponent(order.release_order_id) : "");
    var buildUrl =
      "/admin/projects/" + projectId + "/versions/" + encodeURIComponent(order.version_id || "") +
      "/build-config?" + qs;
    return (
      "<div><strong>VersionCode:</strong> " + esc(order.version_code || "暂无") +
      " · 状态: " + esc(statusLabel(order.status || "draft")) + "</div>" +
      '<p><a href="' + buildUrl + '" target="_blank" rel="noopener">展开编辑构建配置 →</a></p>'
    );
  }

  function renderExecPreview(batch) {
    var host = document.getElementById("rcExecPreview");
    if (!host) return;
    host.innerHTML = (batch.orders || []).map(function (o) {
      var plan = o.payload || {};
      var deploy = plan.server_coordinated_deploy || {};
      var coord = "";
      if (plan.deploy_server_with_client) {
        if (deploy.error) {
          coord = ' <span class="rc-coord rc-coord--fail">服务端: ' + esc(deploy.error) + "</span>";
        } else if (deploy.deploy_status) {
          coord = ' <span class="rc-coord rc-coord--ok">服务端: ' + esc(deploy.deploy_status) + "</span>";
        } else if (!deploy.skipped) {
          coord = ' <span class="rc-coord">服务端: 待部署</span>';
        }
      }
      var rollback = plan.server_coordinated_rollback;
      if (rollback && !rollback.skipped) {
        coord += rollback.ok
          ? ' <span class="rc-coord rc-coord--ok">联合回滚: ok</span>'
          : ' <span class="rc-coord rc-coord--fail">联合回滚: ' + esc(statusLabel(rollback.error || "failed")) + "</span>";
      }
      return '<div class="rc-preview-row"><strong>' + esc(o.channel_id) + "/" + esc(o.platform) +
        "</strong> → " + esc(o.release_order_id) + " · " + esc(statusLabel(o.status)) + coord + "</div>";
    }).join("") || '<div class="rc-empty">暂无</div>';
  }

  function renderReadiness(readiness) {
    var host = document.getElementById("rcReadiness");
    if (!host) return;
    if (!readiness || !readiness.lines) {
      host.innerHTML = '<div class="rc-empty">暂无批次</div>';
      return;
    }
    host.innerHTML = readiness.lines.map(function (line) {
      var fail = !line.ready;
      return '<div class="rc-readiness-item' + (fail ? " is-fail" : "") + '">' +
        "<span>" + esc(line.channel_name || line.channel_id) + " · " + esc(line.platform) + "</span>" +
        "<span>" + esc(statusLabel(line.status)) + (line.issues && line.issues.length ? " — " + esc(line.issues.join("; ")) : "") + "</span></div>";
    }).join("");
  }

  function renderNextAction(action) {
    var primary = document.getElementById("rcPrimaryAction");
    var secondary = document.getElementById("rcSecondaryActions");
    var failed = document.getElementById("rcFailedLines");
    if (!primary || !action) return;
    primary.textContent = (action.primary && action.primary.label) || "—";
    function restrict(button, action) {
      const reason = !writable ? "当前账号只读" :
        action.api_action === "build" && !canBuild ? "无构建权限" : action.reason || "";
      button.disabled = !action.api_action || action.disabled || !!reason;
      button.title = reason;
    }
    restrict(primary, action.primary || {});
    primary.dataset.apiAction = (action.primary && action.primary.api_action) || "";
    secondary.innerHTML = (action.more_actions || []).map(function (item) {
      return '<button type="button" class="rc-btn rc-secondary-btn" data-api-action="' + esc(item.api_action || "") + '">' +
        esc(item.label) + "</button>";
    }).join("");
    secondary.querySelectorAll(".rc-secondary-btn").forEach(function (btn, index) {
      restrict(btn, action.more_actions[index]);
      btn.addEventListener("click", function () {
        runBatchAction(btn.getAttribute("data-api-action"));
      });
    });
    var fails = action.failed_lines || [];
    if (failed) {
      failed.innerHTML = fails.length
        ? "<h3>失败/进行中 (" + fails.length + ")</h3>" + fails.map(function (f) {
            return "<div>" + esc(f.channel_id) + "/" + esc(f.platform) + " — " + esc(statusLabel(f.status)) + "</div>";
          }).join("")
        : "";
    }
  }

  function loadConsole() {
    var params = new URLSearchParams();
    if (state.envKey) params.set("env_key", state.envKey);
    const batchId = state.batch?.batch_id || qs.get("batch_id");
    if (batchId) params.set("batch_id", batchId);
    return api("/api/projects/" + projectId + "/release-console?" + params.toString()).then(function (data) {
      if (data.project_id !== projectId || (state.envKey && data.selected_env !== state.envKey)) {
        throw new Error("返回的项目或环境不一致，请刷新核实");
      }
      state.console = data;
      renderEnvSelect(data.env_defs || []);
      state.matrix = data.delivery_matrix || [];
      if (!state.envKey && data.selected_env) state.envKey = data.selected_env;
      var envSel = document.getElementById("rcEnvSelect");
      if (envSel && state.envKey) envSel.value = state.envKey;
      preselectFromQuery();
      renderMatrix();
      if (data.active_batch && data.active_batch.batch_id) {
        selectBatch(data.active_batch);
        return refreshBatchUi();
      }
    });
  }

  function preselectFromQuery() {
    var ch = qs.get("channel") || qs.get("channel_id") || "";
    var plat = qs.get("platform") || "android";
    if (ch) {
      var key = ch + ":" + plat.toLowerCase();
      state.selected[key] = true;
    }
  }

  function createBatch() {
    var lines = selectedLines();
    if (!lines.length) {
      toast("请至少选择一条交付线");
      return;
    }
    var versionId = qs.get("version_id") || "";
    var payload = {
      env_key: state.envKey,
      line_targets: lines.map(function (line) {
        return {
          channel_id: line.channel_id,
          platform: line.platform || "android",
          version_id: line.recommended_version_id || versionId,
        };
      }),
      shared_plan: readFormSharedPlan(),
      announcement: readAnnouncement(),
    };
    var missing = payload.line_targets.filter(function (t) { return !t.version_id; });
    if (missing.length) {
      actions.report("部分交付线缺少 VersionCode，请先在版本与管线中创建");
      return;
    }
    return api("/api/projects/" + projectId + "/release-batches", { method: "POST", body: payload })
      .then(function (batch) {
        selectBatch(batch);
        expandReleaseConfig();
        toast("发版批次已创建");
        return refreshBatchUi();
      });
  }

  function selectBatch(batch) {
    if (batch.env_key !== state.envKey || batch.project_id !== projectId) throw new Error("批次与当前环境不符");
    state.batch = batch;
    state.dirty = false;
    qs.delete("env");
    qs.set("env_key", state.envKey);
    qs.set("batch_id", batch.batch_id);
    history.replaceState({}, "", location.pathname + "?" + qs);
    fillFormFromBatch(batch);
  }

  function scheduleAutosave() {
    if (!writable || !state.batch) return;
    state.dirty = true;
    state.revision++;
    clearTimeout(state.autosaveTimer);
    state.autosaveTimer = setTimeout(() => saveBatchPlan().catch(actions.report), 800);
  }

  let saving;
  async function saveBatchPlan() {
    clearTimeout(state.autosaveTimer);
    while (saving) await saving;
    if (!state.dirty || !writable || !state.batch) return;
    const batch = state.batch;
    const revision = state.revision;
    saving = api("/api/projects/" + projectId + "/release-batches/" + batch.batch_id, {
      method: "PATCH",
      body: {env_key: state.envKey, updated_at: batch.updated_at,
        shared_plan: readFormSharedPlan(), announcement: readAnnouncement()},
    }).then(saved => {
      if (saved.batch_id !== batch.batch_id || saved.env_key !== state.envKey || saved.project_id !== projectId) {
        throw new Error("保存结果与当前批次不符，请核实");
      }
      state.batch = saved;
      state.dirty = state.revision !== revision;
      document.getElementById("rcFailure").hidden = true;
    });
    try {
      await saving;
    } finally {
      saving = null;
    }
  }

  function refreshBatchUi() {
    if (!state.batch || !state.batch.batch_id) return Promise.resolve();
    var bid = state.batch.batch_id;
    return Promise.all([
      api("/api/projects/" + projectId + "/release-batches/" + bid + "/readiness"),
      api("/api/projects/" + projectId + "/release-batches/" + bid + "/next-action"),
      api("/api/projects/" + projectId + "/release-batches/" + bid),
    ]).then(function (results) {
      renderReadiness(results[0]);
      renderNextAction(results[1]);
      selectBatch({...results[2], status: results[1].status});
    });
  }

  function runBatchAction(action, extraBody) {
    if (!state.batch || !state.batch.batch_id || !action) return;
    return actions.run(async () => {
      await saveBatchPlan();
      const batch = state.batch;
      const approval = await actions.askApproval(action, batch);
      if (!approval) return;
      actions.pending();
      const result = await api("/api/projects/" + projectId + "/release-batches/" + batch.batch_id + "/" + action, {
        method: "POST", body: {...extraBody, ...approval, env_key: state.envKey, updated_at: batch.updated_at},
      });
      await refreshBatchUi();
      actions.outcome(result);
    });
  }

  function bindEvents() {
    const afterSave = task => actions.run(async () => {
      await saveBatchPlan();
      return task();
    });
    document.getElementById("rcEnvSelect").addEventListener("change", function (ev) {
      const next = ev.target.value;
      ev.target.value = state.envKey;
      afterSave(() => location.assign(location.pathname + "?" + new URLSearchParams({env_key: next})));
    });
    document.getElementById("rcCreateBatchBtn").addEventListener("click", () => afterSave(createBatch));
    document.getElementById("rcRefreshBtn").addEventListener("click", () => afterSave(loadConsole));
    var expandBtn = document.getElementById("rcExpandConfigBtn");
    if (expandBtn) expandBtn.addEventListener("click", expandReleaseConfig);
    document.getElementById("rcPrimaryAction").addEventListener("click", function () {
      runBatchAction(this.dataset.apiAction || "");
    });
    document.getElementById("rcSelectAllLines").addEventListener("click", function () {
      state.matrix.forEach(function (line) { state.selected[lineKey(line)] = true; });
      renderMatrix();
    });
    document.getElementById("rcConfigBody").addEventListener("input", scheduleAutosave);
    window.addEventListener("beforeunload", function (ev) {
      if (state.dirty) {
        ev.preventDefault();
        ev.returnValue = "";
      }
    });
  }

  bindEvents();
  actions.run(loadConsole);
})();
