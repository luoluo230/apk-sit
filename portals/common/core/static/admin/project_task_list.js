window.TaskCards = (() => {
  const field = id => document.getElementById(id);
  function element(tag, cls, text) {
    const node = document.createElement(tag);
    node.className = cls;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function filtered(tasks) {
    const term = field("taskFilter").value.toLowerCase().trim();
    const status = field("taskFilterStatus").value;
    const urgency = Number(field("taskFilterUrgency").value);
    const deadline = field("taskFilterOverdue").value;
    const rows = tasks.filter(task =>
      (!window._showOnlyMine || task.current_assignee === window._myUsername) &&
      (!term || [task.title, task.content, task.environment_label].some(text => (text || "").toLowerCase().includes(term))) &&
      (!status || task.status === status) && (!urgency || task.urgency === urgency) &&
      (!deadline || task.deadline_state === deadline));
    const key = field("taskSortBy").value;
    const byText = name => (a, b) => (a[name] || "").localeCompare(b[name] || "");
    const order = {status: byText("status"), urgency: (a, b) => b.urgency - a.urgency,
      start_time: byText("start_time"), role: byText("current_assignee"),
      remaining: (a, b) => (a.end_time || "9999").localeCompare(b.end_time || "9999")};
    if (order[key]) rows.sort(order[key]);
    return rows;
  }

  function taskActions(task) {
    const group = element("div", "task-actions");
    function add(label, action, cls = "") {
      const button = element("button", cls, label);
      button.type = "button";
      button.addEventListener("click", () => action(task.id));
      group.append(button);
    }
    if (task.can_edit) add("编辑", openEditTask);
    if (task.can_handoff) {
      add("标记状态", openStatusModal);
      add("流转", openHandoffModal);
    }
    add("流转日志", showFlowLog);
    add("评论 (" + (task.comments || []).length + ")", showComments);
    if (task.can_delete) add("删除", deleteTask, "remove");
    return group;
  }

  function fileUrl(url) {
    if (typeof url !== "string") return false;
    const prefix = "/admin/projects/" + encodeURIComponent(PROJECT_ID) + "/tasks/file/";
    return url.startsWith(prefix) && !url.slice(prefix.length).includes("/")
      && !url.includes(String.fromCharCode(92)) && !url.includes("..");
  }

  function shortDate(value) {
    const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value);
    if (!match) return value;
    const [, year, month, day] = match;
    const prefix = Number(year) === new Date().getFullYear() ? "" : year + " 年 ";
    return prefix + Number(month) + " 月 " + Number(day) + " 日";
  }

  function card(task, compact, colors) {
    const li = element("li", "team-task");
    li.dataset.taskId = task.id;
    const head = element("div", "task-head");
    if (task.can_delete) {
      const check = element("input", "task-check");
      check.type = "checkbox";
      check.dataset.taskId = task.id;
      check.setAttribute("aria-label", "选择任务 " + task.title);
      head.append(check);
    }
    head.append(element("strong", "", task.title));
    const tone = {not_started: "amber", in_progress: "blue", pending_review: "amber", review_failed: "red",
      done: "green", review_passed: "green"}[task.status] || "muted";
    head.append(element("span", "record-tag " + tone, STATUS_LABELS[task.status] || task.status));
    li.append(head);
    if (task.content) {
      const content = element("p", "task-description", task.content);
      if (compact) content.classList.add("short");
      li.append(content);
    }
    for (const item of task.attachments || []) {
      const url = item.url || "";
      if (!fileUrl(url)) continue;
      const link = element("a", "task-file", item.name || "查看附件");
      link.href = url;
      link.target = "_blank";
      link.rel = "noopener";
      li.append(link);
    }
    const foot = element("div", "task-foot");
    const meta = element("div", "task-meta");
    const name = task.current_assignee || "未分配";
    const avatar = element("span", "task-avatar " + (colors.get(name) || "blue"), Array.from(name)[0]);
    avatar.setAttribute("aria-hidden", "true");
    meta.append(avatar, element("b", "task-person", name));
    const dates = [task.start_time, task.end_time].filter(Boolean);
    if (task.env_key) {
      const suffix = task.environment_inactive ? "（已停用，请重选）" : "";
      meta.append(element("span", task.environment_inactive ? "record-tag amber" : "task-environment",
        (task.environment_label || task.env_key) + suffix));
    }
    if (dates.length) {
      const prefix = dates.length === 2 ? "" : task.end_time ? "截止 " : "开始 ";
      const summary = element("span", "task-dates", prefix + dates.map(shortDate).join(" 至 "));
      summary.title = prefix + dates.join(" 至 ");
      meta.append(summary);
    }
    if (task.urgency > 1) meta.append(element("span", "record-tag " +
      (task.urgency === 5 ? "red" : task.urgency === 4 ? "amber" : "muted"), "紧急 " + task.urgency));
    if (task.deadline_state === "overdue") meta.append(element("span", "record-tag red", "已超时"));
    if (task.deadline_state === "soon") meta.append(element("span", "record-tag amber", "即将超时"));
    foot.append(meta, taskActions(task));
    li.append(foot);
    return li;
  }

  function render(tasks) {
    const list = field("taskList");
    const compact = window._taskViewMode === "thumb";
    list.className = compact ? "task-cards" : "task-rows";
    const colors = new Map();
    for (const {current_assignee: name} of tasks) {
      if (name && !colors.has(name)) colors.set(name, ["blue", "green", "amber"][colors.size % 3]);
    }
    const rows = TaskNavigation.slice(filtered(tasks)).map(task => card(task, compact, colors));
    list.replaceChildren(...rows);
    TaskNavigation.syncSelection();
    if (!rows.length) list.append(element("li", "studio-empty", "暂无任务，请检查筛选条件或稍后再试。"));
    TaskNavigation.focusTarget();
  }

  return {render, fileUrl};
})();
