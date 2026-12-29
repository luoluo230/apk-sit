(() => {
  "use strict";
  const $ = id => document.getElementById(id);
  const {projectId, envKey} = document.querySelector(".op-home").dataset;
  let timer, generation = 0;

  function showSamples(data) {
    const list = $("opSamples");
    list.replaceChildren();
    if (!data?.nodes?.length) {
      list.textContent = data ? "暂无启用的监测目标" : "未取得运行数据";
      return;
    }
    const statuses = {ONLINE:"健康", OFFLINE:"离线", DEGRADED:"退化", MAINTENANCE:"维护中"};
    const value = (n, unit = "") => Number.isFinite(n) ? n + unit : "—";
    for (const node of data.nodes) {
      const row = document.createElement("article");
      const name = document.createElement("b");
      name.textContent = node.name || node.id;
      const status = document.createElement("b");
      status.dataset.state = node.status;
      status.textContent = statuses[node.status] || "未知";
      row.append(name, status);
      const rate = Number.isFinite(node.qps) ? Number(node.qps.toFixed(3)) : null;
      for (const text of ["统计窗口 " + value(node.window_seconds, " 秒"),
          "请求数 " + value(node.window_requests), "QPS " + value(rate),
          "P99 " + value(node.p99_ms, " ms"), "延迟样本 " + value(node.latency_samples)]) {
        const label = document.createElement("span");
        label.textContent = text;
        row.append(label);
      }
      list.append(row);
    }
  }

  function display(data) {
    showSamples(data);
    const stats = data?.summary || {};
    const unhealthy = Number.isInteger(stats.degraded_nodes) && Number.isInteger(stats.offline_nodes)
      ? stats.degraded_nodes + stats.offline_nodes : null;
    const metrics = {
      kpiNodes:stats.total_nodes, kpiHealthy:stats.healthy_nodes,
      kpiRunning:stats.running_jobs, kpiAbnormal:unhealthy,
      kpiSla:stats.sla_percent == null ? null : Number(stats.sla_percent).toFixed(1) + "%",
      kpiDegraded:stats.degraded_nodes, kpiOffline:stats.offline_nodes, kpiAlerts:stats.alert_count
    };
    for (const [id, value] of Object.entries(metrics)) $(id).textContent = value ?? "—";
    if (!$("opTopology")) return;
    const base = "/admin/projects/" + encodeURIComponent(projectId) + "/topologies";
    const query = new URLSearchParams({env_key:envKey});
    const topology = data?.topology_id;
    if (topology) query.set("topology_id", topology);
    $("opTopology").href = base + "?" + query;
    $("opTopology").textContent = topology ? data.topology_name || topology : "选择拓扑";
    $("opCanvas").href = base + (topology ? "/canvas" : "") + "?" + query;
    $("opCanvas").textContent = topology ? "进入拓扑编排" : "选择拓扑";
  }

  async function refresh(id) {
    clearTimeout(timer);
    $("opRefresh").disabled = true;
    const failures = [];
    try {
      const overview = await OpsApi.loadOverview(projectId, envKey);
      if (id !== generation) return;
      if (!overview.ok || !overview.summary) throw new Error();
      display(overview);
    } catch {
      if (id !== generation) return;
      display(null);
      failures.push("运行数据加载失败");
    }
    try {
      // The overview request records this probe's alerts before events are read.
      const data = await OpsApi.loadEvents(20, {projectId, envKey});
      if (id !== generation) return;
      if (!data.ok || !Array.isArray(data.events)) throw new Error();
      const latest = data.events[0];
      $("eventSummary").textContent = latest
        ? "最近事件 " + data.events.length + " 条，最新记录为 " + (latest.action || latest.title || "未命名事件")
        : "暂无事件";
    } catch {
      if (id !== generation) return;
      $("eventSummary").textContent = "事件加载失败";
      failures.push("事件加载失败");
    }
    $("opFeedback").textContent = failures.length ? failures.join("，") + "，30 秒后自动重试。" : "";
    $("opRefresh").disabled = false;
    timer = setTimeout(() => refresh(id), 30000);
  }

  const trigger = document.querySelector('.op-tiles a[href="#opDetails"]');
  function showDetails(open) {
    $("opDetails").hidden = !open;
    trigger.setAttribute("aria-expanded", String(open));
    if (open) {
      $("opDetailsHeading").focus({preventScroll:true});
      $("opDetails").scrollIntoView({block:"start"});
    } else {
      trigger.focus();
    }
  }
  trigger.onclick = event => {
    event.preventDefault();
    const open = $("opDetails").hidden;
    history.replaceState(null, "", location.pathname + location.search + (open ? "#opDetails" : ""));
    showDetails(open);
  };
  $("opClose").onclick = () => trigger.click();
  $("opRefresh").onclick = () => refresh(++generation);
  $("opDetails").onkeydown = event => {
    if (event.key === "Escape") trigger.click();
  };
  if (location.hash === "#opDetails") showDetails(true);
  window.addEventListener("pagehide", () => {
    generation++;
    clearTimeout(timer);
    display(null);
    $("eventSummary").textContent = "正在读取事件…";
  });
  window.addEventListener("pageshow", event => { if (event.persisted) refresh(++generation); });
  refresh(++generation);
})();
