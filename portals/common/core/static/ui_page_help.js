(function () {
  "use strict";

  if (typeof window.uiFriendlyError !== "function") {
    window.uiFriendlyError = function (error, fallback) {
      var raw = String((error && error.message) || error || "").trim();
      var tip = fallback || "操作失败";
      if (!raw) return tip;
      if (/ReferenceError|TypeError|SyntaxError|is not defined|Unexpected token|Failed to fetch|NetworkError/i.test(raw)) {
        return tip;
      }
      return raw;
    };
  }

  var HARVEST_SELECTORS = [
    ".ui-explain",
    ".rh-eyebrow",
    ".rh-storyline-legend",
    ".rh-hint--main-track",
    ".version-head-sub",
    ".vw-matrix-hint",
    ".settings-lead",
    ".settings-hint",
    ".rc-subtitle",
    ".baas-head-sub",
    ".p02-head-sub",
    ".analytics-hint:not([id])",
    ".ro-hint",
    ".rh-panel--promotion > .rh-hint",
    ".rh-panel--server-promotion > .rh-hint",
    ".rh-panel--coordinated > .rh-hint",
    ".ops-context-menu-head > span",
    ".cj-header-copy > p",
    ".cj-target-head > p",
    ".field-hint:not([id])",
    ".version-hint-banner",
    ".rh-storyline__step > span",
    ".rh-header > div > p:not([id])",
    ".p01-hint:not(.is-error):not(.is-ok):not([id])",
    ".channel-hint",
    ".jm-page .jm-hint",
    ".pipeline-status-hint",
    ".p01-icon-upload__hint",
    ".sm-hub-sub",
    ".baas-home-sub",
    ".topology-modal-sub",
    ".topology-inspector-sub",
    ".agent-modal-sub:not([id$='Body']):not([id='serviceConfirmBody'])",
    ".rh-panel h2 small",
    ".rc-panel h2 small",
    "[data-ui-explain]",
  ].join(",");

  var ACTION_HOSTS = [
    ".rh-header-actions",
    ".version-head-actions",
    ".pm-page-head-actions",
    ".rc-header-meta",
    ".build-page-actions",
    ".p02-head-actions",
    ".baas-head-actions",
    ".cj-toolbar",
    ".pm-page-head-main",
  ];

  function esc(text) {
    return String(text || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function pageTitle() {
    var h1 = document.querySelector(".ops-shell-content h1, .studio-page h1, main h1, h1");
    if (h1 && h1.textContent) return h1.textContent.trim();
    var crumb = document.querySelector(".ops-shell-breadcrumb strong");
    if (crumb && crumb.textContent) return crumb.textContent.trim();
    return document.title.replace(/\s*-\s*Dev Portal.*$/, "").trim() || "本页";
  }

  function harvest() {
    var seen = {};
    var items = [];
    document.querySelectorAll(HARVEST_SELECTORS).forEach(function (el) {
      var text = String(el.getAttribute("data-ui-explain") || el.textContent || "")
        .replace(/\s+/g, " ")
        .trim();
      if (!text || text.length < 2) return;
      if (text === "加载中…" || text === "加载中...") return;
      if (seen[text]) return;
      seen[text] = true;
      items.push(text);
    });
    document.querySelectorAll(".rh-storyline__step[data-help-desc], .rh-storyline__step").forEach(function (el) {
      var label = el.querySelector("strong");
      var desc = el.getAttribute("data-help-desc") || "";
      if (!desc && el.querySelector("span")) {
        desc = el.querySelector("span").textContent || "";
      }
      desc = String(desc).replace(/\s+/g, " ").trim();
      var name = label ? String(label.textContent || "").trim() : "";
      if (!desc) return;
      var line = name ? name + "：" + desc : desc;
      if (seen[line] || seen[desc]) return;
      seen[line] = true;
      items.push(line);
    });
    return items;
  }

  function ensureDialog() {
    var backdrop = document.getElementById("uiPageHelpBackdrop");
    if (backdrop) return backdrop;
    backdrop = document.createElement("dialog");
    backdrop.id = "uiPageHelpBackdrop";
    backdrop.className = "ui-page-help-backdrop";
    backdrop.hidden = true;
    backdrop.innerHTML =
      '<div class="ui-page-help-dialog">' +
      '<header><h2 id="uiPageHelpTitle">本页帮助</h2>' +
      '<button type="button" class="ui-page-help-close" aria-label="关闭">×</button></header>' +
      '<div id="uiPageHelpBody"></div>' +
      '<div class="ui-page-help-footer"><a href="/docs?module=projects">打开帮助中心</a></div>' +
      "</div>";
    backdrop.setAttribute("aria-labelledby", "uiPageHelpTitle");
    if (document.querySelector(".baas-shell-app")) {
      backdrop.querySelector(".ui-page-help-footer").remove();
    }
    document.body.appendChild(backdrop);
    backdrop.addEventListener("close", function () { backdrop.hidden = true; });
    backdrop.addEventListener("click", function (ev) {
      if (ev.target === backdrop) closeHelp();
    });
    backdrop.querySelector(".ui-page-help-close").addEventListener("click", closeHelp);
    return backdrop;
  }

  function openHelp() {
    var backdrop = ensureDialog();
    var body = document.getElementById("uiPageHelpBody");
    var title = document.getElementById("uiPageHelpTitle");
    var items = harvest();
    if (title) title.textContent = pageTitle() + " · 帮助";
    if (!body) return;
    if (!items.length) {
      body.innerHTML = '<p class="ui-page-help-empty">本页暂无额外说明。</p>';
    } else {
      body.innerHTML =
        '<ul class="ui-page-help-list">' +
        items
          .map(function (item) {
            return "<li>" + esc(item) + "</li>";
          })
          .join("") +
        "</ul>";
    }
    backdrop.hidden = false;
    if (!backdrop.open) backdrop.showModal();
  }

  function closeHelp() {
    var backdrop = document.getElementById("uiPageHelpBackdrop");
    if (backdrop && backdrop.open) backdrop.close();
  }

  function ensurePageButton() {
    if (document.querySelector("[data-page-help-btn], [data-page-help-open]")) return;
    var btn = document.createElement("button");
    btn.type = "button";
    btn.className = "ui-page-help-btn";
    btn.setAttribute("data-page-help-btn", "1");
    btn.setAttribute("title", "本页帮助");
    btn.innerHTML = '<img src="/static/project_ui/svg/global_help.svg" alt="">帮助';
    btn.addEventListener("click", openHelp);

    for (var i = 0; i < ACTION_HOSTS.length; i++) {
      var host = document.querySelector(ACTION_HOSTS[i]);
      if (host) {
        host.appendChild(btn);
        return;
      }
    }
    var h1 = document.querySelector(".ops-shell-content h1, .studio-page h1, h1");
    if (h1 && h1.parentElement) {
      var wrap = document.createElement("div");
      wrap.style.display = "inline-flex";
      wrap.style.alignItems = "center";
      wrap.style.gap = "8px";
      wrap.style.marginLeft = "8px";
      h1.parentElement.insertBefore(wrap, h1.nextSibling);
      wrap.appendChild(btn);
      return;
    }
    var top = document.querySelector(".ops-shell-top-actions");
    if (top) top.insertBefore(btn, top.firstChild);
  }

  function wireTopbarHelp() {
    var nodes = document.querySelectorAll(
      '[data-page-help-open], .ops-shell-icon-button[title="帮助中心"], .ops-shell-icon-button[title="本页帮助"], a.ops-shell-icon-button[href*="/docs"]'
    );
    nodes.forEach(function (node) {
      if (node.getAttribute("data-page-help-wired")) return;
      node.setAttribute("data-page-help-wired", "1");
      node.setAttribute("title", "本页帮助");
      node.addEventListener("click", function (ev) {
        ev.preventDefault();
        openHelp();
      });
    });
  }

  function boot() {
    ensurePageButton();
    wireTopbarHelp();
    window.UiPageHelp = { open: openHelp, close: closeHelp, harvest: harvest };
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }
})();
