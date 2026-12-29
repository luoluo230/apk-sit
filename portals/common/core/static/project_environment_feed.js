// Keep at most one active request for the selected environment and filter set.
"use strict";
window.createEnvironmentFeed = function ({projectId, envKey, query, render, failed}) {
  const endpoint = "/api/projects/" + encodeURIComponent(projectId) +
    "/environments/" + encodeURIComponent(envKey) + "/runtime-overview";
  let pending = null;
  let timer = null;
  let suspended = false;

  async function load() {
    if (suspended) return;
    const url = endpoint + query();
    if (pending?.url === url) return;
    pending?.controller.abort();
    const request = {url, controller: new AbortController()};
    pending = request;
    const timeout = setTimeout(() => request.controller.abort(), 15000);
    try {
      const response = await fetch(url, {credentials: "same-origin", signal: request.controller.signal});
      if (!response.headers.get("content-type")?.includes("application/json")) {
        throw new Error("请求失败 (" + response.status + ")");
      }
      const payload = await response.json();
      if (pending !== request) return;
      if (!response.ok || !payload.ok) throw new Error(payload.error?.message || payload.error || "加载失败");
      render(payload.data);
    } catch (error) {
      if (pending !== request) return;
      const message = error.name === "AbortError" ? "加载超时，请稍后重试" : error.message || "加载失败";
      failed(message);
      throw new Error(message);
    } finally {
      clearTimeout(timeout);
      if (pending === request) pending = null;
    }
  }
  function start() {
    if (timer !== null) return;
    suspended = false;
    timer = setInterval(() => load().catch(() => {}), 30000);
  }
  function stop() {
    suspended = true;
    clearInterval(timer);
    timer = null;
    pending?.controller.abort();
    pending = null;
  }
  window.addEventListener("pagehide", stop);
  window.addEventListener("pageshow", event => {
    if (!event.persisted) return;
    start();
    load().catch(() => {});
  });
  start();
  return load;
};
