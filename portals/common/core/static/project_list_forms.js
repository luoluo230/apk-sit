/**
 * 项目列表 — 创建/编辑表单与模态框。
 */
(function (global) {
  "use strict";

  function create(ctx) {
    var el = ctx.el;
    var escapeHtml = ctx.escapeHtml;
    var getParticipants = ctx.getParticipants || function () { return null; };
    var getState = ctx.getState || function () { return {}; };
    var ALL_CHANNELS = ctx.ALL_CHANNELS || [];
    var loadProjects = ctx.loadProjects || function () {};

  function openModal(id) {
    var node = el(id);
    if (node) node.classList.remove("is-hidden");
  }

  function bindEditAdvancedDisclosure() {
    var modal = el("editProjectModal");
    if (!modal || modal.dataset.advBound === "1") return;
    modal.dataset.advBound = "1";
    var disclosure = modal.querySelector("details.p01-disclosure");
    var scroller = modal.querySelector(".p01-modal-scroll");
    if (!disclosure || !scroller) return;
    disclosure.addEventListener("toggle", function () {
      if (!disclosure.open) return;
      // 展开后滚到分区顶部，避免高级构建底部字段被裁切看不见
      window.requestAnimationFrame(function () {
        var top = disclosure.offsetTop - 8;
        scroller.scrollTo({ top: Math.max(0, top), behavior: "smooth" });
      });
    });
  }

  function closeModal(id) {
    var node = el(id);
    if (node) node.classList.add("is-hidden");
  }

  if (window.ProjectListParticipants) {
    getParticipants() = window.ProjectListParticipants.create({
      el: el,
      escapeHtml: escapeHtml,
      openModal: openModal,
      closeModal: closeModal
    });
  }

  function closeTopModal() {
    var open = document.querySelector(".p01-modal-root.delivery-dialog:not(.is-hidden)");
    if (open && open.id) closeModal(open.id);
  }

  function resetCreateForm() {
    ["newProjectId", "newProjectName", "newProjectIntro", "newProjectIcon", "newProjectGameId", "newProjectGameKey", "newParticipantUser"].forEach(function (id) {
      var node = el(id);
      if (node) node.value = "";
    });
    var phaseEl = el("newProjectPhase");
    if (phaseEl) phaseEl.selectedIndex = 0;
    var modeEl = el("newProjectServerMode");
    if (modeEl) {
      modeEl.selectedIndex = 0;
      modeEl.value = "";
    }
    document.querySelectorAll(".p01-server-mode-card").forEach(function (card) {
      card.classList.remove("is-selected");
      card.setAttribute("aria-pressed", "false");
    });
    if (window.ProjectListCapacity) {
      window.ProjectListCapacity.reset();
    } else {
      updateCapacityTierVisibility();
    }
    var iconFile = el("newProjectIconFile");
    if (iconFile) iconFile.value = "";
    setIconPreview("newProjectIconPreview", "");
    if (getParticipants()) getParticipants().resetNew();
    setAddFeedback("", false);
  }

  function updateCapacityTierVisibility() {
    var modeEl = el("newProjectServerMode");
    var mode = modeEl ? modeEl.value : "";
    if (window.ProjectListCapacity) {
      window.ProjectListCapacity.updateVisibility(mode);
      return;
    }
  }

  function selectServerMode(mode) {
    var value = String(mode || "").trim();
    var modeEl = el("newProjectServerMode");
    if (modeEl) modeEl.value = value;
    document.querySelectorAll(".p01-server-mode-card").forEach(function (card) {
      var on = card.getAttribute("data-server-mode") === value;
      card.classList.toggle("is-selected", on);
      card.setAttribute("aria-pressed", on ? "true" : "false");
    });
    updateCapacityTierVisibility();
  }

  function openCreateModal() {
    resetCreateForm();
    openModal("createProjectModal");
    if (!String((el("newProjectGameId") || {}).value || "").trim()) generateProjectCredentials();
  }

  function openCreateFromTemplate() {
    openCreateModal();
    var templates = (getState().projects || []).filter(function (p) { return p.is_template; });
    if (!templates.length) return;
    var pick = templates[0];
    if (el("newProjectIntro")) {
      el("newProjectIntro").value = "基于模板项目「" + (pick.name || pick.id) + "」创建";
    }
  }

  function bindModalControls() {
    document.querySelectorAll("[data-close-modal]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        closeModal(btn.getAttribute("data-close-modal"));
      });
    });
    document.querySelectorAll(".p01-modal-root.delivery-dialog").forEach(function (modal) {
      modal.addEventListener("click", function (e) {
        if (e.target === modal) closeModal(modal.id);
      });
    });
    document.querySelectorAll("[data-path-picker]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        openPathPicker(btn.getAttribute("data-path-picker"), btn.getAttribute("data-path-mode"), btn);
      });
    });
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape") closeTopModal();
    });
  }

  function setAddFeedback(msg, isError) {
    var node = el("addProjectFeedback");
    if (!node) return;
    node.textContent = msg || "";
    node.className = "p01-feedback" + (msg ? (isError ? " is-error" : " is-ok") : "");
  }

  function parseUserList(str) {
    return String(str || "")
      .split(/[,，\s]+/)
      .map(function (s) {
        return s.trim();
      })
      .filter(Boolean);
  }

  function openPathPicker(inputId, mode, triggerBtn) {
    var field = el(inputId);
    var start = field && field.value ? String(field.value).trim() : "";
    var btn = triggerBtn || null;
    var prevLabel = btn ? btn.textContent : "";
    if (btn) {
      btn.disabled = true;
      btn.textContent = "正在打开…";
    }
    fetch("/admin/fs/native-pick", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      credentials: "same-origin",
      body: JSON.stringify({ mode: mode === "file" ? "file" : "dir", initial_path: start }),
    })
      .then(function (r) {
        return r.json();
      })
      .then(function (d) {
        if (d.ok && d.path && field) field.value = d.path;
        else if (!d.cancelled) alert(d.error || "未能选择路径");
      })
      .catch(function () {
        alert("调用系统选择框失败");
      })
      .finally(function () {
        if (btn) {
          btn.disabled = false;
          btn.textContent = prevLabel || "浏览";
        }
      });
  }

  function projectBuildPayload(prefix) {
    var branchesText = (el(prefix + "GitBranches") || {}).value || "";
    var gitBranches = branchesText
      ? branchesText
          .split("\n")
          .map(function (s) {
            return s.trim();
          })
          .filter(Boolean)
      : [];
    var o = {
      app_name: String((el(prefix + "AppName") || {}).value || "").trim(),
      git_url: String((el(prefix + "GitUrl") || {}).value || "").trim(),
      git_ssh_key_path: String((el(prefix + "GitSshKey") || {}).value || "").trim(),
      git_workspace: String((el(prefix + "GitWorkspace") || {}).value || "").trim(),
      default_git_branch: String((el(prefix + "DefaultGitBranch") || {}).value || "").trim(),
      unity_project_path: String((el(prefix + "UnityProjectPath") || {}).value || "").trim(),
      output_base_dir: String((el(prefix + "OutputBaseDir") || {}).value || "").trim(),
    };
    if (gitBranches.length) o.git_branches = gitBranches;
    return o;
  }

  function validateProjectGit(prefix, resultId) {
    var bp = projectBuildPayload(prefix);
    var node = el(resultId);
    if (node) {
      node.textContent = "验证中…";
      node.className = "p01-hint";
    }
    fetch("/api/jenkins-manage/validate-git", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      credentials: "same-origin",
      body: JSON.stringify({
        git_url: bp.git_url,
        git_workspace: bp.git_workspace,
        git_ssh_key_path: bp.git_ssh_key_path,
      }),
    })
      .then(function (r) {
        return r.json();
      })
      .then(function (d) {
        if (!node) return;
        if (d.ok) {
          node.textContent = "Git 配置有效";
          node.className = "p01-hint is-ok";
        } else {
          node.textContent = (d.errors && d.errors.length ? d.errors.join("；") : "配置有误");
          node.className = "p01-hint is-error";
        }
      })
      .catch(function () {
        if (node) {
          node.textContent = "验证请求失败";
          node.className = "p01-hint is-error";
        }
      });
  }

  function fillProjectBuildFields(prefix, p) {
    var bc = p.build_config || p || {};
    function setVal(id, v) {
      var node = el(id);
      if (node) node.value = v || "";
    }
    setVal(prefix + "AppName", bc.app_name || p.app_name);
    setVal(prefix + "OutputBaseDir", bc.output_base_dir || p.output_base_dir);
    setVal(prefix + "GitUrl", bc.git_url || p.git_url);
    setVal(prefix + "GitWorkspace", bc.git_workspace || p.git_workspace);
    setVal(prefix + "GitSshKey", bc.git_ssh_key_path || p.git_ssh_key_path);
    setVal(prefix + "DefaultGitBranch", bc.default_git_branch || p.default_git_branch);
    setVal(prefix + "UnityProjectPath", bc.unity_project_path || p.unity_project_path);
    var branches = bc.git_branches || p.git_branches || [];
    setVal(prefix + "GitBranches", Array.isArray(branches) ? branches.join("\n") : String(branches || ""));
  }

  function setIconPreview(previewId, url) {
    var prev = el(previewId);
    if (!prev) return;
    if (url) prev.innerHTML = "<img src='" + escapeHtml(url) + "' alt=''>";
    else prev.innerHTML = "<span class='p01-icon-upload__placeholder'>图标</span>";
  }

  function uploadProjectIcon(fileInput, hiddenId, previewId) {
    if (!fileInput || !fileInput.files || !fileInput.files[0]) return;
    var fd = new FormData();
    fd.append("icon", fileInput.files[0]);
    fetch("/admin/projects/upload-icon", { method: "POST", body: fd, credentials: "same-origin" })
      .then(function (r) {
        return r.json();
      })
      .then(function (d) {
        if (d.url) {
          var h = el(hiddenId);
          if (h) h.value = d.url;
          setIconPreview(previewId, d.url);
        } else alert(d.error || "上传失败");
      });
  }

  function generateProjectCredentials() {
    var pid = String((el("newProjectId") || {}).value || "").trim() || "project";
    fetch("/admin/projects/generate-credentials", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ id: pid }),
      credentials: "same-origin",
    })
      .then(function (r) {
        return r.json();
      })
      .then(function (d) {
        if (d.error) {
          alert(d.error);
          return;
        }
        el("newProjectGameId").value = d.game_id || "";
        el("newProjectGameKey").value = d.game_key || "";
      })
      .catch(function () {
        alert("生成凭据失败");
      });
  }

  function addProject() {
    var btn = el("addProjectBtn");
    try {
      if (btn) {
        btn.disabled = true;
        btn.textContent = "提交中…";
      }
      setAddFeedback("提交中…", false);
      var phaseEl = el("newProjectPhase");
      var phase = phaseEl ? phaseEl.value : "kickoff";
      var newParticipants = getParticipants() ? getParticipants().getNew() : [];
      var editors = newParticipants.map(function (p) {
        return p.user;
      });
      var member_roles = {};
      newParticipants.forEach(function (p) {
        member_roles[p.user] = p.role || "其他";
      });
      var serverModeEl = el("newProjectServerMode");
      var serverMode = serverModeEl ? String(serverModeEl.value || "").trim() : "";
      var capacityTier = window.ProjectListCapacity
        ? window.ProjectListCapacity.readTier()
        : "";
      var payload = {
        id: String((el("newProjectId") || {}).value || "").trim(),
        name: String((el("newProjectName") || {}).value || "").trim(),
        phase: phase,
        icon: String((el("newProjectIcon") || {}).value || "").trim(),
        intro: String((el("newProjectIntro") || {}).value || "").trim(),
        viewers: [],
        editors: editors,
        member_roles: member_roles,
        game_id: String((el("newProjectGameId") || {}).value || "").trim(),
        game_key: String((el("newProjectGameKey") || {}).value || "").trim(),
        server_mode: serverMode,
        capacity_tier: capacityTier
      };
      if (!payload.id || !payload.name) {
        setAddFeedback("请填写项目ID和名称", true);
        if (btn) {
          btn.disabled = false;
          btn.textContent = "创建项目";
        }
        return;
      }
      if (payload.server_mode !== "topology" && payload.server_mode !== "casual_baas") {
        setAddFeedback("请选择服务器类型（GameServer 或 BaaS）", true);
        if (btn) {
          btn.disabled = false;
          btn.textContent = "创建项目";
        }
        return;
      }
      var capacityErr = window.ProjectListCapacity
        ? window.ProjectListCapacity.validateForCreate(payload.server_mode)
        : "";
      if (capacityErr) {
        setAddFeedback(capacityErr, true);
        if (btn) {
          btn.disabled = false;
          btn.textContent = "创建项目";
        }
        return;
      }
      if (!payload.game_id || !payload.game_key) {
        setAddFeedback("请先点击“系统生成凭据”", true);
        if (btn) {
          btn.disabled = false;
          btn.textContent = "创建项目";
        }
        return;
      }
      fetch("/admin/projects/create", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
        credentials: "same-origin",
      })
        .then(function (r) {
          var ct = r.headers.get("Content-Type") || "";
          return r.text().then(function (t) {
            var d;
            try {
              d = ct.indexOf("json") >= 0 && t ? JSON.parse(t) : {};
            } catch (e) {
              d = { error: t && t.length < 200 ? t : "请求异常" };
            }
            return { ok: r.ok, status: r.status, data: d };
          });
        })
        .then(function (res) {
          if (btn) {
            btn.disabled = false;
            btn.textContent = "创建项目";
          }
          var d = res.data;
          if (!res.ok || d.error) {
            setAddFeedback(d.error || "添加失败（" + res.status + "）", true);
            return;
          }
          setAddFeedback("添加成功。构建集成可在编辑项目或版本与管线页配置。", false);
          closeModal("createProjectModal");
          loadProjects();
        })
        .catch(function (err) {
          if (btn) {
            btn.disabled = false;
            btn.textContent = "创建项目";
          }
          setAddFeedback("网络错误: " + (err.message || ""), true);
        });
    } catch (e) {
      if (btn) {
        btn.disabled = false;
        btn.textContent = "创建项目";
      }
      setAddFeedback("错误: " + (e.message || String(e)), true);
    }
  }


    return {
      openModal: openModal,
      bindEditAdvancedDisclosure: bindEditAdvancedDisclosure,
      closeModal: closeModal,
      closeTopModal: closeTopModal,
      resetCreateForm: resetCreateForm,
      updateCapacityTierVisibility: updateCapacityTierVisibility,
      selectServerMode: selectServerMode,
      openCreateModal: openCreateModal,
      openCreateFromTemplate: openCreateFromTemplate,
      bindModalControls: bindModalControls,
      setAddFeedback: setAddFeedback,
      parseUserList: parseUserList,
      openPathPicker: openPathPicker,
      projectBuildPayload: projectBuildPayload,
      validateProjectGit: validateProjectGit,
      fillProjectBuildFields: fillProjectBuildFields,
      setIconPreview: setIconPreview,
      uploadProjectIcon: uploadProjectIcon,
      generateProjectCredentials: generateProjectCredentials,
      addProject: addProject
    };
  }

  global.ProjectListForms = { create: create };
})(window);
