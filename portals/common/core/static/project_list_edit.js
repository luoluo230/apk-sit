/**
 * 项目列表 — 编辑 / 删除 / 归档。
 */
(function (global) {
  "use strict";

  function create(ctx) {
    var el = ctx.el;
    var escapeHtml = ctx.escapeHtml;
    var getParticipants = ctx.getParticipants || function () { return null; };
    var ALL_CHANNELS = ctx.ALL_CHANNELS || [];
    var loadProjects = ctx.loadProjects || function () {};
    var fillProjectBuildFields = ctx.fillProjectBuildFields || function () {};
    var setIconPreview = ctx.setIconPreview || function () {};
    var openModal = ctx.openModal || function () {};
    var closeModal = ctx.closeModal || function () {};
    var parseUserList = ctx.parseUserList || function (s) { return []; };
    var projectBuildPayload = ctx.projectBuildPayload || function () { return {}; };

  function editProject(id) {
    fetch("/admin/projects/get/" + encodeURIComponent(id))
      .then(function (r) {
        return r.json();
      })
      .then(function (d) {
        if (d.error) {
          alert(d.error);
          return;
        }
        var p = d.project;
        el("editProjectIdLabel").textContent = id;
        el("editProjectName").value = p.name || "";
        el("editProjectNameEn").value = p.name_en || "";
        var phaseSel = el("editProjectPhase");
        if (phaseSel) phaseSel.value = p.phase || "kickoff";
        el("editProjectIcon").value = p.icon || "";
        if (getParticipants()) {
          getParticipants().setEdit((p.editors || []).map(function (u) {
            return { user: u, role: (p.member_roles || {})[u] || "其他" };
          }));
        }
        el("editProjectViewers").value = (p.viewers || []).join(", ");
        var projChans = p.channels || [];
        var chWrap = el("editProjectChannels");
        if (chWrap) {
          chWrap.innerHTML = ALL_CHANNELS
            .map(function (c) {
              return (
                "<label class='p01-channel-chip'><input type='checkbox' class='edit-channel-cb' value='" +
                escapeHtml(c.id) +
                "'" +
                (projChans.indexOf(c.id) >= 0 ? " checked" : "") +
                "><span>" +
                escapeHtml(c.name) +
                "</span></label>"
              );
            })
            .join("");
        }
        el("editProjectIntro").value = p.intro || "";
        el("editProjectDetail").value = p.detail || "";
        el("editProjectNetwork").value = p.network_connection || "";
        if (el("editProjectGameId")) el("editProjectGameId").value = p.game_id || "";
        if (el("editProjectGameKey")) el("editProjectGameKey").value = p.game_key || "";
        fillProjectBuildFields("editProject", p);
        if (el("editProjectPlayerPublicUrl")) el("editProjectPlayerPublicUrl").value = p.player_public_url || "";
        if (el("editProjectForumPublicUrl")) el("editProjectForumPublicUrl").value = p.forum_public_url || "";
        if (el("editProjectAdminPublicUrl")) el("editProjectAdminPublicUrl").value = p.admin_public_url || "";
        setIconPreview("editProjectIconPreview", p.icon || "");
        el("editProjectIconFile").value = "";
        openModal("editProjectModal");
      });
  }

  function saveEditProject() {
    var id = el("editProjectIdLabel").textContent;
    var viewers = parseUserList(el("editProjectViewers").value);
    var editParticipants = getParticipants() ? getParticipants().getEdit() : [];
    var editors = editParticipants.map(function (p) {
      return p.user;
    });
    var member_roles = {};
    editParticipants.forEach(function (p) {
      member_roles[p.user] = p.role || "其他";
    });
    var phaseEl = el("editProjectPhase");
    var phase = phaseEl ? phaseEl.value : "kickoff";
    var channels = [];
    document.querySelectorAll(".edit-channel-cb:checked").forEach(function (cb) {
      channels.push(cb.value);
    });
    var payload = {
      id: id,
      name: el("editProjectName").value.trim(),
      name_en: el("editProjectNameEn").value.trim(),
      phase: phase,
      icon: el("editProjectIcon").value.trim(),
      intro: el("editProjectIntro").value.trim(),
      detail: el("editProjectDetail").value.trim(),
      network_connection: el("editProjectNetwork").value.trim(),
      player_public_url: String((el("editProjectPlayerPublicUrl") || {}).value || "").trim(),
      forum_public_url: String((el("editProjectForumPublicUrl") || {}).value || "").trim(),
      admin_public_url: String((el("editProjectAdminPublicUrl") || {}).value || "").trim(),
      viewers: viewers,
      editors: editors,
      member_roles: member_roles,
      channels: channels,
    };
    Object.assign(payload, projectBuildPayload("editProject"));
    fetch("/admin/projects/update", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    })
      .then(function (r) {
        return r.json();
      })
      .then(function (d) {
        alert(d.error || "已保存");
        if (!d.error) {
          closeModal("editProjectModal");
          loadProjects();
        }
      });
  }

  function deleteProject(id) {
    if (!confirm("确定删除项目 " + id + "？")) return;
    fetch("/admin/projects/delete/" + encodeURIComponent(id), { method: "DELETE", credentials: "same-origin" })
      .then(function (r) {
        return r.json();
      })
      .then(function (d) {
        alert(d.error || "已删除");
        if (!d.error) loadProjects();
      });
  }

  function archiveProject(id, archive) {
    fetch("/admin/projects/" + encodeURIComponent(id) + "/archive", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ archive: archive }),
      credentials: "same-origin",
    })
      .then(function (r) {
        return r.json();
      })
      .then(function (d) {
        alert(d.error || (archive ? "已归档" : "已取消归档"));
        if (!d.error) loadProjects();
      });
  }


    return {
      editProject: editProject,
      saveEditProject: saveEditProject,
      deleteProject: deleteProject,
      archiveProject: archiveProject
    };
  }

  global.ProjectListEdit = { create: create };
})(window);
