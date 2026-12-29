(() => {
  "use strict";
  const phases = {
    accepted: ["已受理", "info"],
    running: ["运行中", "info"],
    success: ["成功", "success"],
    failure: ["失败", "error"],
    cancelled: ["已取消", "warning"],
    unknown: ["结果未知", "warning"],
  };
  const jobs = new WeakMap();

  function show(host, state, retry) {
    const {phase, message, progress, updatedAt, interrupted} = state;
    const [label, tone] = phases[phase] || phases.unknown;
    host.classList.add("p7-task");
    host.setAttribute("role", "status");
    host.dataset.tone = tone;
    const heading = document.createElement("strong");
    heading.textContent = interrupted ? "连接中断 · 结果未知" : label;
    host.replaceChildren(heading);
    if (message) host.append(document.createTextNode(message));
    if (phase === "running" && Number.isFinite(progress) && progress >= 0 && progress <= 100) {
      const bar = document.createElement("progress");
      bar.max = 100;
      bar.value = progress;
      bar.setAttribute("aria-label", "任务进度");
      host.append(bar, `${progress}%`);
    }
    if (updatedAt) {
      const time = document.createElement("time");
      time.dateTime = updatedAt.toISOString();
      time.textContent = "最后更新 " + updatedAt.toLocaleTimeString("zh-CN", {hour12: false});
      host.append(time);
    }
    if (retry) {
      const button = document.createElement("button");
      button.type = "button";
      button.textContent = "重新查询";
      button.onclick = retry;
      host.append(button);
    }
  }

  function watch(host, load, interval = 5000, onState = () => {}) {
    jobs.get(host)?.();
    const controller = new AbortController();
    const {signal} = controller;
    let timer;
    let updatedAt;
    function stop() {
      clearTimeout(timer);
      controller.abort();
      if (jobs.get(host) === stop) jobs.delete(host);
    }
    async function query() {
      if (!host.isConnected || signal.aborted) return stop();
      try {
        const state = await load(signal);
        if (signal.aborted || !host.isConnected) return;
        if (state.phase !== 'unknown') updatedAt = new Date();
        const active = ["accepted", "running"].includes(state.phase);
        onState(state.phase);
        show(host, {...state, updatedAt}, state.phase === "unknown" ? retry : null);
        if (active) timer = setTimeout(query, interval);
        else if (state.phase !== "unknown") stop();
      } catch (error) {
        if (signal.aborted || !host.isConnected) return;
        onState("unknown");
        show(host, {phase: "unknown", updatedAt, interrupted: !error.status, message: error.message}, retry);
      }
    }
    function retry() {
      show(host, {phase: "unknown", message: "正在核实任务状态…"});
      query();
    }
    jobs.set(host, stop);
    window.addEventListener("pagehide", stop, {once: true, signal});
    query();
    return stop;
  }

  window.PortalTask = Object.freeze({show, watch});
})();
