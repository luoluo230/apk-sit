window.ProjectListView = function (el, cards) {
  "use strict";
  const controls = {
    q: el("p01Search"), status: el("p01FilterStatus"), platform: el("p01Platform"),
    sort: el("p01Sort"), owner: el("p01FilterOwner"), health: el("p01FilterHealth"),
  };
  const grid = el("p01CardGrid"), table = el("p01TablePanel"), pager = el("p01Pagination");
  const box = el("p01Message"), reset = el("p01ResetFilters"), clear = el("p01ClearFilters");
  const query = new URLSearchParams(location.search);
  let page = Math.max(1, parseInt(query.get("page"), 10) || 1);
  const sizes = [6, 12, 24, 48];
  let size = sizes.includes(+query.get("size")) ? +query.get("size") : 6;
  let view = query.get("view") === "table" ? "table" : "card";
  const owners = new Map();
  let pending, ready = false;
  const state = {projects: []};

  function options(control, label, values) {
    const unique = new Set(values.filter(Boolean));
    control.replaceChildren(new Option(label, ""), ...Array.from(unique, v => new Option(v, v)));
  }

  function updateQuery() {
    const url = new URL(location.href);
    for (const [key, control] of Object.entries(controls)) {
      if (control.value && control.value !== "updated") url.searchParams.set(key, control.value);
      else url.searchParams.delete(key);
    }
    for (const [key, value] of Object.entries({view, page, size})) url.searchParams.set(key, value);
    history.replaceState(null, "", url);
  }

  function filterRows() {
    const {q, status, platform, owner, health, sort} = controls;
    const term = q.value.trim().toLowerCase();
    const rows = state.projects.filter(p =>
      (!status.value || status.value === p.label || (status.value === "仅活跃" && p.status !== "archived")) &&
      (!platform.value || p.platforms.includes(platform.value)) &&
      (!owner.value || owner.value === p.owner) && (!health.value || health.value === p.health_state) &&
      (!term || [p.id, p.name, p.name_en, p.intro, p.owner].some(v => v?.toLowerCase().includes(term))));
    const key = sort.value === "created" ? "created_at" : "updated_at";
    return rows.sort((a, b) => sort.value === "name" ? a.name.localeCompare(b.name, "zh-CN")
      : (Date.parse(b[key]) || 0) - (Date.parse(a[key]) || 0));
  }

  function message(title, text, label, callback) {
    grid.hidden = table.hidden = pager.hidden = true;
    box.hidden = false;
    box.querySelector("h2").textContent = title;
    box.querySelector("p").textContent = text;
    reset.hidden = !callback;
    reset.textContent = label || "";
    reset.onclick = callback || null;
  }

  function paginate(count, pages) {
    pager.replaceChildren(`共 ${count} 个项目`);
    const select = document.createElement("select");
    select.setAttribute("aria-label", "每页项目数");
    for (const n of sizes) select.add(new Option(`每页 ${n} 个`, n, false, size === n));
    select.onchange = () => { size = +select.value; first(); };
    pager.append(select);
    function button(text, label, go) {
      const b = document.createElement("button");
      b.setAttribute("aria-label", label);
      b.textContent = text;
      b.disabled = go < 1 || go > pages;
      if (go === page) b.setAttribute("aria-current", "page");
      b.onclick = () => { page = go; render(); };
      pager.append(b);
    }
    button("‹", "上一页", page - 1);
    for (let i = Math.max(1, page - 2); i <= Math.min(pages, page + 2); i++) button(i, `第 ${i} 页`, i);
    button("›", "下一页", page + 1);
    if (pages > 5) {
      const jump = document.createElement("input");
      Object.assign(jump, {type: "number", min: 1, max: pages, value: page});
      jump.setAttribute("aria-label", "跳至页码");
      jump.onchange = () => { if (jump.checkValidity() && jump.value) { page = +jump.value; render(); } };
      pager.append(jump);
    }
  }

  function render() {
    document.querySelectorAll(".pl-views button").forEach(b => b.setAttribute("aria-pressed", b.dataset.view === view));
    el("plClearQuery").hidden = !controls.q.value;
    if (!ready) return;
    const rows = filterRows(), pages = Math.ceil(rows.length / size);
    page = Math.max(1, Math.min(page, pages));
    updateQuery();
    clear.hidden = !controls.owner.value && !controls.health.value;
    clear.textContent = [controls.owner.value, controls.health.value && controls.health.selectedOptions[0].text, "清除筛选"].filter(Boolean).join(" · ");
    if (!state.projects.length) return message("暂无可见项目", "新建项目，或联系负责人授予访问权限。", "新建项目", () => el("p01New").click());
    if (!rows.length) return message("没有匹配的项目", "试试其他关键词，或清除筛选查看全部项目。", "清除筛选", () => resetFilters());
    const items = rows.slice((page - 1) * size, page * size);
    box.hidden = true;
    pager.hidden = false;
    grid.hidden = view !== "card";
    table.hidden = !grid.hidden;
    grid.replaceChildren(...(grid.hidden ? [] : items.map(p => cards.card(p, owners))));
    el("p01TableBody").replaceChildren(...(table.hidden ? [] : items.map(cards.tableRow)));
    paginate(rows.length, pages);
  }

  function first() { page = 1; render(); }
  function resetFilters(status = "") {
    for (const key of ["q", "status", "platform", "owner", "health"]) controls[key].value = "";
    controls.status.value = status;
    first();
  }

  async function loadProjects() {
    pending?.abort();
    const controller = pending = new AbortController();
    ready = false;
    message("正在加载项目…", "");
    try {
      const {projects} = await PortalUI.request("/api/admin/projects/cards", {signal: controller.signal});
      if (controller.signal.aborted) return;
      state.projects = projects.map(cards.prepare);
      const all = state.projects;
      owners.clear();
      for (const p of all) if (!owners.has(p.owner)) owners.set(p.owner, ["info", "dev", "success", "warning", "muted"][owners.size % 5]);
      const params = new URLSearchParams(location.search);
      options(controls.owner, "全部负责人", owners.keys() && [...owners.keys()]);
      options(controls.status, "全部状态", ["仅活跃", "已归档", ...all.map(p => p.label)]);
      options(controls.platform, "全部平台", all.flatMap(p => p.platforms));
      for (const [key, c] of Object.entries(controls)) {
        if (key !== "q" && params.has(key) && [...c.options].some(o => o.value === params.get(key))) c.value = params.get(key);
      }
      ready = true;
      render();
    } catch (err) {
      if (!controller.signal.aborted) message(err.status === 403 ? "无项目访问权限" : "项目加载失败", err.message, "重试", loadProjects);
    }
  }

  controls.q.value = query.get("q") || "";
  for (const c of Object.values(controls)) c.addEventListener(c === controls.q ? "input" : "change", first);
  document.querySelectorAll(".pl-views button").forEach(b => b.onclick = () => { view = b.dataset.view; render(); });
  el("plClearQuery").onclick = () => {
    controls.q.value = "";
    first();
    controls.q.focus();
  };
  clear.onclick = () => resetFilters();
  el("p01QuickArchive").onclick = () => resetFilters("已归档");
  return {state, loadProjects, render};
};
