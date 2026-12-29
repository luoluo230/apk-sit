(() => {
  "use strict";
  // Shared browser storage has no owner. Only the authenticated response may set these flags.
  let cache = {page_favorites: {}, project_favorites: []};
  let loaded = false;
  let pending;
  let writes = Promise.resolve();
  const actions = new Map();

  async function request(action = "", payload) {
    const response = await fetch("/api/user/favorites" + action, {
      credentials: "same-origin", cache: "no-store",
      headers: {"Content-Type": "application/json", Accept: "application/json"},
      method: payload ? "POST" : "GET",
      body: payload ? JSON.stringify(payload) : undefined
    });
    const result = await response.json();
    const data = result?.data;
    if (!response.ok || result?.ok !== true || !Array.isArray(data?.project_favorites)
        || !data.page_favorites || typeof data.page_favorites !== "object") {
      throw new Error("未能确认收藏状态，请刷新重试");
    }
    cache = data;
    loaded = true;
    document.dispatchEvent(new CustomEvent("pm-favorites-changed", {detail: cache}));
    return cache;
  }

  function load() {
    if (loaded) return Promise.resolve(cache);
    if (!pending) pending = request().finally(() => { pending = null; });
    return pending;
  }

  function update(key, action, params, current, active) {
    if (actions.has(key)) return actions.get(key);
    const task = writes.then(async () => {
      await load();
      const desired = active ?? !current();
      await request(action, {...params, active: desired});
      if (current() !== desired) throw new Error("收藏状态不一致");
      return desired;
    }).catch(error => {
      loaded = false;
      throw error;
    }).finally(() => actions.delete(key));
    actions.set(key, task);
    writes = task.catch(() => {});
    return task;
  }

  const pageKey = (project, page) => (project || "") + "::" + (page || "");
  const isProjectFavorite = id => cache.project_favorites.includes(id);
  const isPageFavorite = (project, page) => cache.page_favorites[pageKey(project, page)] === true;
  window.PmUserFavorites = {
    load, readCache: () => cache, pageKey, isProjectFavorite, isPageFavorite,
    togglePageFavorite(project, page, active) {
      const key = pageKey(project, page);
      return update("page:" + key, "/toggle-page", {key}, () => isPageFavorite(project, page), active);
    },
    toggleProjectFavorite(id, active) {
      return update("project:" + id, "/toggle-project", {project_id: id}, () => isProjectFavorite(id), active);
    }
  };

  function sync() {
    load().catch(() => window.PortalUI.notify("无法同步收藏，请刷新重试", "warning"));
  }
  if (document.querySelector(".pm-page-star,#p01Favorite,#vwManager")) sync();
  window.addEventListener("pageshow", event => {
    if (event.persisted && loaded) {
      loaded = false;
      sync();
    }
  });
})();
