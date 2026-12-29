(() => {
  "use strict";
  const root = document.querySelector(".wb");
  const tabs = [...root.querySelectorAll('[role="tab"]')];
  function activate(selected) {
    for (const tab of tabs) {
      const active = tab === selected;
      tab.setAttribute("aria-selected", String(active));
      tab.tabIndex = active ? 0 : -1;
      document.getElementById(tab.getAttribute("aria-controls")).hidden = !active;
    }
    selected.focus();
  }
  tabs.forEach((tab, i) => {
    tab.onclick = () => activate(tab);
    tab.onkeydown = event => {
      const next = {ArrowLeft:i - 1, ArrowRight:i + 1, Home:0, End:tabs.length - 1}[event.key];
      if (next === undefined) return;
      event.preventDefault();
      activate(tabs[(next + tabs.length) % tabs.length]);
    };
  });
  for (const more of root.querySelectorAll("[data-more]")) {
    more.onclick = () => {
      const expanded = more.getAttribute("aria-expanded") === "true";
      for (const row of more.closest('[role="tabpanel"]').querySelectorAll("[data-extra]")) row.hidden = expanded;
      more.setAttribute("aria-expanded", String(!expanded));
      more.textContent = expanded ? "展开更多" : "收起";
    };
  }
})();
