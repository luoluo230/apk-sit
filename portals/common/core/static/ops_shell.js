(() => {
  const app = document.querySelector(".ops-shell-app");
  if (!app) return;
  const projectId = app.dataset.projectId || "";
  const pageKey = app.dataset.page || "";
  const contextKeys = ["env_key", "channel_id", "platform", "version_name", "version_code", "release_order_id"];
  const current = new URLSearchParams(location.search);
  const favoriteKey = `pm_page_favorite_${projectId}_${pageKey}`;
  const groupFoldKey = "ops_shell_nav_group_folds_v1";
  let groupFolds = {};
  try {
    groupFolds = JSON.parse(localStorage.getItem(groupFoldKey) || "{}") || {};
  } catch (_) {
    groupFolds = {};
  }
  document.querySelectorAll("[data-nav-group]").forEach((group) => {
    const key = group.getAttribute("data-nav-group") || "";
    const toggle = group.querySelector("[data-nav-group-toggle]");
    if (!toggle) return;
    const hasActive = group.getAttribute("data-has-active") === "1";
    if (hasActive) {
      group.classList.remove("is-collapsed");
    } else if (Object.prototype.hasOwnProperty.call(groupFolds, key)) {
      group.classList.toggle("is-collapsed", !!groupFolds[key]);
    }
    toggle.setAttribute("aria-expanded", group.classList.contains("is-collapsed") ? "false" : "true");
    toggle.addEventListener("click", () => {
      const collapsed = group.classList.toggle("is-collapsed");
      toggle.setAttribute("aria-expanded", collapsed ? "false" : "true");
      groupFolds[key] = collapsed;
      localStorage.setItem(groupFoldKey, JSON.stringify(groupFolds));
    });
  });
  app.querySelectorAll('.ops-shell-nav a[href^="/admin/projects/"]').forEach((link) => {
    const url = new URL(link.href, location.origin);
    if (!projectId || url.pathname.split("/")[3] !== encodeURIComponent(projectId)) return;
    if (url.searchParams.has("env_key") && url.searchParams.get("env_key") !== current.get("env_key")) return;
    contextKeys.forEach((key) => {
      if (!url.searchParams.has(key) && current.get(key)) url.searchParams.set(key, current.get(key));
    });
    link.href = `${url.pathname}${url.search}${url.hash}`;
  });
  const trigger = document.querySelector("[data-context-trigger]");
  const menu = document.querySelector("[data-context-menu]");
  const projectsHost = document.querySelector("[data-context-projects]");
  const switchProject = (nextProject) => {
    if (!nextProject || nextProject === projectId) return;
    const base = "/admin/projects/" + encodeURIComponent(nextProject);
    // A service, order or channel selected in the old project is never portable.
    const section = location.pathname.split("/")[4];
    const portable = ["versions", "overview", "baas-gm", "casual-services", "server-management", "build-history"];
    location.assign(portable.includes(section) ? `${base}/${section}` : base);
  };
  const loadContextMenu = async () => {
    if (!projectsHost || projectsHost.dataset.loaded) return;
    projectsHost.dataset.loaded = "loading";
    projectsHost.textContent = "正在加载项目…";
    try {
      const payload = await PortalUI.request("/api/projects/context-catalog");
      const projects = payload.data || [];
      projectsHost.replaceChildren(...projects.map(item => {
        const button = document.createElement("button");
        button.type = "button";
        button.dataset.project = item.project_id;
        button.textContent = item.project_name;
        button.className = "ops-context-option";
        button.disabled = item.project_id === projectId;
        button.classList.toggle("active", button.disabled);
        button.onclick = () => switchProject(item.project_id);
        return button;
      }));
      if (!projects.length) projectsHost.textContent = "暂无可访问的项目";
      projectsHost.dataset.loaded = "1";
    } catch (err) {
      delete projectsHost.dataset.loaded;
      projectsHost.textContent = err.message;
      const retry = document.createElement("button");
      retry.textContent = "重新加载";
      retry.onclick = loadContextMenu;
      projectsHost.append(retry);
    }
  };
  trigger?.addEventListener("click", async (event) => {
    event.stopPropagation();
    const open = menu.hidden;
    menu.hidden = !open;
    trigger.setAttribute("aria-expanded", String(open));
    if (open) await loadContextMenu();
  });
  document.addEventListener("click", (event) => {
    if (menu && !menu.hidden && !menu.contains(event.target) && !trigger.contains(event.target)) {
      menu.hidden = true;
      trigger.setAttribute("aria-expanded", "false");
    }
  });

  const shellSearch = document.querySelector("[data-shell-search]");
  const shellSearchDropdown = document.querySelector("[data-shell-search-dropdown]");
  document.addEventListener("keydown", event => {
    if (event.key !== "Escape") return;
    if (menu && !menu.hidden) {
      menu.hidden = true;
      trigger.setAttribute("aria-expanded", "false");
      trigger.focus();
    }
    if (shellSearchDropdown && !shellSearchDropdown.hidden) {
      shellSearch.focus();
      shellSearchDropdown.hidden = true;
    }
  });
  const categoryLabels = {
    project: "项目",
    release_order: "发布单",
    version: "版本",
    doc: "文档",
    task: "任务",
    user: "用户",
  };
  const renderSearchDropdown = (hits, query, error) => {
    if (!shellSearchDropdown) return;
    shellSearchDropdown.replaceChildren();
    if (!query) {
      shellSearchDropdown.hidden = true;
      return;
    }
    for (const item of hits) {
      if (!item.link || !URL.canParse(item.link, location.href)) continue;
      const link = new URL(item.link, location.href);
      if (link.origin !== location.origin) continue;
      const anchor = document.createElement("a");
      anchor.className = "ops-shell-search-hit";
      anchor.href = link.href;
      const title = document.createElement("strong");
      title.textContent = item.title || item.name || item.id || "";
      const meta = document.createElement("span");
      meta.textContent = item.project_id || categoryLabels[item.category] || "结果";
      anchor.append(title, meta);
      shellSearchDropdown.append(anchor);
    }
    if (!shellSearchDropdown.childElementCount) shellSearchDropdown.textContent = error || "没有匹配结果";
    const more = document.createElement("a");
    more.className = "ops-shell-search-more";
    more.href = `/admin/search?q=${encodeURIComponent(query)}`;
    more.textContent = "查看全部结果";
    shellSearchDropdown.append(more);
    shellSearchDropdown.hidden = false;
  };
  if (shellSearch) {
    let timer = null;
    let requestSeq = 0;
    shellSearch.addEventListener("input", () => {
      clearTimeout(timer);
      const seq = ++requestSeq;
      const query = shellSearch.value.trim();
      document.dispatchEvent(new CustomEvent("pm-shell-search", { detail: { query } }));
      timer = setTimeout(async () => {
        if (!query) {
          renderSearchDropdown([], "");
          return;
        }
        try {
          const payload = await PortalUI.request(`/api/admin/search?q=${encodeURIComponent(query)}`);
          if (seq !== requestSeq) return;
          renderSearchDropdown(payload.hits || [], query);
        } catch (err) {
          if (seq === requestSeq) renderSearchDropdown([], query, err.message);
        }
      }, 220);
    });
    shellSearch.addEventListener("keydown", (event) => {
      if (event.key === "Escape") {
        clearTimeout(timer);
        requestSeq++;
        shellSearchDropdown.hidden = true;
      }
      if (event.key !== "Enter") return;
      event.preventDefault();
      const q = shellSearch.value.trim();
      if (!q) return;
      window.location.href = "/admin/search?q=" + encodeURIComponent(q);
    });
    shellSearch.addEventListener("focus", () => {
      if (shellSearch.value.trim()) shellSearch.dispatchEvent(new Event("input"));
    });
    document.addEventListener("click", (event) => {
      if (!shellSearchDropdown) return;
      if (shellSearchDropdown.contains(event.target) || shellSearch.contains(event.target)) return;
      clearTimeout(timer);
      requestSeq++;
      shellSearchDropdown.hidden = true;
    });
  }

  const envSelect = document.querySelector("[data-env-switch]");
  const fillEnvSelect = (rows, current) => {
    const list = rows.some(row => row.env_key === current) ? rows : [{env_key: current, label: current}, ...rows];
    envSelect.replaceChildren();
    list.forEach((row) => {
      const option = document.createElement("option");
      option.value = row.env_key || "";
      option.textContent = row.label || row.env_key || "";
      if (option.value === current) option.selected = true;
      envSelect.appendChild(option);
    });
  };
  if (envSelect && envSelect.dataset.envProject) {
    const envProject = envSelect.dataset.envProject;
    const currentEnv = app.dataset.envKey || "development";
    fetch("/api/projects/" + encodeURIComponent(envProject) + "/environments")
      .then((response) => response.json())
      .then((payload) => {
        const rows = (payload.data && payload.data.environments) || [];
        fillEnvSelect(rows, currentEnv);
      })
      .catch(() => fillEnvSelect([], currentEnv));
    envSelect.addEventListener("change", () => {
      const params = new URLSearchParams(location.search);
      for (const key of [...contextKeys, "version_id", "group_id", "service_id", "topology_id"]) params.delete(key);
      params.set("env_key", envSelect.value);
      const query = params.toString();
      const page = location.pathname.replace(/\/(baas-gm|casual-services)\/[^/]+$/, "/$1");
      location.href = `${page}?${query}`;
    });
  }

  const fav = window.PmUserFavorites;
  document.querySelectorAll(".pm-page-star").forEach((button) => {
    const key = button.dataset.favoriteKey || favoriteKey;
    const sync = () => {
      const active = fav
        ? fav.isPageFavorite(projectId, pageKey) || localStorage.getItem(key) === "1"
        : localStorage.getItem(key) === "1";
      button.classList.toggle("is-favorite", active);
    };
    sync();
    button.addEventListener("click", async () => {
      if (fav) {
        try {
          await fav.togglePageFavorite(projectId, pageKey);
        } catch (_) {
          const next = localStorage.getItem(key) === "1" ? "0" : "1";
          localStorage.setItem(key, next);
        }
      } else {
        const next = localStorage.getItem(key) === "1" ? "0" : "1";
        localStorage.setItem(key, next);
      }
      sync();
    });
    document.addEventListener("pm-favorites-changed", sync);
  });
})();
