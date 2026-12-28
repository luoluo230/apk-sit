/**
 * 项目列表 — 创建/编辑参与者。
 */
(function (global) {
  "use strict";

  function create(ctx) {
    var el = ctx.el;
    var escapeHtml = ctx.escapeHtml || function (s) { return String(s == null ? "" : s); };
    var openModal = ctx.openModal || function () {};
    var closeModal = ctx.closeModal || function () {};
    var newList = [];
    var editList = [];
    var ctxName = "";
    var pendingUser = "";

    function itemHtml(which, p) {
      return (
        "<li class='p01-participant-item'><span class='p01-participant-item__who'>" +
        escapeHtml(p.user) +
        " <em>" +
        escapeHtml(p.role) +
        "</em></span><span class='p01-participant-item__actions'><button type='button' data-edit-participant='" +
        which +
        "' data-user='" +
        escapeHtml(p.user) +
        "'>编辑</button><button type='button' data-remove-participant='" +
        which +
        "' data-user='" +
        escapeHtml(p.user) +
        "'>删除</button></span></li>"
      );
    }

    function render(which) {
      var ul = el(which === "new" ? "newParticipantsList" : "editParticipantsList");
      if (!ul) return;
      var list = which === "new" ? newList : editList;
      ul.innerHTML =
        list.map(function (p) { return itemHtml(which, p); }).join("") ||
        "<li class='p01-participant-empty'>暂无参与人员，可在上方添加</li>";
    }

    function add(which) {
      var inputId = which === "new" ? "newParticipantUser" : "editParticipantUser";
      var u = String((el(inputId) || {}).value || "").trim();
      if (!u) {
        alert("请输入用户名");
        return;
      }
      var list = which === "new" ? newList : editList;
      fetch("/admin/projects/validate-username?username=" + encodeURIComponent(u))
        .then(function (r) { return r.json(); })
        .then(function (d) {
          if (!d.exists) {
            alert("用户不存在或已禁用");
            return;
          }
          if (list.some(function (p) { return p.user === u; })) {
            alert("已添加过");
            return;
          }
          ctxName = which;
          pendingUser = u;
          el("roleModalUsername").textContent = u;
          el("roleModalRole").value = "其他";
          openModal("participantRoleModal");
        });
    }

    function confirmRole() {
      var r = String((el("roleModalRole") || {}).value || "其他");
      var arr = ctxName === "new" ? newList : editList;
      var exists = arr.find(function (x) { return x.user === pendingUser; });
      if (exists) exists.role = r;
      else {
        arr.push({ user: pendingUser, role: r });
        if (ctxName === "new") el("newParticipantUser").value = "";
        else el("editParticipantUser").value = "";
      }
      render(ctxName === "new" ? "new" : "edit");
      closeModal("participantRoleModal");
    }

    function editRole(which, user) {
      var arr = which === "new" ? newList : editList;
      var p = arr.find(function (x) { return x.user === user; });
      if (!p) return;
      ctxName = which;
      pendingUser = user;
      el("roleModalUsername").textContent = user;
      el("roleModalRole").value = p.role;
      openModal("participantRoleModal");
    }

    function remove(which, user) {
      if (which === "new") {
        newList = newList.filter(function (p) { return p.user !== user; });
        render("new");
      } else {
        editList = editList.filter(function (p) { return p.user !== user; });
        render("edit");
      }
    }

    function bind() {
      if (el("btnAddNewParticipant")) {
        el("btnAddNewParticipant").onclick = function () { add("new"); };
      }
      if (el("btnAddEditParticipant")) {
        el("btnAddEditParticipant").onclick = function () { add("edit"); };
      }
      if (el("btnConfirmParticipantRole")) {
        el("btnConfirmParticipantRole").onclick = confirmRole;
      }
    }

    function handleClick(e) {
      var editBtn = e.target.closest("[data-edit-participant]");
      if (editBtn) {
        editRole(editBtn.getAttribute("data-edit-participant"), editBtn.getAttribute("data-user"));
        return true;
      }
      var removeBtn = e.target.closest("[data-remove-participant]");
      if (removeBtn) {
        remove(removeBtn.getAttribute("data-remove-participant"), removeBtn.getAttribute("data-user"));
        return true;
      }
      return false;
    }

    return {
      bind: bind,
      handleClick: handleClick,
      renderNew: function () { render("new"); },
      renderEdit: function () { render("edit"); },
      resetNew: function () { newList = []; render("new"); },
      setEdit: function (rows) {
        editList = Array.isArray(rows) ? rows.slice() : [];
        render("edit");
      },
      getNew: function () { return newList.slice(); },
      getEdit: function () { return editList.slice(); }
    };
  }

  global.ProjectListParticipants = { create: create };
})(window);
