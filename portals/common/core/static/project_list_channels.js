/**
 * 项目列表 — 渠道 CRUD 面板。
 */
(function (global) {
  "use strict";

  function create(ctx) {
    var el = ctx.el;
    var escapeHtml = ctx.escapeHtml || function (s) { return String(s == null ? "" : s); };
    var cache = [];

    function resetForm() {
      el("channelFormEditingId").value = "";
      el("channelFormId").disabled = false;
      el("channelFormId").value = "";
      el("channelFormName").value = "";
      el("channelFormOrder").value = "0";
      el("channelFormDesc").value = "";
      if (el("channelFormApkSubdir")) el("channelFormApkSubdir").value = "";
      if (el("channelFormBuildParam")) el("channelFormBuildParam").value = "";
    }

    function renderTable() {
      var tbody = el("channelTableBody");
      var empty = el("channelEmptyTip");
      if (!tbody) return;
      if (!cache.length) {
        tbody.innerHTML = "";
        if (empty) empty.classList.remove("is-hidden");
        return;
      }
      if (empty) empty.classList.add("is-hidden");
      tbody.innerHTML = cache
        .map(function (ch) {
          var chId = escapeHtml(ch.id || "");
          return (
            "<tr><td>" +
            chId +
            "</td><td>" +
            escapeHtml(ch.name || "-") +
            "</td><td>" +
            escapeHtml((ch.apk_subdir || "").slice(0, 12) || "-") +
            "</td><td>" +
            escapeHtml((ch.build_param || "").slice(0, 20) || "-") +
            "</td><td><button type='button' class='channel-edit-btn' data-channel-id='" +
            chId +
            "'>编辑</button> <button type='button' class='channel-delete-btn' data-channel-id='" +
            chId +
            "'>删除</button></td></tr>"
          );
        })
        .join("");
    }

    function load() {
      fetch("/admin/channels", { credentials: "same-origin" })
        .then(function (r) { return r.json(); })
        .then(function (d) {
          cache = d.channels || [];
          renderTable();
        })
        .catch(function () {
          cache = [];
          renderTable();
        });
    }

    function submit() {
      var editingId = el("channelFormEditingId").value || "";
      var id = el("channelFormId").value.trim();
      var name = el("channelFormName").value.trim();
      var order = el("channelFormOrder").value;
      var desc = el("channelFormDesc").value.trim();
      var apkSubdir = String((el("channelFormApkSubdir") || {}).value || "").trim();
      var buildParam = String((el("channelFormBuildParam") || {}).value || "").trim();
      if (!id || !name) {
        alert("请填写渠道 ID 和名称");
        return;
      }
      var payload = {
        id: id,
        name: name,
        order: order,
        description: desc,
        apk_subdir: apkSubdir,
        build_param: buildParam
      };
      var url = editingId ? "/admin/channels/update" : "/admin/channels/create";
      fetch(url, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
        credentials: "same-origin"
      })
        .then(function (r) { return r.json(); })
        .then(function (d) {
          if (d.error) {
            alert(d.error);
            return;
          }
          resetForm();
          load();
        });
    }

    function remove(id) {
      if (!id) return;
      if (!confirm("确定删除渠道 " + id + "？")) return;
      fetch("/admin/channels/delete/" + encodeURIComponent(id), {
        method: "DELETE",
        credentials: "same-origin"
      })
        .then(function (r) { return r.text(); })
        .then(function (text) {
          var d = JSON.parse(text || "{}");
          if (d.error) alert(d.error);
          else load();
        })
        .catch(function () {
          alert("删除失败");
        });
    }

    function handleClick(e) {
      var channelEdit = e.target.closest(".channel-edit-btn");
      if (channelEdit) {
        var cid = channelEdit.getAttribute("data-channel-id");
        var ch = cache.find(function (c) { return c.id === cid; });
        if (!ch) return true;
        el("channelFormEditingId").value = ch.id || "";
        el("channelFormId").value = ch.id || "";
        el("channelFormId").disabled = true;
        el("channelFormName").value = ch.name || "";
        el("channelFormOrder").value = String(ch.order != null ? ch.order : 0);
        el("channelFormDesc").value = ch.description || "";
        if (el("channelFormApkSubdir")) el("channelFormApkSubdir").value = ch.apk_subdir || "";
        if (el("channelFormBuildParam")) el("channelFormBuildParam").value = ch.build_param || "";
        return true;
      }
      var channelDel = e.target.closest(".channel-delete-btn");
      if (channelDel) {
        remove(channelDel.getAttribute("data-channel-id"));
        return true;
      }
      return false;
    }

    function bind() {
      if (el("btnResetChannelForm")) el("btnResetChannelForm").onclick = resetForm;
      if (el("btnSubmitChannelForm")) el("btnSubmitChannelForm").onclick = submit;
    }

    return {
      resetForm: resetForm,
      load: load,
      submit: submit,
      remove: remove,
      bind: bind,
      handleClick: handleClick,
      getCache: function () { return cache; }
    };
  }

  global.ProjectListChannels = { create: create };
})(window);
