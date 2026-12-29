(() => {
  "use strict";
  // Existing page modules still call fetch directly. Keep the same-origin guard
  // in one place until those callers have moved to PortalUI.request.
  const csrf = document.querySelector('meta[name="csrf-token"]')?.content;
  if (csrf && !window.__opsFetchCsrfPatched) {
    const send = window.fetch.bind(window);
    window.fetch = (resource, init = {}) => {
      const method = init.method || resource?.method || "GET";
      if (/^(POST|PUT|PATCH|DELETE)$/i.test(method) &&
          new URL(resource?.url || resource, document.baseURI).origin === location.origin) {
        const headers = new Headers(init.headers || resource?.headers);
        if (!headers.has("X-CSRFToken")) headers.set("X-CSRFToken", csrf);
        return send(resource, {...init, headers});
      }
      return send(resource, init);
    };
    window.__opsFetchCsrfPatched = true;
  }

  function setupNavigation() {
    const app = document.querySelector(".ops-shell-app");
    const sidebar = app?.querySelector(".ops-shell-nav");
    if (!sidebar) return;
    const toggles = [...app.querySelectorAll(".ops-shell-menu-button, .ops-shell-collapse-btn")];
    const compact = matchMedia("(max-width:980px)");
    const key = "project_workspace_sidebar_collapsed";
    const content = app.querySelector(".ops-shell-main");
    const studio = sidebar.querySelector(".workspace-switch");
    const search = app.querySelector("[data-shell-search]");
    const closePanel = () => {
      app.classList.remove("nav-open");
      content.inert = false;
      sidebar.removeAttribute("role");
      sidebar.removeAttribute("aria-modal");
    };
    const sync = () => {
      const expanded = compact.matches ? app.classList.contains("nav-open") : !app.classList.contains("sidebar-collapsed");
      for (const button of toggles) {
        button.setAttribute("aria-controls", sidebar.id);
        button.setAttribute("aria-expanded", String(expanded));
      }
      if (studio) studio.open = false;
    };
    const reset = () => {
      closePanel();
      app.classList.toggle("sidebar-collapsed", !compact.matches && localStorage.getItem(key) === "1");
      sync();
    };
    reset();
    compact.addEventListener("change", reset);
    function toggle() {
      if (!compact.matches) {
        const collapsed = app.classList.toggle("sidebar-collapsed");
        localStorage.setItem(key, collapsed ? "1" : "0");
      } else if (app.classList.contains("nav-open")) {
        closePanel();
        toggles[0].focus();
      } else {
        app.classList.add("nav-open");
        sidebar.setAttribute("role", "dialog");
        sidebar.setAttribute("aria-label", "工作空间");
        sidebar.setAttribute("aria-modal", "true");
        content.inert = true;
        sidebar.querySelector(".ops-shell-brand").focus();
      }
      sync();
    }
    toggles.forEach(button => button.addEventListener("click", toggle));
    const backdrop = document.createElement("div");
    backdrop.className = "workspace-backdrop";
    backdrop.addEventListener("click", toggle);
    app.append(backdrop);
    document.addEventListener("click", event => {
      if (studio?.open && !studio.contains(event.target)) studio.open = false;
    });
    document.addEventListener("keydown", event => {
      if (event.defaultPrevented || document.querySelector("dialog[open]")) return;
      if (event.key === "Escape") {
        if (studio?.open) {
          studio.open = false;
          studio.querySelector("summary").focus();
        } else if (app.classList.contains("nav-open")) toggle();
      }
      if (event.key === "/" && search?.offsetWidth && !event.ctrlKey && !event.metaKey &&
          !event.target.closest("input,textarea,select,[contenteditable]")) {
        event.preventDefault();
        search.focus();
      }
    });
  }
  document.addEventListener("DOMContentLoaded", setupNavigation, {once: true});
})();
