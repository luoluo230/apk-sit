/* Project task filters, direct links and the handoff dialog. */
window.TaskNavigation = (() => {
  const byId = id => document.getElementById(id);
  const fields = {
    q: "taskFilter", status: "taskFilterStatus", urgency: "taskFilterUrgency",
    overdue: "taskFilterOverdue", sort: "taskSortBy"
  };
  const size = 20;
  let loaded = false;
  let page = 1;
  let target = "";
  let lastFocus = "";

  function init() {
    const params = new URLSearchParams(location.search);
    target = params.get("task_id") || "";
    page = Math.max(1, parseInt(params.get("page"), 10) || 1);
    window._showOnlyMine = params.get("mine") === "1";
    window._taskViewMode = params.get("view") === "cards" ? "thumb" : "list";
    if (["urgency", "overdue", "sort"].some(k => params.has(k) && params.get(k) !== "default")) {
      document.querySelector(".task-filter-more").open = true;
    }
    for (const [key, id] of Object.entries(fields)) {
      const field = byId(id);
      if (params.has(key)) field.value = params.get(key);
      if (field.selectedIndex === -1) field.selectedIndex = 0;
      if (field.tagName === "SELECT") field.onchange = reset;
      else field.oninput = reset;
    }
    byId("btnMyTasks").onclick = () => { window._showOnlyMine = true; reset(); };
    byId("btnAllTasks").onclick = () => { window._showOnlyMine = false; reset(); };
    byId("btnViewList").onclick = () => changeView("list");
    byId("btnViewThumb").onclick = () => changeView("thumb");
    byId("taskPrevious").onclick = () => turn(page - 1);
    byId("taskNext").onclick = () => turn(page + 1);
    byId("taskRetry").onclick = () => loadTasks();
    byId("taskList").addEventListener("change", event => {
      if (event.target.matches(".task-check")) syncSelection();
    });
    syncButtons();
  }

  function syncSelection() {
    const count = byId("taskList").querySelectorAll(".task-check:checked").length;
    const button = byId("btnBatchDelete");
    button.hidden = !loaded || !count;
    button.textContent = count ? "批量删除（" + count + "）" : "批量删除";
  }

  function syncButtons() {
    for (const [id, active] of Object.entries({
      btnMyTasks: window._showOnlyMine, btnAllTasks: !window._showOnlyMine,
      btnViewList: window._taskViewMode === "list", btnViewThumb: window._taskViewMode === "thumb"
    })) {
      byId(id).classList.toggle("pm-btn--primary", active);
      byId(id).setAttribute("aria-pressed", String(active));
    }
  }

  function changeView(mode) {
    window._taskViewMode = mode;
    applyFilters();
  }

  function applyFilters() {
    syncButtons();
    if (loaded) renderTasks(window._allTasks);
    else remember();
  }

  function turn(next) {
    page = next;
    lastFocus = target = "";
    applyFilters();
  }

  function reset() { turn(1); }

  function loading() {
    loaded = false;
    byId("taskRetry").disabled = true;
    byId("taskNotice").textContent = "正在加载任务…";
    byId("taskList").setAttribute("aria-busy", "true");
    byId("taskList").inert = true;
    byId("taskPage").hidden = true;
    byId("btnBatchDelete").hidden = true;
    byId("taskStats").textContent = "";
  }

  function ready() {
    loaded = true;
    byId("taskList").removeAttribute("aria-busy");
    byId("taskList").inert = false;
    byId("taskRetryPanel").hidden = true;
  }

  function error(message) {
    loaded = false;
    byId("taskList").removeAttribute("aria-busy");
    byId("taskList").inert = false;
    byId("taskRetry").disabled = false;
    window._allTasks = [];
    byId("btnOpenCreateTask").hidden = true;
    byId("btnBatchDelete").hidden = true;
    byId("taskList").replaceChildren();
    byId("taskStats").textContent = "";
    byId("taskPage").hidden = true;
    byId("taskNotice").textContent = message || "任务加载失败，请重试";
    byId("taskRetryPanel").hidden = false;
  }

  function slice(rows) {
    const index = target ? rows.findIndex(row => row.id === target) : -1;
    const pages = Math.max(1, Math.ceil(rows.length / size));
    if (index >= 0) page = 1 + Math.floor(index / size);
    page = Math.max(1, Math.min(page, pages));
    byId("taskNotice").textContent = target && index < 0 ? "未找到对应任务，请检查筛选条件或重新选择" : "";
    const multiple = pages > 1;
    const filtered = rows.length !== window._allTasks.length;
    byId("taskPage").hidden = !rows.length || (!multiple && !filtered);
    byId("taskPrevious").hidden = byId("taskNext").hidden = !multiple;
    const prefix = multiple ? "第 " + page + " / " + pages + " 页，" : "筛选结果";
    byId("taskPageLabel").textContent = prefix + "共 " + rows.length + " 条";
    byId("taskPrevious").disabled = page === 1;
    byId("taskNext").disabled = page === pages;
    remember();
    return rows.slice((page - 1) * size, page * size);
  }

  function remember() {
    const url = new URL(location.href);
    const values = { task_id: target, page, view: window._taskViewMode === "thumb" ? "cards" : "", mine: window._showOnlyMine ? "1" : "" };
    for (const [key, id] of Object.entries(fields)) values[key] = byId(id).value;
    for (const [key, value] of Object.entries(values)) {
      if (value) url.searchParams.set(key, value);
      else url.searchParams.delete(key);
    }
    if (url.href !== location.href) history.replaceState(history.state, "", url);
  }

  function focusTarget() {
    if (!target) return;
    const card = Array.from(byId("taskList").children).find(row => row.dataset.taskId === target);
    if (!card) return;
    card.style.outline = "2px solid #1677ff";
    if (lastFocus === target) return;
    card.tabIndex = -1;
    card.focus({ preventScroll: true });
    card.scrollIntoView({ block: "center" });
    lastFocus = target;
  }

  async function handoff(button) {
    const id = window._handoffModalTaskId;
    const user = byId("handoffModalSelect").value;
    const error = byId("handoffError");
    if (!id || !user) {
      error.textContent = "请选择流转对象";
      return;
    }
    if (button.disabled) return;
    button.disabled = true;
    error.textContent = "";
    try {
      const res = await fetch("/admin/projects/" + encodeURIComponent(PROJECT_ID) + "/tasks/" +
        encodeURIComponent(id) + "/handoff", {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ passed_to_user: user, expected_revision: byId("handoffModal").dataset.revision })
        });
      const data = await res.json();
      if (!res.ok || !data.success) {
        error.textContent = data.error || "任务流转失败，请重试";
        return;
      }
      byId("handoffModal").classList.add("hidden");
      await loadTasks();
      if (!byId("taskNotice").textContent) byId("taskNotice").textContent = "任务已流转给 " + user;
    } catch {
      error.textContent = "无法确认流转结果，请重试或刷新核对";
    } finally {
      button.disabled = false;
    }
  }

  return { init, loading, ready, slice, syncSelection, focusTarget, error, handoff };
})();
