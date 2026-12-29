(function () {
  "use strict";

  var root = document.querySelector('[data-delivery-page="baas-gm"]');
  if (!root) return;

  var projectId = root.dataset.projectId || "";
  var serviceId = root.dataset.serviceId || "";
  var canEdit = root.dataset.canEdit === "true";
  var base = "/api/projects/" + encodeURIComponent(projectId) + "/baas/services/" + encodeURIComponent(serviceId) + "/gm";
  var activePane = "maintenance";
  var envKey = root.dataset.envKey;
  var activeView = activePane;
  var runtimeMessages = {};
  var auditSequence = 0;
  var navExpanded = null;
  const toast = (message, tone) => window.PortalUI.notify(message, tone || "info");
  const jsonField = window.BaasJsonField;
  const {NAV, COVERAGE} = window.BaasGmCatalog;

  function esc(s) {
    return String(s == null ? "" : s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/"/g, "&quot;");
  }

  async function api(path, opts) {
    opts = opts || {};
    var url = new URL(base + path, location.origin);
    url.searchParams.set("env_key", envKey);
    var d = await window.PortalUI.request(url, {
      ...opts, cache: "no-store", headers: { "Content-Type": "application/json", ...opts.headers }
    });
    if (!d || d.ok !== true || d.data == null) throw new Error("服务响应无效，请刷新核实");
    return d.data;
  }

  async function submitGm(button, path, options) {
    if (!canEdit || button.disabled || button.dataset.busy) throw new Error("当前不可提交");
    button.dataset.busy = "1";
    if (button.dataset.jsonGuard) button.dataset.jsonLocked = "1";
    button.disabled = true;
    try {
      return await api(path, options);
    } finally {
      delete button.dataset.busy;
      button.disabled = false;
      if (jsonField && button.dataset.jsonGuard) {
        delete button.dataset.jsonLocked;
        jsonField.refreshGuardedButtons(button);
      }
    }
  }

  function sectionContainsPane(sec, paneId) {
    return (sec.groups || []).some(function (g) {
      return (g.items || []).some(function (item) { return item.id === paneId; });
    });
  }

  function initNavExpanded() {
    if (navExpanded) return;
    navExpanded = {};
    NAV.forEach(function (sec) { navExpanded[sec.section] = false; });
  }

  /** 仅在切页时展开目标大类；手动折叠不会被强制弹回。 */
  function expandSectionForPane(paneId) {
    initNavExpanded();
    NAV.forEach(function (sec) {
      if (sectionContainsPane(sec, paneId)) navExpanded[sec.section] = true;
    });
  }

  function renderNav() {
    var host = document.getElementById("gmNav");
    if (!host) return;
    initNavExpanded();
    var html = "";
    NAV.forEach(function (sec, si) {
      var open = !!navExpanded[sec.section];
      html +=
        '<section class="baas-nav-section' +
        (si === 0 ? " is-first" : "") +
        (open ? " is-open" : " is-collapsed") +
        '" data-nav-sec="' + esc(sec.section) + '">' +
        '<button type="button" class="baas-nav-section-title" data-nav-toggle="' +
        esc(sec.section) + '" aria-expanded="' + (open ? "true" : "false") + '">' +
        '<span class="baas-nav-chevron" aria-hidden="true"></span>' +
        '<span class="baas-nav-section-label">' + esc(sec.section) + "</span>" +
        "</button>" +
        '<div class="baas-nav-section-body">';
      (sec.groups || []).forEach(function (g) {
        if (g.group) {
          html += '<div class="baas-nav-group">' + esc(g.group) + "</div>";
        }
        (g.items || []).forEach(function (item) {
          var cls = "baas-nav-item" + (item.id === (activeView === "history" ? "audit" : activeView) ? " is-active" : "");
          html +=
            '<button type="button" class="' + cls + '" data-pane="' + esc(item.id) + '">' +
            esc(item.label) + "</button>";
        });
      });
      html += "</div></section>";
    });
    host.innerHTML = html;
    host.querySelectorAll("[data-nav-toggle]").forEach(function (btn) {
      btn.onclick = function () {
        var key = btn.getAttribute("data-nav-toggle");
        initNavExpanded();
        navExpanded[key] = !navExpanded[key];
        renderNav();
      };
    });
    host.querySelectorAll("[data-pane]").forEach(function (btn) {
      btn.onclick = function () { switchPane(btn.getAttribute("data-pane")); };
    });
  }

  function runtimeMode(broadcast) {
    document.getElementById("gmRuntimeTitle").textContent = broadcast ? "维护广播" : "网关管理";
    document.getElementById("gmRuntimeHint").textContent = broadcast
      ? "仅向在线玩家发送通知。不改变写入权限或网关状态。"
      : "停止网关将通知在线玩家断线，不改变服务写入权限。";
    document.getElementById("gmGsLabel").textContent = broadcast ? "广播内容" : "断线通知";
    document.getElementById("gmGsMaintBtn").hidden = !broadcast;
    ["gmGsTarget", "gmGsKickBtn", "gmGsStopBtn"].forEach(function (id) {
      document.getElementById(id).hidden = broadcast;
    });
    const message = document.getElementById("gmGsMessage");
    message.value = runtimeMessages[activeView] ?? message.defaultValue;
  }

  function switchPane(id) {
    if (activePane === "gameserver") runtimeMessages[activeView] = document.getElementById("gmGsMessage").value;
    activeView = id || "overview";
    activePane = activeView === "broadcast" ? "gameserver" : activeView === "history" ? "audit" : activeView;
    if (activePane === "telemetry") activePane = "ops-overview";
    var maintenance = activePane === "maintenance";
    root.querySelector(".gm-project").open = false;
    root.querySelector(".baas-layout").hidden = maintenance;
    document.getElementById("gmMaintenance").hidden = !maintenance;
    document.getElementById("gmSuccess").hidden = true;
    root.querySelectorAll(".gm-tabs button").forEach(function (button) {
      if (button.dataset.gmView === (activeView === "history" ? "audit" : activeView)) button.setAttribute("aria-current", "page");
      else button.removeAttribute("aria-current");
    });
    document.getElementById("gmTitle").textContent = maintenance ? "服务维护 · 所有玩家" : "GM 运维控制台";
    if (activePane === "gameserver") runtimeMode(activeView === "broadcast");
    expandSectionForPane(activePane);
    renderNav();
    document.querySelectorAll(".baas-gm-pane").forEach(function (p) {
      p.classList.toggle("is-active", p.getAttribute("data-pane") === activePane);
    });
    var loaders = {
      overview: loadDashboard, players: () => loadPlayers(document.getElementById("gmPlayerSearch").value),
      gifts: loadGifts, moderation: loadBans, announce: loadAnnouncements, activities: loadActivities,
      templates: loadTemplates, audit: loadAudit, retention: afkPanel && afkPanel.loadRetention
    };
    const report = e => toast(e.message, "error");
    if (loaders[activePane]) loaders[activePane]().catch(report);
    if (opsInfra) {
      opsInfra.onPane(activePane).catch(report);
    }
    if (opsAnalytics) {
      opsAnalytics.onPane(activePane).catch(report);
    }
    if (runtimePanel) {
      runtimePanel.onPane(activePane).catch(report);
    }
  }

  function renderCoverage() {
    var host = document.getElementById("gmCoverageGrid");
    if (!host) return;
    host.innerHTML = COVERAGE.map(function (c) {
      var cls = c.status === "done" ? "is-done" : (c.status === "bridge" ? "" : "is-pending");
      var tag = c.status === "done" ? '<span class="baas-tag baas-tag--ok">已覆盖</span>'
        : (c.status === "bridge" ? '<span class="baas-tag baas-tag--bridge">GameServer</span>' : '<span class="baas-tag baas-tag--todo">待补</span>');
      return '<article class="baas-gap-card ' + cls + '"><h3>' + esc(c.title) + " " + tag + "</h3><p>" + esc(c.note) + "</p></article>";
    }).join("");
  }

  async function loadDashboard() {
    var d = await api("/dashboard");
    var kpi = document.getElementById("baasGmKpis");
    var ov = document.getElementById("gmOverviewStats");
    var chips =
      '<span class="baas-kpi-chip">玩家 <b>' + esc(d.player_count) + "</b></span>" +
      '<span class="baas-kpi-chip">未读邮件 <b>' + esc(d.unread_mail_count) + "</b></span>" +
      '<span class="baas-kpi-chip">兑换码 <b>' + esc(d.gift_code_count) + "</b></span>" +
      '<span class="baas-kpi-chip">活动 <b>' + esc(d.activity_count || 0) + "</b></span>";
    var rs = d.room_stats || {};
    if (rs.total != null) {
      chips += '<span class="baas-kpi-chip">房间 <b>' + esc(rs.total) + "</b></span>" +
        '<span class="baas-kpi-chip">对战中 <b>' + esc(rs.active || 0) + "</b></span>";
    }
    if (kpi) kpi.innerHTML = chips;
    if (ov) ov.innerHTML = chips;
    var annHost = document.getElementById("gmOverviewAnnounce");
    if (annHost) {
      var anns = d.announcements || [];
      annHost.innerHTML = anns.length
        ? anns.map(function (a) {
          return '<div class="baas-list-row"><div><div>' + esc(a.title) + '</div><div class="meta">' + esc(a.display_type || "login") + " · " + esc(a.updated_at) + "</div></div></div>";
        }).join("")
        : '<div class="baas-list-row"><span>暂无公告</span></div>';
    }
  }

  let searchSequence = 0;
  let detailSequence = 0;

  async function loadPlayers(q) {
    const sequence = ++searchSequence;
    detailSequence++;
    document.getElementById("gmPlayerDetail").classList.add("is-hidden");
    document.getElementById("gmPlayerList").textContent = "正在查询…";
    const rows = await api("/players?q=" + encodeURIComponent(q || "") + "&limit=50").catch(error => {
      if (sequence === searchSequence) document.getElementById("gmPlayerList").textContent = "查询失败，请重试";
      throw error;
    });
    if (sequence !== searchSequence) return;
    var host = document.getElementById("gmPlayerList");
    if (!host) return;
    host.innerHTML = rows.length
      ? rows.map(function (p) {
        return '<div class="baas-list-row"><div><div><b>' + esc(p.display_name || p.player_id) + "</b></div><div class=\"meta\">" + esc(p.player_id) + "</div></div>" +
          '<div class="actions">' +
          '<button type="button" class="pm-btn pm-btn--ghost" data-act="detail" data-pid="' + esc(p.player_id) + '">详情</button>' +
          (canEdit ? '<button type="button" class="pm-btn pm-btn--ghost" data-act="mail" data-pid="' + esc(p.player_id) + '">发邮件</button>' : "") +
          "</div></div>";
      }).join("")
      : '<div class="baas-list-row"><span>暂无玩家</span></div>';
    host.querySelectorAll("[data-act]").forEach(function (btn) {
      btn.onclick = function () {
        var pid = btn.getAttribute("data-pid");
        if (btn.getAttribute("data-act") === "mail") {
          switchPane("mail");
          document.getElementById("gmMailPlayers").value = pid;
        } else {
          showPlayer(pid).catch(e => toast(e.message, "error"));
        }
      };
    });
  }

  async function showPlayer(pid) {
    const sequence = ++detailSequence;
    document.getElementById("gmPlayerDetail").classList.add("is-hidden");
    var d = await api("/players/" + encodeURIComponent(pid));
    if (sequence !== detailSequence) return;
    var box = document.getElementById("gmPlayerDetail");
    if (!box) return;
    box.classList.remove("is-hidden");
    var profile = d.profile || d.player || d || {};
    const walletRows = d.wallets.map(row =>
      '<tr><td>' + esc(row.currency_id) + "</td><td>" + esc(row.balance) + "</td></tr>"
    ).join("");
    const mailN = d.unread_mail_count ?? "—";
    box.innerHTML =
      '<div class="baas-detail-grid">' +
      '<div class="baas-detail-block"><div class="lab">玩家</div><div class="val">' +
      esc(profile.display_name || d.display_name || pid) + "</div>" +
      '<div class="meta">' + esc(d.player_id || pid) + "</div></div>" +
      '<div class="baas-detail-block"><div class="lab">未读邮件</div><div class="val">' + esc(mailN) + "</div></div>" +
      '<div class="baas-detail-block"><div class="lab">禁言至</div><div class="val">' +
      esc(profile.mute_until || d.mute_until || "—") + "</div></div>" +
      "</div>" +
      (walletRows
        ? '<table class="baas-ops-table" style="margin-top:10px"><thead><tr><th>货币</th><th>余额</th></tr></thead><tbody>' +
          walletRows + "</tbody></table>"
        : "") +
      '<details class="baas-raw-details"><summary>原始数据</summary><pre class="baas-pre">' +
      esc(JSON.stringify(d, null, 2)) + "</pre></details>";
  }

  async function loadBans() {
    var d = await api("/bans");
    var host = document.getElementById("gmBanList");
    if (!host) return;
    var lines = (d.player_bans || []).map(function (r) {
      return '<div class="baas-list-row"><div><div>账号 ' + esc(r.player_id) + '</div><div class="meta">' + esc(r.reason) + " · 至 " + esc(r.expires_at || "永久") + "</div></div>" +
        (canEdit ? '<div class="actions"><button type="button" class="pm-btn pm-btn--ghost" data-unban-player="' + esc(r.player_id) + '">解封</button></div>' : "") + "</div>";
    }).concat((d.ip_bans || []).map(function (r) {
      return '<div class="baas-list-row"><div><div>IP ' + esc(r.ip_pattern) + '</div><div class="meta">' + esc(r.reason) + "</div></div>" +
        (canEdit ? '<div class="actions"><button type="button" class="pm-btn pm-btn--ghost" data-unban-ip="' + esc(r.ip_pattern) + '">解封</button></div>' : "") + "</div>";
    }));
    if ((d.mutes || []).length) {
      lines = lines.concat((d.mutes || []).map(function (r) {
        return '<div class="baas-list-row"><div><div>禁言 ' + esc(r.player_id) + '</div><div class="meta">至 ' + esc(r.mute_until || "") + " · " + esc(r.reason || "") + "</div></div>" +
          (canEdit ? '<div class="actions"><button type="button" class="pm-btn pm-btn--ghost" data-unmute="' + esc(r.player_id) + '">解除</button></div>' : "") + "</div>";
      }));
    }
    host.innerHTML = lines.join("") || '<div class="baas-list-row"><span>暂无封禁记录</span></div>';
    host.querySelectorAll("[data-unban-player]").forEach(function (btn) {
      btn.onclick = function () {
        api("/bans", { method: "DELETE", body: JSON.stringify({ player_id: btn.getAttribute("data-unban-player") }) })
          .then(function () { loadBans(); toast("已解封", "success"); })
          .catch(function (e) { toast(e.message, "error"); });
      };
    });
    host.querySelectorAll("[data-unban-ip]").forEach(function (btn) {
      btn.onclick = function () {
        api("/bans", { method: "DELETE", body: JSON.stringify({ ip_pattern: btn.getAttribute("data-unban-ip") }) })
          .then(function () { loadBans(); toast("已解封 IP", "success"); })
          .catch(function (e) { toast(e.message, "error"); });
      };
    });
    host.querySelectorAll("[data-unmute]").forEach(function (btn) {
      btn.onclick = function () {
        api("/mutes", { method: "DELETE", body: JSON.stringify({ player_id: btn.getAttribute("data-unmute") }) })
          .then(function () { loadBans(); toast("已解除禁言", "success"); })
          .catch(function (e) { toast(e.message, "error"); });
      };
    });
  }

  async function loadGifts() {
    var rows = await api("/gift-codes");
    var host = document.getElementById("gmGiftList");
    if (!host) return;
    host.innerHTML = rows.map(function (r) {
      return '<div class="baas-list-row"><div><div>' + esc(r.code) + " · " + esc(r.code_type || "shared") + '</div><div class="meta">已用 ' + esc(r.use_count) + " / " + esc(r.max_uses || "∞") + "</div></div></div>";
    }).join("") || '<div class="baas-list-row"><span>暂无兑换码</span></div>';
  }

  async function loadAnnouncements() {
    var rows = await api("/announcements");
    var host = document.getElementById("gmAnnList");
    if (!host) return;
    host.innerHTML = rows.map(function (r) {
      return '<div class="baas-list-row"><div><div>' + esc(r.title) + '</div><div class="meta">' + esc(r.display_type || "login") + " · P" + esc(r.priority) + "</div></div></div>";
    }).join("") || '<div class="baas-list-row"><span>暂无公告</span></div>';
  }

  async function loadActivities() {
    var rows = await api("/activities");
    var host = document.getElementById("gmActList");
    if (!host) return;
    host.innerHTML = rows.map(function (r) {
      return '<div class="baas-list-row"><div><div>' + esc(r.title) + '</div><div class="meta">' + esc(r.activity_type) + " · " + esc(r.starts_at) + " ~ " + esc(r.ends_at) + "</div></div></div>";
    }).join("") || '<div class="baas-list-row"><span>暂无活动</span></div>';
  }

  async function loadLb() {
    var bid = document.getElementById("gmBoardId").value.trim() || "default";
    var rows = await api("/leaderboards/" + encodeURIComponent(bid));
    var host = document.getElementById("gmLbList");
    if (!host) return;
    host.innerHTML = rows.map(function (r, i) {
      return '<div class="baas-list-row"><div>#' + (i + 1) + " " + esc(r.display_name || r.player_id) + '</div><div>' + esc(r.score) + "</div></div>";
    }).join("") || '<div class="baas-list-row"><span>暂无数据</span></div>';
  }

  async function loadTemplates() {
    var rows = await api("/mail-templates");
    var host = document.getElementById("gmTplList");
    if (!host) return;
    host.innerHTML = rows.map(function (r) {
      return '<div class="baas-list-row"><div><div>' + esc(r.title) + '</div><div class="meta">' + esc(r.template_id) + " · " + esc(r.updated_at || "") + '</div></div>' +
        (canEdit ? '<div class="actions"><button type="button" class="pm-btn pm-btn--ghost" data-use-tpl="' + esc(r.template_id) + '">套用</button>' +
        '<button type="button" class="pm-btn pm-btn--ghost" data-del-tpl="' + esc(r.template_id) + '">删除</button></div>' : "") + "</div>";
    }).join("") || '<div class="baas-list-row"><span>暂无模板</span></div>';
    host.querySelectorAll("[data-use-tpl]").forEach(function (btn) {
      btn.onclick = function () {
        var id = btn.getAttribute("data-use-tpl");
        var tpl = rows.find(function (x) { return x.template_id === id; });
        if (!tpl) return;
        switchPane("mail");
        document.getElementById("gmMailTitle").value = tpl.title || "";
        document.getElementById("gmMailBody").value = tpl.body || "";
        document.getElementById("gmMailLinks").value = JSON.stringify(tpl.body_links || [], null, 2);
        if (jsonField) jsonField.validate(document.getElementById("gmMailLinks"));
        toast("已套用模板", "success");
      };
    });
    host.querySelectorAll("[data-del-tpl]").forEach(function (btn) {
      btn.onclick = function () {
        api("/mail-templates", { method: "DELETE", body: JSON.stringify({ template_id: btn.getAttribute("data-del-tpl") }) })
          .then(function () { loadTemplates(); toast("已删除", "success"); })
          .catch(function (e) { toast(e.message, "error"); });
      };
    });
  }

  async function loadAudit() {
    if (activePane !== "audit") return;
    const sequence = ++auditSequence;
    const history = activeView === "history";
    const host = document.getElementById("gmAuditList");
    host.closest(".baas-gm-pane").querySelector("h2").textContent = history ? "维护记录" : "GM 审计日志";
    host.textContent = "加载中…";
    try {
      const rows = await api(history ? "/maintenance/audit" : "/audit?limit=80");
      if (sequence !== auditSequence) return;
      host.innerHTML = rows.map(function (r) {
        let action = r.action, detail = r.details;
        if (history) {
          action = r.enabled === r.was_enabled ? "更新维护设置" : r.enabled ? "暂停所有玩家写入" : "恢复所有玩家写入";
          detail = `${serviceId} · ${r.env_key} · 操作原因：${r.reason}`;
        }
        return '<div class="baas-list-row"><div><div>' + esc(action) + " · " + esc(r.user || "") + '</div><div class="meta">' + esc(r.timestamp) + " · " + esc(detail || "") + "</div></div></div>";
      }).join("") || '<div class="baas-list-row"><span>暂无审计记录</span></div>';
    } catch (error) {
      if (sequence === auditSequence) host.textContent = `读取失败：${error.message}，请点击刷新。`;
    }
  }

  function initJsonGuards() {
    if (!jsonField) return;
    // Binding a textarea immediately revalidates its submit button.
    // Preserve access control before the first validation can enable it.
    root.querySelectorAll("[data-json-guard]").forEach(function (btn) {
      if (!canEdit || btn.disabled) {
        btn.dataset.jsonLocked = "1";
        btn.disabled = true;
      }
    });
    jsonField.bindScope(root);
  }

  function bindActions() {
    initJsonGuards();
    root.querySelectorAll("[data-gm-view]").forEach(function (btn) {
      btn.onclick = () => switchPane(btn.dataset.gmView);
    });
    const project = root.querySelector(".gm-project");
    document.addEventListener("click", e => { if (!project.contains(e.target)) project.open = false; });
    project.onkeydown = e => {
      if (e.key === "Escape") { project.open = false; project.querySelector("summary").focus(); }
    };
    document.getElementById("gmCopyServiceId").onclick = async function () {
      try {
        await navigator.clipboard.writeText(serviceId);
        toast("已复制服务 ID", "success");
      } catch {
        toast("无法访问剪贴板，请手动复制服务 ID", "error");
      }
    };
    document.getElementById("gmPlayerSearchBtn").onclick = function () {
      loadPlayers(document.getElementById("gmPlayerSearch").value).catch(function (e) { toast(e.message, "error"); });
    };
    document.getElementById("gmLbLoadBtn").onclick = function () { loadLb().catch(function (e) { toast(e.message, "error"); }); };
    document.getElementById("gmCsLoadBtn").onclick = function () {
      var pid = document.getElementById("gmCsPlayer").value.trim();
      var key = document.getElementById("gmCsKey").value.trim();
      var path = "/cloudsave/" + encodeURIComponent(pid) + (key ? "/" + encodeURIComponent(key) : "");
      api(path).then(function (d) {
        var out = document.getElementById("gmCsOut");
        if (!out) return;
        var keys = d.keys || d.items || [];
        if (Array.isArray(keys) && keys.length && !key) {
          out.innerHTML =
            '<table class="baas-ops-table"><thead><tr><th>Key</th><th>更新</th></tr></thead><tbody>' +
            keys.map(function (k) {
              var kid = typeof k === "string" ? k : (k.key || k.name || "");
              var ts = typeof k === "string" ? "" : (k.updated_at || k.ts || "");
              return "<tr><td>" + esc(kid) + "</td><td>" + esc(ts || "—") + "</td></tr>";
            }).join("") +
            "</tbody></table>" +
            '<details class="baas-raw-details"><summary>原始数据</summary><pre class="baas-pre">' +
            esc(JSON.stringify(d, null, 2)) + "</pre></details>";
        } else {
          var payload = d.value != null ? d.value : (d.data != null ? d.data : d);
          out.innerHTML =
            '<div class="baas-detail-grid">' +
            '<div class="baas-detail-block"><div class="lab">玩家</div><div class="val">' + esc(pid) + "</div></div>" +
            '<div class="baas-detail-block"><div class="lab">Key</div><div class="val">' + esc(key || d.key || "—") + "</div></div>" +
            "</div>" +
            '<pre class="baas-pre" style="margin-top:10px">' + esc(JSON.stringify(payload, null, 2)) + "</pre>";
        }
      }).catch(function (e) { toast(e.message, "error"); });
    };
    if (!canEdit) return;
    document.getElementById("gmMailSendBtn").onclick = async function () {
      var pane = document.querySelector('.baas-gm-pane[data-pane="mail"]');
      try {
        if (jsonField) jsonField.requireScope(pane);
      } catch (e) { toast(e.message, "error"); return; }
      var raw = document.getElementById("gmMailPlayers").value.trim();
      var body = { title: document.getElementById("gmMailTitle").value, body: document.getElementById("gmMailBody").value };
      var links = jsonField
        ? jsonField.parse(document.getElementById("gmMailLinks"))
        : JSON.parse(document.getElementById("gmMailLinks").value.trim() || "null");
      if (links != null) body.body_links = links;
      if (raw) body.player_ids = raw.split(/[,，\s]+/).filter(Boolean);
      if (!raw) {
        if (this.dataset.confirming) return;
        this.dataset.confirming = "1";
        try {
          const answer = await window.PortalUI.confirmAction({
            title: "确认全服发送", message: "当前服务的所有玩家都会收到这封邮件。",
            details: {"服务 ID": serviceId, "环境": envKey, "标题": body.title || "系统邮件"},
            action: "发送邮件", acknowledgement: "我已核对服务、环境和收件范围"
          });
          if (!answer) return;
        } finally {
          delete this.dataset.confirming;
        }
      }
      submitGm(this, "/mail/broadcast", { method: "POST", body: JSON.stringify(body) }).then(function (d) {
        toast("已发送 " + d.sent_count + " 封", "success");
      }).catch(function (e) { toast(e.message, "error"); });
    };
    document.getElementById("gmBanBtn").onclick = function () {
      var playerId = document.getElementById("gmBanPlayer").value.trim();
      var ip = document.getElementById("gmBanIp").value.trim();
      var payload = {
        reason: document.getElementById("gmBanReason").value.trim(),
        expires_at: document.getElementById("gmBanExpires").value.trim()
      };
      if (ip) payload.ip_pattern = ip; else payload.player_id = playerId;
      api("/bans", { method: "POST", body: JSON.stringify(payload) }).then(function () {
        loadBans(); toast("封禁已生效", "success");
      }).catch(function (e) { toast(e.message, "error"); });
    };
    document.getElementById("gmMuteBtn").onclick = function () {
      var pid = document.getElementById("gmBanPlayer").value.trim();
      if (!pid) { toast("请填写玩家 ID", "error"); return; }
      api("/mutes", {
        method: "POST",
        body: JSON.stringify({
          player_id: pid,
          hours: Number(document.getElementById("gmMuteHours").value || 0),
          reason: document.getElementById("gmBanReason").value.trim()
        })
      }).then(function () { loadBans(); toast("禁言已更新", "success"); })
        .catch(function (e) { toast(e.message, "error"); });
    };
    document.getElementById("gmAnnSaveBtn").onclick = function () {
      api("/announcements", {
        method: "POST",
        body: JSON.stringify({
          title: document.getElementById("gmAnnTitle").value.trim(),
          body: document.getElementById("gmAnnBody").value.trim(),
          display_type: document.getElementById("gmAnnDisplay").value,
          priority: Number(document.getElementById("gmAnnPriority").value || 0),
          status: "published"
        })
      }).then(function () { loadAnnouncements(); loadDashboard(); toast("公告已发布", "success"); })
        .catch(function (e) { toast(e.message, "error"); });
    };
    document.getElementById("gmActSaveBtn").onclick = function () {
      var pane = document.querySelector('.baas-gm-pane[data-pane="activities"]');
      try {
        if (jsonField) jsonField.requireScope(pane);
      } catch (e) { toast(e.message, "error"); return; }
      var gates = jsonField.parse(document.getElementById("gmActGates"));
      var payload = jsonField.parse(document.getElementById("gmActPayload"));
      submitGm(this, "/activities", {
        method: "POST",
        body: JSON.stringify({
          title: document.getElementById("gmActTitle").value.trim(),
          activity_type: document.getElementById("gmActType").value.trim(),
          starts_at: document.getElementById("gmActStart").value.trim(),
          ends_at: document.getElementById("gmActEnd").value.trim(),
          gates: gates,
          payload: payload,
          status: "published"
        })
      }).then(function () {
        toast("活动已发布", "success");
        Promise.all([loadActivities(), loadDashboard()]).catch(() => toast("活动已发布，列表刷新失败", "error"));
      })
        .catch(function (e) { toast(e.message, "error"); });
    };
    document.getElementById("gmWalletBtn").onclick = function () {
      submitGm(this, "/wallet", {
        method: "POST",
        body: JSON.stringify({
          player_id: document.getElementById("gmWalletPlayer").value.trim(),
          currency_id: document.getElementById("gmWalletCurrency").value.trim(),
          delta: Number(document.getElementById("gmWalletDelta").value),
          reason: document.getElementById("gmWalletReason").value.trim()
        })
      }).then(function (d) { toast("余额: " + d.balance, "success"); }).catch(function (e) { toast(e.message, "error"); });
    };
    document.getElementById("gmGiftSaveBtn").onclick = function () {
      var pane = document.querySelector('[data-pane="gifts"]');
      try {
        if (jsonField) jsonField.requireScope(pane);
      } catch (e) { toast(e.message, "error"); return; }
      var rewards = jsonField.parse(document.getElementById("gmGiftRewards"));
      api("/gift-codes", {
        method: "POST",
        body: JSON.stringify({
          code: document.getElementById("gmGiftCode").value.trim(),
          code_type: document.getElementById("gmGiftType").value,
          assigned_player_id: document.getElementById("gmGiftPlayer").value.trim(),
          max_uses: Number(document.getElementById("gmGiftMax").value),
          per_player_limit: Number(document.getElementById("gmGiftPerPlayer").value),
          expires_at: document.getElementById("gmGiftExpires").value.trim(),
          rewards: rewards
        })
      }).then(function () { loadGifts(); toast("已保存", "success"); }).catch(function (e) { toast(e.message, "error"); });
    };
    document.getElementById("gmLbResetBtn").onclick = function () {
      if (!confirm("确认清空榜单？")) return;
      var bid = document.getElementById("gmBoardId").value.trim() || "default";
      api("/leaderboards/" + encodeURIComponent(bid), { method: "DELETE" }).then(function () { loadLb(); toast("已清空", "success"); })
        .catch(function (e) { toast(e.message, "error"); });
    };
    var itemBtn = document.getElementById("gmItemGrantBtn");
    if (itemBtn) itemBtn.onclick = function () {
      var pane = document.querySelector('[data-pane="items"]');
      try {
        if (jsonField) jsonField.requireScope(pane);
      } catch (e) { toast(e.message, "error"); return; }
      var items = jsonField.parse(document.getElementById("gmItemJson"));
      api("/grant-items", {
        method: "POST",
        body: JSON.stringify({
          player_id: document.getElementById("gmItemPlayer").value.trim(),
          title: document.getElementById("gmItemTitle").value.trim(),
          body: document.getElementById("gmItemBody").value.trim(),
          items: items
        })
      }).then(function () { toast("道具邮件已发送", "success"); loadAudit(); })
        .catch(function (e) { toast(e.message, "error"); });
    };
    var tplBtn = document.getElementById("gmTplSaveBtn");
    if (tplBtn) tplBtn.onclick = function () {
      var pane = document.querySelector('[data-pane="templates"]');
      try {
        if (jsonField) jsonField.requireScope(pane);
      } catch (e) { toast(e.message, "error"); return; }
      var attachments = jsonField.parse(document.getElementById("gmTplAttachments"));
      var links = jsonField.parse(document.getElementById("gmTplLinks"));
      api("/mail-templates", {
        method: "POST",
        body: JSON.stringify({
          template_id: document.getElementById("gmTplId").value.trim(),
          title: document.getElementById("gmTplTitle").value.trim(),
          body: document.getElementById("gmTplBody").value.trim(),
          attachments: attachments,
          body_links: links
        })
      }).then(function () { loadTemplates(); toast("模板已保存", "success"); })
        .catch(function (e) { toast(e.message, "error"); });
    };
    var auditBtn = document.getElementById("gmAuditRefreshBtn");
    if (auditBtn) auditBtn.onclick = function () { loadAudit().catch(function (e) { toast(e.message, "error"); }); };
    if (runtimePanel) runtimePanel.bind();

    if (afkPanel) afkPanel.bind();
    if (opsInfra) opsInfra.bind();
    if (opsAnalytics) opsAnalytics.bind();

  }

  var opsInfra = window.BaasGmOpsInfra
    ? window.BaasGmOpsInfra.create({
        api: api,
        toast: toast,
        scope: {project_id: projectId, service_id: serviceId, env_key: envKey},
        canEdit: canEdit,
        onAudit: function () { loadAudit().catch(function () {}); }
      })
    : null;

  var opsAnalytics = window.BaasGmOpsAnalytics
    ? window.BaasGmOpsAnalytics.create({
        api: api,
        toast: toast,
        canEdit: canEdit,
        switchPane: switchPane
      })
    : null;

  var afkPanel = window.BaasGmAfkRetention
    ? window.BaasGmAfkRetention.create({
        api: api,
        toast: toast,
        canEdit: canEdit,
        esc: esc,
        onAudit: function () { loadAudit().catch(function () {}); }
      })
    : null;

  var runtimePanel = window.BaasGmRuntime
    ? window.BaasGmRuntime.create({
        serviceId, envKey,
        api: api,
        toast: toast,
        canEdit: canEdit,
        onAudit: function () { loadAudit().catch(function () {}); }
      })
    : null;

  renderCoverage();
  bindActions();
  switchPane("maintenance");
})();
