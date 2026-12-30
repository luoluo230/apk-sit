window.TaskActions = (() => {
  const el = id => document.getElementById(id);
  const endpoint = suffix => "/admin/projects/" + encodeURIComponent(PROJECT_ID) + "/tasks/" + suffix;
  function save(button, path, body, success, method = "POST", headers = {}) {
    return PortalUI.run("tasks:" + path, button, async () => {
      const options = {method, headers};
      if (body) {
        options.body = JSON.stringify(body);
        options.headers = {"Content-Type": "application/json"};
      }
      let result;
      try {
        result = await PortalUI.request(endpoint(path), options);
        if (!result.success) throw new Error("未收到操作确认，请刷新核实。");
      } catch (error) {
        PortalUI.notify(error.message, "error");
        return;
      }
      success(result);
      await loadTasks();
    });
  }

  async function remove(ids) {
    if (!ids.length) return PortalUI.notify("请勾选要删除的任务", "error");
    const selected = window._allTasks.filter(t => ids.includes(t.id) && t.can_delete);
    if (!selected.length || ids.length !== selected.length) return;
    const single = ids.length === 1;
    const allowed = await PortalUI.confirmAction({
      title: single ? "删除任务" : "批量删除任务", message: "删除后无法恢复。",
      details: {"任务": selected.map(item => item.title).join("、")}, action: "删除"
    });
    if (!allowed) return;
    return save(null, single ? encodeURIComponent(ids[0]) : "batch-delete",
      single ? null : {
        task_ids: ids,
        expected_revisions: Object.fromEntries(selected.map(t => [t.id, t.deletion_revision]))
      }, () => PortalUI.notify("已删除"), single ? "DELETE" : "POST",
      single ? {"X-Task-Revision": selected[0].deletion_revision} : {});
  }

  function comment(editing) {
    const id = editing ? window._editTaskId : window._commentTaskId;
    const field = el(editing ? "editTaskNewComment" : "newCommentContent");
    const content = field.value.trim();
    if (!id || !content) return PortalUI.notify("请输入评论", "error");
    const button = el(editing ? "editTaskBtnComment" : "btnAddComment");
    return save(button, encodeURIComponent(id) + "/comment", {content}, result => {
      const task = window._allTasks.find(t => t.id === id);
      if (!task || id !== (editing ? window._editTaskId : window._commentTaskId)) return;
      task.comments = [...(task.comments || []), {user: result.user, content, at: result.at}];
      if (editing) {
        renderEditTaskComments(task.comments);
        field.value = "";
      } else showComments(id);
    });
  }

  function status() {
    const id = window._statusModalTaskId;
    const status = el("statusModalSelect").value;
    if (!id || !status) return;
    return save(el("statusModal").querySelector(".pm-btn--primary"), encodeURIComponent(id) + "/update-status",
      {status, expected_revision: el("statusModal").dataset.revision}, () => {
        el("statusModal").classList.add("hidden");
        PortalUI.notify("已更新");
      });
  }

  function create(payload) {
    return save(el("btnCreateTask"), "create", payload, () => {
      el("createTaskModal").classList.add("is-hidden");
      window._newTaskAttachments = [];
      PortalUI.notify("已创建");
    });
  }

  function edit(id, payload) {
    return save(el("editTaskModal").querySelector(".pm-modal-foot .pm-btn--primary"),
      encodeURIComponent(id), {...payload, expected_revision: el("editTaskModal").dataset.revision}, () => {
        el("editTaskModal").classList.add("hidden");
        PortalUI.notify("已保存");
      }, "PUT");
  }

  return {remove, comment, status, create, edit};
})();
