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

  function renderMembers(members) {
    var host = document.getElementById("settingsMemberList");
    if (!host) return;
    if (!members.length) {
      host.innerHTML = '<div class="p02-empty">暂无项目成员</div>';
      return;
    }
    host.innerHTML = members.map(function (member) {
      var isOwner = member.role === "owner";
      var roleSelect = isOwner
        ? '<em class="p02-role">' + esc(member.role_label || "项目负责人") + "</em>"
        : (
          '<select class="p02-role-select" data-member-role data-username="' + esc(member.username) + '">' +
          '<option value="editor"' + (member.role === "editor" ? " selected" : "") + ">编辑者</option>" +
          '<option value="viewer"' + (member.role === "viewer" ? " selected" : "") + ">查看者</option>" +
          "</select>"
        );
      var removeBtn = isOwner
        ? ""
        : '<button type="button" class="pm-btn pm-btn--ghost" data-member-remove data-username="' + esc(member.username) + '">移除</button>';
      return (
        '<div class="p02-member-row">' +
        '<img class="p02-member-avatar" src="/static/project_ui/svg/global_user.svg" alt="">' +
        "<b>" + esc(member.username) + "</b>" +
        roleSelect +
        removeBtn +
        "</div>"
      );
    }).join("");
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
    await loadProject();
    return data;
  }

  async function loadProject() {
    var response = await fetch("/admin/projects/get/" + encodeURIComponent(projectId), { credentials: "same-origin" });
    var data = await response.json();
    if (!response.ok || data.error) throw new Error(data.error || "加载项目失败");
    var project = data.project || data;
    var members = [];
    var seen = {};
    function append(username, role, roleLabel) {
      var user = String(username || "").trim();
      if (!user || seen[user]) return;
      seen[user] = true;
      members.push({ username: user, role: role, role_label: roleLabel });
    }
    append(project.created_by, "owner", "项目负责人");
    (project.editors || []).forEach(function (u) { append(u, "editor", "编辑者"); });
    (project.viewers || []).forEach(function (u) {
      if ((project.editors || []).indexOf(u) >= 0) return;
      append(u, "viewer", "查看者");
    });
    renderMembers(members);
    window.__settingsProject = project;
  }

  async function inviteMember() {
    var input = document.getElementById("settingsInviteUsername");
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
    input.value = "";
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

  function bindMembers() {
    loadProject().catch(function (error) {
      toast(error.message || "加载失败", "error");
    });
    var btn = document.getElementById("settingsInviteBtn");
    if (btn) btn.onclick = function () { inviteMember().catch(function (e) { toast(e.message, "error"); }); };
    var list = document.getElementById("settingsMemberList");
    if (list) {
      list.addEventListener("click", function (event) {
        var removeBtn = event.target.closest("[data-member-remove]");
        if (removeBtn) {
          removeMember(removeBtn.getAttribute("data-username")).catch(function (e) { toast(e.message, "error"); });
        }
      });
      list.addEventListener("change", function (event) {
        var roleSelect = event.target.closest("[data-member-role]");
        if (roleSelect) {
          roleSelect.disabled = true;
          changeMemberRole(roleSelect.dataset.username, roleSelect.value).catch(function (e) {
            roleSelect.value = previousRole(roleSelect.dataset.username);
            roleSelect.disabled = false;
            toast(e.message, "error");
          });
        }
      });
    }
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
