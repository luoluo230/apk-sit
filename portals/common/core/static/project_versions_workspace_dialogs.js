/**
 * 版本工作台 — 版本组 / VersionCode 对话框。
 */
(function (global) {
  "use strict";

  function create(ctx) {
    var projectId = ctx.projectId;
    var canEdit = !!ctx.canEdit;
    var envKey = ctx.envKey || "";
    var envLabels = ctx.envLabels || {};
    var lockEnvKey = ctx.lockEnvKey || "";
    var lockDeliveryLine = !!ctx.lockDeliveryLine;
    var envScoped = !!ctx.envScoped;
    var request = ctx.request;
    var toast = ctx.toast || function () {};
    var activeEnvKey = ctx.activeEnvKey;
    var activePlatform = ctx.activePlatform;
    var activeChannelId = ctx.activeChannelId;
    var getVersionGroups = ctx.getVersionGroups || function () { return []; };
    var getFilterVersionName = ctx.getFilterVersionName || function () { return ""; };
    var setFilterVersionName = ctx.setFilterVersionName || function () {};
    var load = ctx.load || function () { return Promise.resolve(); };
    var scopedPayload = ctx.scopedPayload;
    var refreshVersionNameSelect = ctx.refreshVersionNameSelect;
    var ensureEnvSelectOption = ctx.ensureEnvSelectOption;
    var contextOptionsUrl = ctx.contextOptionsUrl;
    var applyContextOptions = ctx.applyContextOptions;
    var updateScopeFormUi = ctx.updateScopeFormUi;

    var groupDialog = document.getElementById("versionGroupDialog");
    var groupForm = document.getElementById("versionGroupForm");
    var dialog = document.getElementById("versionDialog");
    var form = document.getElementById("versionForm");
    var groupEditMode = false;

    function closeGroupDialog() {
      if (!groupDialog || !groupForm) return;
      groupDialog.classList.add("is-hidden");
      groupDialog.setAttribute("aria-hidden", "true");
      groupForm.reset();
      groupEditMode = false;
      document.getElementById("versionGroupDialogTitle").textContent = "新建版本组";
      document.getElementById("btnSubmitVersionGroup").textContent = "创建版本组";
      document.getElementById("versionGroupNameInput").disabled = false;
    }

    function openGroupDialog(versionName) {
      versionName = versionName || "";
      if (!canEdit || !groupDialog || !groupForm) return;
      if (versionName) {
        var platform = activePlatform();
        var group = getVersionGroups().find(function (item) {
          return (
            item.version_name === versionName &&
            (!envScoped || item.env_key === lockEnvKey || !item.env_key) &&
            (!platform || item.platform === platform || !item.platform)
          );
        });
        if (!group) return;
        groupEditMode = true;
        document.getElementById("versionGroupDialogTitle").textContent = "编辑版本组";
        document.getElementById("btnSubmitVersionGroup").textContent = "保存";
        groupForm.version_name.value = group.version_name;
        groupForm.version_mode.value = group.version_mode || "general";
        groupForm.status.value = group.status || "active";
        groupForm.notes.value = group.notes || "";
        groupForm.recommended.checked = Boolean(group.recommended);
        document.getElementById("versionGroupNameInput").disabled = true;
      } else {
        closeGroupDialog();
        document.getElementById("versionGroupDialogTitle").textContent = "新建版本组";
        document.getElementById("btnSubmitVersionGroup").textContent = "创建版本组";
        document.getElementById("versionGroupNameInput").disabled = false;
      }
      updateScopeFormUi();
      groupDialog.classList.remove("is-hidden");
      groupDialog.setAttribute("aria-hidden", "false");
    }

    function deleteGroup(versionName) {
      if (!canEdit || !versionName) return Promise.resolve();
      var group = getVersionGroups().find(function (item) { return item.version_name === versionName; });
      var count = (group && group.version_code_count) || 0;
      var message = count
        ? "确认删除版本组「" + versionName + "」？将同时删除其下 " + count + " 个 VersionCode。"
        : "确认删除版本组「" + versionName + "」？";
      if (!confirm(message)) return Promise.resolve();
      return request("/admin/projects/" + projectId + "/versions/delete-group", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(scopedPayload({ version_name: versionName }))
      }).then(function () {
        toast("版本组已删除");
        if (getFilterVersionName() === versionName) setFilterVersionName("");
        return load();
      }).catch(function (error) {
        toast(error.message, "error");
      });
    }

    function closeVersionDialog() {
      if (!dialog || !form) return;
      dialog.classList.add("is-hidden");
      dialog.setAttribute("aria-hidden", "true");
      form.reset();
    }

    function setFieldLock(field, locked) {
      if (!field) return;
      field.disabled = Boolean(locked);
      field.classList.toggle("is-locked", Boolean(locked));
    }

    function openVersionDialog(presetGroup) {
      presetGroup = presetGroup || "";
      if (!canEdit || !dialog || !form) return Promise.resolve();
      refreshVersionNameSelect(presetGroup);
      var targetEnv = activeEnvKey() || envKey || "development";
      ensureEnvSelectOption(form.env_key, targetEnv, envLabels[targetEnv] || targetEnv);
      return request(contextOptionsUrl(form.env_key.value)).then(function (context) {
        applyContextOptions(context, {
          env: form.env_key.value,
          channelSelect: document.getElementById("versionFormChannel"),
          platformSelect: document.getElementById("versionFormPlatform")
        });
        var channelId = activeChannelId();
        if (channelId) form.channel_id.value = channelId;
        var platformValue = activePlatform();
        if (platformValue) form.platform.value = platformValue;
        if (activeEnvKey()) {
          setFieldLock(form.env_key, true);
          setFieldLock(form.platform, true);
          setFieldLock(form.channel_id, lockDeliveryLine);
        } else {
          setFieldLock(form.env_key, false);
          setFieldLock(form.platform, false);
          setFieldLock(form.channel_id, false);
        }
        updateScopeFormUi();
        if (presetGroup) document.getElementById("versionNameSelect").value = presetGroup;
        dialog.classList.remove("is-hidden");
        dialog.setAttribute("aria-hidden", "false");
      }).catch(function (error) {
        toast(error.message, "error");
      });
    }

    return {
      closeGroupDialog: closeGroupDialog,
      openGroupDialog: openGroupDialog,
      deleteGroup: deleteGroup,
      closeVersionDialog: closeVersionDialog,
      openVersionDialog: openVersionDialog,
      getForm: function () { return form; },
      getGroupForm: function () { return groupForm; },
      isGroupEditMode: function () { return groupEditMode; },
      setGroupEditMode: function (v) { groupEditMode = !!v; }
    };
  }

  global.ProjectVersionsWorkspaceDialogs = { create: create };
})(window);
