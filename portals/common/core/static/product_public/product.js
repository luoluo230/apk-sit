(() => {
  "use strict";
  for (const trigger of document.querySelectorAll(".game-page [data-dialog]")) {
    const dialog = document.getElementById(trigger.dataset.dialog);
    trigger.addEventListener("click", () => dialog.showModal());
    dialog.addEventListener("close", () => trigger.focus());
  }

  const start = document.getElementById("game-start");
  if (!start) return;
  const retry = document.getElementById("game-retry");
  const guide = document.getElementById("game-guide");
  const failure = document.getElementById("game-failure");
  const url = new URL(start.href);
  const local = url.origin === location.origin && /^\/(?:pub\/)?download\//.test(url.pathname);
  const ui = window.PortalUI;

  function renderError(reason, recovery, requestId) {
    document.getElementById("game-reason").textContent = reason;
    document.getElementById("game-recovery").textContent = recovery;
    document.getElementById("game-request").textContent = requestId ? `请求编号 ${requestId}` : "";
    failure.hidden = retry.hidden = false;
    guide.hidden = start.hidden = true;
    failure.scrollIntoView({block: "nearest"});
    retry.focus({preventScroll: true});
  }

  function handOff() {
    guide.hidden = start.hidden = false;
    failure.hidden = retry.hidden = true;
    ui.notify("已请求浏览器打开下载地址，请在浏览器中查看进度。", "info");
    window.location.assign(start.href);
  }

  async function checkDownload() {
    if (!navigator.onLine) {
      renderError("网络连接中断，安装包未下载完整。", "请检查网络连接后重试。");
      return;
    }
    if (!local) return handOff();
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 15000);
    try {
      const response = await fetch(url, {
        method: "HEAD", cache: "no-store", signal: controller.signal, credentials: "same-origin",
      });
      const id = response.headers.get("X-Request-ID");
      if (response.redirected && new URL(response.url).pathname === "/login") {
        window.location.assign(response.url);
      } else if (!response.ok || !response.headers.get("Content-Disposition")?.includes("attachment")) {
        const message = response.status === 403 ? "无权访问或安装包已不可用。" : "下载地址暂时不可用。";
        renderError(message, "请重试或返回游戏详情选择其他渠道。", id);
      } else {
        handOff();
      }
    } catch (error) {
      if (error.name === "AbortError") {
        renderError("下载地址检查超时。", "请检查网络连接后重试。");
      } else {
        renderError("网络连接中断，安装包未下载完整。", "请检查网络连接后重试。");
      }
    } finally {
      clearTimeout(timer);
    }
  }

  start.addEventListener("click", event => {
    if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    // Do not probe stores, signed URLs or other origins. CORS failures aren't download failures.
    if (!local && navigator.onLine) {
      ui.notify("正在打开下载地址，请在浏览器或应用商店查看。", "info");
      return;
    }
    event.preventDefault();
    ui.run("game-download", start, checkDownload, "正在检查下载地址…");
  });
  retry.addEventListener("click", () => ui.run("game-download", retry, checkDownload, "正在重试…"));
})();
