(function () {
  "use strict";

  function mount(host, projectId, envKey) {
    if (!host || !projectId) return;
    var q = new URLSearchParams({ env_key: envKey || "development" });
    fetch("/api/projects/" + encodeURIComponent(projectId) + "/client-server-alignment?" + q.toString(), {
      credentials: "same-origin",
    })
      .then(function (r) {
        return r.json();
      })
      .then(function (body) {
        var data = (body && body.data) || {};
        var state = data.state || "unknown";
        var tone =
          state === "aligned" ? "ok" : state === "client_published_server_unknown" ? "warn" : "info";
        host.className = "p6-align-banner p6-align-banner--" + tone;
        host.setAttribute("role", "status");
        var shortMsg = String(data.message || "加载中…").replace(/</g, "&lt;");
        var detailMsg = String(data.detail || data.message || "").replace(/"/g, "&quot;");
        host.innerHTML =
          "<strong>端服对齐</strong> <span>" +
          shortMsg +
          '</span><span class="ui-explain" data-ui-explain="' +
          detailMsg +
          '">' +
          detailMsg +
          "</span>";
        if (data.forbid_global_success) {
          host.setAttribute("data-forbid-global-success", "1");
        }
      })
      .catch(function () {
        host.className = "p6-align-banner p6-align-banner--info";
        host.textContent = "端服对齐状态暂时不可用";
      });
  }

  function boot() {
    var hubs = document.querySelectorAll("[data-release-hub], [data-versions-workspace]");
    hubs.forEach(function (root) {
      var projectId = root.getAttribute("data-project-id") || "";
      var envKey = root.getAttribute("data-env-key") || "development";
      var host = root.querySelector("[data-align-banner]");
      if (!host) {
        host = document.createElement("div");
        host.setAttribute("data-align-banner", "1");
        root.insertBefore(host, root.firstChild);
      }
      mount(host, projectId, envKey);
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }
})();
