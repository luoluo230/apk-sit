(function () {
  "use strict";

  var root = document.querySelector('[data-delivery-page="settings"]');
  if (!root) return;

  var projectId = root.dataset.projectId || "";
  var tab = new URLSearchParams(location.search).get("tab") || "members";
  if (["members", "architecture", "delivery"].indexOf(tab) < 0) tab = "members";

  var toast = window.PortalUI.notify;

  function esc(text) {
    return String(text == null ? "" : text)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/"/g, "&quot;");
  }

  function showPanel() {
    root.querySelectorAll("[data-settings-panel]").forEach(function (panel) {
      var on = panel.getAttribute("data-settings-panel") === tab;
      panel.hidden = !on;
    });
    root.querySelectorAll("[data-settings-tab]").forEach(function (btn) {
      var on = btn.getAttribute("data-settings-tab") === tab;
      btn.classList.toggle("is-active", on);
    });
  }

  async function loadServerMode() {
    var response = await fetch("/api/projects/" + encodeURIComponent(projectId) + "/server-mode", { credentials: "same-origin" });
    var data = await response.json();
    if (!response.ok || data.error) throw new Error(data.error || "加载失败");
    var row = data.data || {};
    var sel = document.getElementById("settingsServerMode");
    var hint = document.getElementById("settingsCasualHint");
    var mode = row.server_mode === "casual_baas" ? "casual_baas" : "topology";
    if (sel) {
      sel.value = mode;
      sel.disabled = true;
    }
    if (hint) hint.hidden = mode !== "casual_baas";
    var topoHint = document.getElementById("settingsTopologyHint");
    if (topoHint) topoHint.hidden = mode === "casual_baas";
    var capBlock = document.getElementById("settingsCapacityBlock");
    if (capBlock) capBlock.hidden = mode !== "casual_baas";
    if (mode === "casual_baas") {
      try {
        var tr = await fetch("/api/projects/" + encodeURIComponent(projectId) + "/capacity-tier", { credentials: "same-origin" });
        var tj = await tr.json();
        var td = (tj && tj.data) || {};
        var tierEl = document.getElementById("settingsCapacityTier");
        var recEl = document.getElementById("settingsCapacityRecommend");
        if (tierEl) tierEl.textContent = td.capacity_tier || "S";
        var profile = td.profile || {};
        var rec = profile.recommend || {};
        if (recEl) {
          recEl.textContent = [
            "CCU 目标 ≤ " + (profile.ccu_target || "—"),
            "API: " + (rec.api || "—"),
            "PostgreSQL: " + (rec.postgres || "—"),
            "Redis: " + (rec.redis || "—"),
            "Compose: " + (rec.compose_hint || "—")
          ].join("\n");
        }
      } catch (e) { /* ignore */ }
    }
  }

  async function saveServerMode() {
    toast("服务器类型在创建项目时已锁定，不可更改", "error");
  }

  var list = document.getElementById("settingsMemberList");
  var form = document.getElementById("settingsInviteForm");
  var input = document.getElementById("settingsInviteUsername");
  var members = [];
  var busy = false;
  var editable = false;

  function memberRow(member) {
    var name = esc(member.username);
    var owner = member.role === "owner";
    var role = owner ? '<b class="settings-owner">负责人</b>' : member.role_label;
    var action = owner ? "受保护" : "只读";
    if (editable && !owner) {
      role = '<select data-member-role aria-label="' + name + ' 的角色" data-username="' + name + '">' +
        '<option value="editor"' + (member.role === "editor" ? " selected" : "") + '>编辑者</option>' +
        '<option value="viewer"' + (member.role === "viewer" ? " selected" : "") + '>查看者</option></select>';
      action = '<button type="button" data-member-remove data-username="' + name +
        '" aria-label="移除 ' + name + '">移除</button>';
    }
    var avatar = esc(Array.from(member.username)[0].toUpperCase());
    return '<tr><td><b class="settings-person"><span aria-hidden="true">' + avatar + '</span>' +
      '<bdi>' + name + '</bdi></b></td><td>' + esc(window.__settingsProject.name || projectId) +
      '</td><td>' + role + '</td><td>' + action + '</td></tr>';
  }

  function renderMembers() {
    var query = input.value.trim().toLowerCase();
    var rows = members.filter(function (member) { return member.username.toLowerCase().includes(query); });
    if (!rows.length) {
      list.innerHTML = '<p class="settings-message">' + (query ? "没有匹配的成员" : "暂无项目成员") + '</p>';
      return;
    }
    list.innerHTML = '<table aria-label="项目成员"><thead><tr><th>成员</th><th>所属项目</th><th>角色</th>' +
      '<th>操作</th></tr></thead><tbody>' + rows.map(memberRow).join("") + '</tbody></table>';
  }

  function lockControls(locked) {
    form.querySelectorAll("button, input, select").forEach(function (el) { el.disabled = locked; });
    list.querySelectorAll("button, select").forEach(function (el) { el.disabled = locked; });
  }

  async function saveMember(username, role, previous) {
    var payload = {id: projectId, member_change: {username, role, previous}};
    var response = await fetch("/admin/projects/update", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      credentials: "same-origin",
      body: JSON.stringify(payload),
    });
    var data = await response.json();
    if (!response.ok || data.error) throw new Error(data.error || "保存失败");
    if (!previous) input.value = "";
  }

  async function loadProject() {
    var response = await fetch("/admin/projects/get/" + encodeURIComponent(projectId) + "?view=members", { credentials: "same-origin" });
    var data = await response.json();
    if (!response.ok || data.error) throw new Error(data.error || "加载项目失败");
    var project = data.project || data;
    editable = project.can_edit === true && root.dataset.canEdit === "1";
    form.querySelectorAll("button, select").forEach(function (el) { el.hidden = !editable; });
    members = [];
    var seen = new Set();
    function append(username, role, roleLabel) {
      var user = String(username || "").trim();
      if (!user || seen.has(user)) return;
      seen.add(user);
      members.push({ username: user, role: role, role_label: roleLabel });
    }
    append(project.created_by, "owner", "项目负责人");
    (project.editors || []).forEach(function (u) { append(u, "editor", "编辑者"); });
    (project.viewers || []).forEach(function (u) {
      if ((project.editors || []).indexOf(u) >= 0) return;
      append(u, "viewer", "查看者");
    });
    window.__settingsProject = project;
    renderMembers();
  }

  async function inviteMember() {
    var roleSelect = document.getElementById("settingsInviteRole");
    if (!input || !roleSelect) return;
    var username = String(input.value || "").trim();
    var role = String(roleSelect.value || "viewer");
    if (!username) {
      toast("请输入用户名", "error");
      return;
    }
    var project = window.__settingsProject;
    if (!project) return toast("请先加载项目", "error");
    if (project.created_by === username || [...(project.editors || []), ...(project.viewers || [])].includes(username)) {
      return toast("该用户已是项目成员", "error");
    }
    await saveMember(username, role, "");
    toast("成员已添加", "success");
  }

  async function removeMember(username) {
    var user = String(username || "").trim();
    if (!user) return;
    var project = window.__settingsProject || {};
    if (String(project.created_by || "") === user) {
      toast("不能移除项目负责人", "error");
      return;
    }
    var confirmed = await window.PortalUI.confirmAction({
      title: "移除项目成员", message: "移除后该成员将失去此项目的成员权限。",
      details: {"项目": project.name, "成员": user}, action: "移除"
    });
    if (!confirmed) return;
    await saveMember(user, "remove", previousRole(user));
    toast("成员已移除", "success");
  }

  function previousRole(user) {
    return (window.__settingsProject.editors || []).includes(user) ? "editor" : "viewer";
  }

  async function changeMemberRole(user, role) {
    await saveMember(user, role, previousRole(user));
    toast("成员角色已更新", "success");
  }

  async function refreshMembers(change) {
    if (busy || (change && !editable)) return;
    busy = true;
    lockControls(true);
    try {
      if (change) {
        try {
          await change();
        } catch (error) {
          toast(error.message || "保存失败", "error");
        }
      }
      await loadProject();
      lockControls(false);
    } catch (error) {
      editable = false;
      members = [];
      window.__settingsProject = null;
      list.innerHTML = '<p class="settings-message" role="alert">无法读取成员列表' +
        '<button type="button" data-member-retry>重新加载</button></p>';
      toast(error.message || "加载失败", "error");
    } finally {
      busy = false;
    }
  }

  function bindMembers() {
    form.addEventListener("submit", function (event) { event.preventDefault(); });
    input.addEventListener("input", renderMembers);
    var btn = document.getElementById("settingsInviteBtn");
    if (btn) btn.onclick = function () { refreshMembers(inviteMember); };
    list.addEventListener("click", function (event) {
      if (event.target.closest("[data-member-retry]")) refreshMembers();
      var remove = event.target.closest("[data-member-remove]");
      if (remove) refreshMembers(function () { return removeMember(remove.dataset.username); });
    });
    list.addEventListener("change", function (event) {
      var select = event.target.closest("[data-member-role]");
      if (select) refreshMembers(function () { return changeMemberRole(select.dataset.username, select.value); });
    });
    window.addEventListener("pageshow", function (event) { if (event.persisted) refreshMembers(); });
    refreshMembers();
  }

  function bindArchitecture() {
    loadServerMode().catch(function (error) {
      toast(error.message || "加载失败", "error");
    });
    var archBtn = document.getElementById("settingsSaveServerMode");
    if (archBtn) archBtn.onclick = function () { saveServerMode().catch(function (e) { toast(e.message, "error"); }); };
  }

  showPanel();
  if (tab === "members") bindMembers();
  if (tab === "architecture") bindArchitecture();
})();
