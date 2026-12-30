(() => {
  "use strict";
  const body = document.getElementById("usersTable");
  const search = document.getElementById("userSearch");
  const pager = document.querySelector(".account-pager");
  const pageSize = 8;
  const roles = {user: "普通用户", admin: "管理员", super_admin: "超级管理员"};
  let selectedUser = new URLSearchParams(location.search).get("username") || "";
  if (selectedUser) search.value = selectedUser;
  let users = null;
  let page = 1;
  let revision = 0;
  let openMenu = null;
  let rows = new WeakMap();

  function element(tag, text, cls) {
    const el = document.createElement(tag);
    if (text != null) el.textContent = text;
    if (cls) el.className = cls;
    return el;
  }

  function button(text, callback, action) {
    const btn = element("button", text);
    btn.type = "button";
    if (action) btn.dataset.action = action;
    btn.addEventListener("click", callback);
    return btn;
  }

  function closeMenu(restore = false) {
    if (!openMenu) return;
    openMenu.open = false;
    openMenu.lastElementChild.style.top = "";
    if (restore) openMenu.querySelector("summary").focus();
    openMenu = null;
  }

  function positionMenu(details) {
    const menu = details.lastElementChild;
    const rect = details.firstElementChild.getBoundingClientRect();
    const height = menu.offsetHeight;
    const top = rect.bottom + 4 + height > innerHeight ? rect.top - height - 4 : rect.bottom + 4;
    menu.style.top = Math.max(4, top) + "px";
    menu.style.left = Math.max(4, Math.min(rect.right - menu.offsetWidth, innerWidth - menu.offsetWidth - 4)) + "px";
  }

  function actions(user) {
    const name = user.username;
    if (name === "admin") return element("small", "受保护");
    const group = element("div", null, "account-actions");
    const details = element("details");
    const menu = element("div", null, "account-menu");
    menu.append(button("重置密码", () => openResetPwd(name), "password"));
    if (name !== CURRENT_USER) {
      menu.append(button(user.disabled ? "启用" : "禁用", () => toggleUser(name, !user.disabled), "toggle"),
                  button("删除", () => deleteUser(name), "delete"));
    } else {
      menu.append(element("small", "当前账号不可禁用或删除"));
    }
    details.append(element("summary", "更多"), menu);
    details.addEventListener("toggle", () => {
      if (!details.open || !details.isConnected) return;
      if (openMenu !== details) closeMenu();
      openMenu = details;
      positionMenu(details);
    });
    group.append(button("权限", () => editUser(name), "edit"), details);
    return group;
  }

  document.addEventListener("click", event => {
    if (openMenu && !openMenu.querySelector("summary").contains(event.target)) closeMenu();
  });
  document.addEventListener("keydown", event => {
    if (event.key === "Escape" && openMenu) {
      event.preventDefault();
      closeMenu(true);
    }
  });
  document.addEventListener("focusin", event => {
    if (openMenu && !openMenu.contains(event.target)) closeMenu();
  });
  document.addEventListener("scroll", event => {
    if (openMenu && !openMenu.contains(event.target)) closeMenu();
  }, true);
  window.addEventListener("resize", () => closeMenu());

  function names(values, labels) {
    return values.map(key => Object.hasOwn(labels, key) ? labels[key] : key).join("、") || "无";
  }

  function rowFor(user, index) {
    if (rows.has(user)) return rows.get(user);
    const row = element("tr");
    row.dataset.username = user.username;
    const person = element("div", null, "account-person");
    const avatar = element("span", Array.from(user.username)[0], "account-avatar");
    avatar.setAttribute("aria-hidden", "true");
    avatar.dataset.tone = index % 3;
    person.append(avatar, element("strong", user.username));
    const identity = row.insertCell();
    identity.title = user.username + " · 创建时间 " + (user.created_at || "—").slice(0, 19).replace("T", " ");
    identity.append(person);
    row.insertCell().append(element("span", roles[user.role], "account-tag"));
    const limited = user.role === "user";
    const modules = user.allowed_modules || [];
    const labels = {...MODULE_NAMES, projects: "项目", docs: "文档", reports: "报表", approval: "审批", notifications: "消息"};
    const permissions = limited && modules.includes("*") ? "全部（不含用户管理和系统设置）" : names(modules, labels);
    const scopes = names(user.allowed_scopes || [], SCOPE_NAMES);
    for (const value of [permissions, scopes]) {
      const cell = row.insertCell();
      cell.textContent = cell.title = limited ? value : "全部";
      if (limited && value === permissions && !modules.includes("*")) cell.title = names(modules, MODULE_NAMES);
    }
    row.insertCell().append(element("span", user.disabled ? "停用" : "正常",
                                    "account-tag " + (user.disabled ? "disabled" : "enabled")));
    const login = row.insertCell();
    login.title = (user.last_login || "").slice(0, 19).replace("T", " ");
    login.textContent = login.title.slice(5, 16) || "—";
    row.insertCell().append(actions(user));
    rows.set(user, row);
    return row;
  }

  function showStatus(text, retry = false) {
    body.replaceChildren();
    const cell = body.insertRow().insertCell();
    cell.colSpan = 7;
    cell.className = "account-status";
    cell.setAttribute("role", retry ? "alert" : "status");
    cell.textContent = text;
    if (retry) cell.append(button("重试", loadUsers));
    pager.hidden = true;
  }

  function paginate(count, total) {
    const controls = [element("span", "共 " + count + " 条"), element("span", "每页 8 条")];
    function add(label, target, description) {
      const btn = button(label, () => {
        page = target;
        render();
        pager.querySelector("[aria-current]").focus({preventScroll: true});
      });
      btn.setAttribute("aria-label", description);
      btn.disabled = target < 1 || target > total;
      if (target === page) btn.setAttribute("aria-current", "page");
      controls.push(btn);
    }
    add("‹", page - 1, "上一页");
    const start = Math.max(1, Math.min(page - 2, total - 4));
    for (let i = start; i <= Math.min(total, start + 4); i++) add(i, i, "第 " + i + " 页");
    add("›", page + 1, "下一页");
    pager.replaceChildren(...controls);
    pager.hidden = false;
  }

  function render() {
    if (!users) return;
    closeMenu();
    const key = search.value.trim().toLowerCase();
    const matches = selectedUser ? users.filter(user => user.username === selectedUser) :
      key ? users.filter(user => user.username.toLowerCase().includes(key) ||
      user.role.includes(key) || roles[user.role]?.includes(key)) : users;
    if (!matches.length) {
      showStatus(users.length ? "没有匹配的成员，请修改搜索条件。" : "暂无成员，请点击「添加用户」创建账号。");
      return;
    }
    const total = Math.ceil(matches.length / pageSize);
    page = Math.min(page, total);
    const offset = (page - 1) * pageSize;
    const next = matches.slice(offset, offset + pageSize).map(rowFor);
    if (body.children.length !== next.length || next.some((row, i) => row !== body.children[i])) {
      body.replaceChildren(...next);
    }
    paginate(matches.length, total);
  }

  async function loadUsers() {
    const id = ++revision;
    closeMenu();
    users = null;
    showStatus("正在加载成员…");
    try {
      const response = await fetch("/admin/users/list");
      const data = await response.json();
      if (id !== revision) return;
      if (!response.ok || !Array.isArray(data.users)) throw new Error("list");
      rows = new WeakMap();
      users = data.users;
      render();
    } catch {
      if (id !== revision) return;
      users = null;
      showStatus("成员列表加载失败。", true);
    }
  }

  window.accountWrite = (path, payload, message, trigger) => {
    const init = payload == null ? {method: "DELETE"} : {method: "POST", body: payload};
    if (payload && !(payload instanceof FormData)) {
      init.body = JSON.stringify(payload);
      init.headers = {"Content-Type": "application/json"};
    }
    const key = "accounts:" + JSON.stringify([path, payload?.username]);
    return PortalUI.run(key, trigger, async () => {
      try {
        const data = await PortalUI.request("/admin/users/" + path, init);
        if (data?.ok !== true && data?.success !== true) throw new Error("未收到确认，请刷新核实。");
        PortalUI.notify(typeof message === "function" ? message(data) : message);
        loadUsers();
        return true;
      } catch (error) {
        PortalUI.notify(error.message, "error");
        return false;
      }
    });
  };
  search.addEventListener("input", () => {
    if (selectedUser) {
      selectedUser = "";
      const url = new URL(location.href);
      url.searchParams.delete("username");
      history.replaceState(history.state, "", url);
    }
    page = 1;
    render();
  });
  loadUsers();
})();
