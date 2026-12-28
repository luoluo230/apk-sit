/**
 * 版本工作台 — CSRF / fetch / toast。
 */
(function (global) {
  "use strict";

  function csrfHeaders() {
    var token = document.querySelector('meta[name="csrf-token"]');
    return token && token.content ? { "X-CSRFToken": token.content } : {};
  }

  function request(url, options) {
    options = options || {};
    var method = String(options.method || "GET").toUpperCase();
    var headers = Object.assign(
      {},
      options.headers || {},
      ["POST", "PUT", "PATCH", "DELETE"].indexOf(method) >= 0 ? csrfHeaders() : {}
    );
    return fetch(url, Object.assign({}, options, { headers: headers, credentials: "same-origin" })).then(function (response) {
      return response.text().then(function (text) {
        var data = null;
        try {
          data = JSON.parse(text);
        } catch (_error) {
          if (String(text || "").trim().indexOf("<") === 0) {
            throw new Error("会话已过期，请重新登录后重试");
          }
          throw new Error(
            response.status === 400 && /CSRF/i.test(text)
              ? "安全校验失败，请刷新页面后重试"
              : "请求失败 (" + response.status + ")"
          );
        }
        if (!response.ok || data.error || data.ok === false) {
          throw new Error(
            typeof data.error === "string"
              ? data.error
              : (data.error && data.error.message) || "请求失败"
          );
        }
        return data;
      });
    });
  }

  function toast(message, type) {
    type = type || "success";
    var host = document.querySelector(".toast-stack");
    if (!host) {
      host = document.createElement("div");
      host.className = "toast-stack";
      document.body.appendChild(host);
    }
    var node = document.createElement("div");
    node.className = "toast " + type;
    node.textContent = message;
    host.appendChild(node);
    setTimeout(function () { node.remove(); }, 3500);
  }

  global.ProjectVersionsWorkspaceHttp = {
    csrfHeaders: csrfHeaders,
    request: request,
    toast: toast
  };
})(window);
