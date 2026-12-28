(function () {
  "use strict";

  var initEl = document.getElementById("p01InitData");
  var INIT = {};
  try {
    INIT = JSON.parse((initEl && initEl.textContent) || "{}");
  } catch (e) {
    INIT = {};
  }

  var ROLES = INIT.roles || [];
  var ALL_CHANNELS = INIT.channels || [];
  var allProjectsCache = [];
  var state = {
    view: "card",
    page: 1,
    pageSize: 12,
    search: "",
    status: "",
    owner: "",
    health: "",
  };

  function el(id) {
    return document.getElementById(id);
  }

  function escapeHtml(s) {
    return String(s || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/"/g, "&quot;");
  }

  var channelsPanel = window.ProjectListChannels
    ? window.ProjectListChannels.create({ el: el, escapeHtml: escapeHtml })
    : null;

  var participantsPanel = null;

  var DL = window.PmDisplayLabels || {};

  var fav = window.PmUserFavorites;

  function favoriteIds() {
    if (fav && fav.readCache) {
      return fav.readCache().project_favorites || [];
    }
    try {
      return JSON.parse(localStorage.getItem("p01_project_favorites") || "[]");
    } catch (e) {
      return [];
    }
  }

  function isFavorite(id) {
    if (fav && fav.isProjectFavorite) return fav.isProjectFavorite(id);
    return favoriteIds().indexOf(id) >= 0;
  }

  function toggleFavorite(id) {
    if (fav && fav.toggleProjectFavorite) {
      fav.toggleProjectFavorite(id).catch(function () {
        var ids = favoriteIds();
        var idx = ids.indexOf(id);
        if (idx >= 0) ids.splice(idx, 1);
        else ids.push(id);
        localStorage.setItem("p01_project_favorites", JSON.stringify(ids));
      });
      return;
    }
    var ids = favoriteIds();
    var idx = ids.indexOf(id);
    if (idx >= 0) ids.splice(idx, 1);
    else ids.push(id);
    localStorage.setItem("p01_project_favorites", JSON.stringify(ids));
  }

  function formatTime(raw) {
    return DL.formatShortTime ? DL.formatShortTime(raw) : String(raw || "").slice(11, 16) || "--";
  }

  function releaseTagClass(tone) {
    if (tone === "success") return "success";
    if (tone === "danger") return "danger";
    if (tone === "warning") return "warning";
    return "muted";
  }

  function healthMetricClass(pct, archived) {
    return DL.healthTone ? DL.healthTone(pct, archived) : "muted";
  }


  var cardsPanel = window.ProjectListCards
    ? window.ProjectListCards.create({
        el: el,
        escapeHtml: escapeHtml,
        DL: DL,
        isFavorite: isFavorite,
        formatTime: formatTime,
        releaseTagClass: releaseTagClass,
        healthMetricClass: healthMetricClass
      })
    : null;
  function projectCardLinks(id) { return cardsPanel.projectCardLinks(id); }
  function casualServicesLink(p, archived) { return cardsPanel.casualServicesLink(p, archived); }
  function releaseLink(p, archived) { return cardsPanel.releaseLink(p, archived); }
  function fillProjectCard(node, p) { return cardsPanel.fillProjectCard(node, p); }
  function renderCard(p) { return cardsPanel.renderCard(p); }
  function buildReleaseHtml(p, archived) { return cardsPanel.buildReleaseHtml(p, archived); }

  var listView = window.ProjectListView
    ? window.ProjectListView.create({
        el: el,
        escapeHtml: escapeHtml,
        DL: DL,
        getCache: function () { return allProjectsCache; },
        setCache: function (v) { allProjectsCache = v || []; },
        getState: function () { return state; },
        renderCard: function (p) { return renderCard(p); }
      })
    : null;
  function filteredProjects() { return listView.filteredProjects(); }
  function renderOwnerOptions() { return listView.renderOwnerOptions(); }
  function renderProjects() { return listView.renderProjects(); }
  function loadProjects() { return listView.loadProjects(); }
  function openCardMenu(id, anchor) { return listView.openCardMenu(id, anchor); }
  function resetFilters() { return listView.resetFilters(); }


  var formsApi = window.ProjectListForms
    ? window.ProjectListForms.create({
        el: el,
        escapeHtml: escapeHtml,
        getParticipants: function () { return participantsPanel; },
        getState: function () { return state; },
        ALL_CHANNELS: ALL_CHANNELS,
        loadProjects: function () { return loadProjects(); }
      })
    : null;
  function openModal(id) { return formsApi.openModal(id); }
  function bindEditAdvancedDisclosure() { return formsApi.bindEditAdvancedDisclosure(); }
  function closeModal(id) { return formsApi.closeModal(id); }
  function closeTopModal() { return formsApi.closeTopModal(); }
  function resetCreateForm() { return formsApi.resetCreateForm(); }
  function updateCapacityTierVisibility() { return formsApi.updateCapacityTierVisibility(); }
  function selectServerMode(mode) { return formsApi.selectServerMode(mode); }
  function openCreateModal() { return formsApi.openCreateModal(); }
  function openCreateFromTemplate() { return formsApi.openCreateFromTemplate(); }
  function bindModalControls() { return formsApi.bindModalControls(); }
  function setAddFeedback(msg, isError) { return formsApi.setAddFeedback(msg, isError); }
  function parseUserList(str) { return formsApi.parseUserList(str); }
  function openPathPicker(inputId, mode, triggerBtn) { return formsApi.openPathPicker(inputId, mode, triggerBtn); }
  function projectBuildPayload(prefix) { return formsApi.projectBuildPayload(prefix); }
  function validateProjectGit(prefix, resultId) { return formsApi.validateProjectGit(prefix, resultId); }
  function fillProjectBuildFields(prefix, p) { return formsApi.fillProjectBuildFields(prefix, p); }
  function setIconPreview(previewId, url) { return formsApi.setIconPreview(previewId, url); }
  function uploadProjectIcon(fileInput, hiddenId, previewId) { return formsApi.uploadProjectIcon(fileInput, hiddenId, previewId); }
  function generateProjectCredentials() { return formsApi.generateProjectCredentials(); }
  function addProject() { return formsApi.addProject(); }
  var editApi = window.ProjectListEdit
    ? window.ProjectListEdit.create({
        el: el,
        escapeHtml: escapeHtml,
        getParticipants: function () { return participantsPanel; },
        ALL_CHANNELS: ALL_CHANNELS,
        loadProjects: function () { return loadProjects(); },
        fillProjectBuildFields: function (prefix, p) { return fillProjectBuildFields(prefix, p); },
        setIconPreview: function (previewId, url) { return setIconPreview(previewId, url); },
        openModal: function (id) { return openModal(id); },
        closeModal: function (id) { return closeModal(id); },
        parseUserList: function (str) { return parseUserList(str); },
        projectBuildPayload: function (prefix) { return projectBuildPayload(prefix); }
      })
    : null;
  function editProject(id) { return editApi.editProject(id); }
  function saveEditProject() { return editApi.saveEditProject(); }
  function deleteProject(id) { return editApi.deleteProject(id); }
  function archiveProject(id, archive) { return editApi.archiveProject(id, archive); }

  if (window.ProjectListParticipants) {
    participantsPanel = window.ProjectListParticipants.create({
      el: el,
      escapeHtml: escapeHtml,
      openModal: openModal,
      closeModal: closeModal
    });
  }

  function bindEvents() {
    if (el("p01CreateBtn")) el("p01CreateBtn").onclick = openCreateModal;
    if (el("p01QuickCreate")) el("p01QuickCreate").onclick = openCreateFromTemplate;
    if (el("p01QuickImport")) el("p01QuickImport").onclick = function () {
      var input = document.createElement("input");
      input.type = "file";
      input.accept = ".csv,text/csv";
      input.onchange = function () {
        var file = input.files && input.files[0];
        if (!file) return;
        var reader = new FileReader();
        reader.onload = function () {
          fetch("/admin/projects/import-csv", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            credentials: "same-origin",
            body: JSON.stringify({ csv: String(reader.result || "") }),
          })
            .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, data: d }; }); })
            .then(function (res) {
              var d = res.data || {};
              if (!res.ok || d.error) {
                alert(d.error || (d.errors && d.errors.join("\n")) || "导入失败");
                return;
              }
              alert("成功导入 " + (d.created_count || (d.created && d.created.length) || 0) + " 个项目");
              loadProjects();
            })
            .catch(function () { alert("导入请求失败"); });
        };
        reader.readAsText(file, "utf-8");
      };
      input.click();
    };
    if (el("p01QuickArchive")) el("p01QuickArchive").onclick = function () {
      state.status = "archived";
      state.health = "";
      if (el("p01FilterStatus")) el("p01FilterStatus").value = "archived";
      state.page = 1;
      loadProjects();
    };
    if (el("p01Search")) {
      el("p01Search").oninput = function () {
        state.search = el("p01Search").value;
        state.page = 1;
        renderProjects();
      };
    }
    if (el("p01FilterStatus")) {
      el("p01FilterStatus").onchange = function () {
        state.status = el("p01FilterStatus").value;
        state.page = 1;
        loadProjects();
      };
    }
    if (el("p01FilterOwner")) {
      el("p01FilterOwner").onchange = function () {
        state.owner = el("p01FilterOwner").value;
        state.page = 1;
        renderProjects();
      };
    }
    if (el("p01FilterHealth")) {
      el("p01FilterHealth").onchange = function () {
        state.health = el("p01FilterHealth").value;
        state.page = 1;
        renderProjects();
      };
    }
    document.querySelectorAll(".p01-view-btn").forEach(function (btn) {
      btn.onclick = function () {
        document.querySelectorAll(".p01-view-btn").forEach(function (b) {
          b.classList.remove("active");
        });
        btn.classList.add("active");
        state.view = btn.getAttribute("data-view") || "card";
        renderProjects();
      };
    });
    if (el("p01ClearFilters")) el("p01ClearFilters").onclick = resetFilters;
    if (el("p01ResetFilters")) el("p01ResetFilters").onclick = resetFilters;
    if (el("btnGenerateCredentials")) el("btnGenerateCredentials").onclick = generateProjectCredentials;
    document.querySelectorAll(".p01-server-mode-card").forEach(function (card) {
      card.onclick = function () {
        selectServerMode(card.getAttribute("data-server-mode") || "");
      };
    });
    if (window.ProjectListCapacity) window.ProjectListCapacity.bind();
    if (el("addProjectBtn")) el("addProjectBtn").onclick = addProject;
    if (participantsPanel) participantsPanel.bind();
    if (el("btnSaveEditProject")) el("btnSaveEditProject").onclick = saveEditProject;
    document.querySelectorAll("[data-copy-input]").forEach(function (btn) {
      if (btn.getAttribute("data-bound-copy") === "1") return;
      btn.setAttribute("data-bound-copy", "1");
      btn.onclick = function () {
        var inputId = btn.getAttribute("data-copy-input") || "";
        var input = el(inputId);
        var val = input ? String(input.value || "") : "";
        if (!val) { alert("暂无凭据可复制"); return; }
        if (navigator.clipboard && navigator.clipboard.writeText) {
          navigator.clipboard.writeText(val).then(function () { alert("已复制"); }).catch(function () {
            input.select(); document.execCommand("copy"); alert("已复制");
          });
        } else {
          input.select(); document.execCommand("copy"); alert("已复制");
        }
      };
    });
    bindEditAdvancedDisclosure();
    if (channelsPanel) {
      channelsPanel.bind();
      channelsPanel.load();
    }
    if (el("editProjectValidateGitBtn")) el("editProjectValidateGitBtn").onclick = function () {
      validateProjectGit("editProject", "editProjectGitValidateResult");
    };
    var newIcon = el("newProjectIconFile");
    if (newIcon) newIcon.onchange = function () {
      uploadProjectIcon(this, "newProjectIcon", "newProjectIconPreview");
    };
    var editIcon = el("editProjectIconFile");
    if (editIcon) editIcon.onchange = function () {
      uploadProjectIcon(this, "editProjectIcon", "editProjectIconPreview");
    };

    bindModalControls();

    document.addEventListener("click", function (e) {
      var pageBtn = e.target.closest("[data-page]");
      if (pageBtn && pageBtn.closest("#p01Pagination")) {
        var action = pageBtn.getAttribute("data-page");
        if (action === "prev") state.page = Math.max(1, state.page - 1);
        else if (action === "next") state.page += 1;
        else state.page = Number(action) || 1;
        renderProjects();
        return;
      }
      var clearFilter = e.target.closest("[data-clear-filter]");
      if (clearFilter) {
        var key = clearFilter.getAttribute("data-clear-filter");
        if (key === "search") {
          state.search = "";
          if (el("p01Search")) el("p01Search").value = "";
        } else if (key === "owner") {
          state.owner = "";
          if (el("p01FilterOwner")) el("p01FilterOwner").value = "";
        } else if (key === "health") {
          state.health = "";
          if (el("p01FilterHealth")) el("p01FilterHealth").value = "";
        } else if (key === "status") {
    state.status = "";
    if (el("p01FilterStatus")) el("p01FilterStatus").value = "";
          loadProjects();
          return;
        }
        state.page = 1;
        renderProjects();
        return;
      }
      var cardMenuBtn = e.target.closest("[data-card-menu]");
      if (cardMenuBtn) {
        openCardMenu(cardMenuBtn.getAttribute("data-card-menu"), cardMenuBtn);
        return;
      }
      var cardStarBtn = e.target.closest(".pm-project-card__star");
      if (cardStarBtn) {
        var card = cardStarBtn.closest(".pm-project-card");
        var pid = card && card.getAttribute("data-project-id");
        if (pid) {
          toggleFavorite(pid);
          cardStarBtn.classList.toggle("is-favorite", isFavorite(pid));
        }
        return;
      }
      var editBtn = e.target.closest("[data-edit-project]");
      if (editBtn) {
        el("p01CardMenu").classList.add("is-hidden");
        editProject(editBtn.getAttribute("data-edit-project"));
        return;
      }
      var archiveBtn = e.target.closest("[data-archive-project]");
      if (archiveBtn) {
        el("p01CardMenu").classList.add("is-hidden");
        archiveProject(archiveBtn.getAttribute("data-archive-project"), archiveBtn.getAttribute("data-archive") === "1");
        return;
      }
      var deleteBtn = e.target.closest("[data-delete-project]");
      if (deleteBtn) {
        el("p01CardMenu").classList.add("is-hidden");
        deleteProject(deleteBtn.getAttribute("data-delete-project"));
        return;
      }
      var gotoOverview = e.target.closest("[data-goto-overview]");
      if (gotoOverview) {
        location.href = "/admin/projects/" + encodeURIComponent(gotoOverview.getAttribute("data-goto-overview"));
        return;
      }
      if (participantsPanel && participantsPanel.handleClick(e)) return;
      if (channelsPanel && channelsPanel.handleClick(e)) return;
      if (!e.target.closest("#p01CardMenu")) el("p01CardMenu").classList.add("is-hidden");
    });
  }

  document.addEventListener("pm-favorites-changed", function () {
    renderProjects();
  });

  bindEvents();
  var boot = function () {
    loadProjects();
  };
  if (fav && fav.load) {
    fav.load().then(boot).catch(boot);
  } else {
    boot();
  }
})();
