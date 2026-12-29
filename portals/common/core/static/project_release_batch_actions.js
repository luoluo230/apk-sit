(() => {
  "use strict";
  const root = document.querySelector("[data-release-console]");
  if (!root) return;
  const errorBox = document.getElementById("rcFailure");
  const progress = document.getElementById("rcProgress");
  let busy = false;

  function report(error) {
    errorBox.textContent = error.message || String(error);
    errorBox.hidden = false;
    errorBox.focus();
  }

  async function run(task) {
    if (busy) return;
    const trigger = document.activeElement;
    busy = true;
    root.inert = true;
    root.setAttribute("aria-busy", "true");
    errorBox.hidden = true;
    try {
      await task();
    } catch (error) {
      report(error);
    } finally {
      progress.hidden = true;
      root.inert = false;
      root.removeAttribute("aria-busy");
      busy = false;
      if (!errorBox.hidden) errorBox.focus();
      else if (trigger?.isConnected && trigger !== document.body) trigger.focus({preventScroll:true});
    }
  }

  const actions = {
    publish: ["发布批次", "就绪交付线将按各自策略发布。异常时需选择可用历史版本回滚。"],
    rollback: ["批次联合回滚", "回退至各交付线上一可用版本，并按计划协同服务端。恢复当前版本需再次发布。"],
    cancel: ["取消发版批次", "取消未结束的发布单，已上线版本保持不变。继续发版需要重新创建批次。"],
  };

  async function askApproval(action, batch) {
    if (!actions[action]) return {};
    const [label, message] = actions[action];
    const targets = batch.orders.map(row =>
      [row.channel_id, row.platform, row.version_name, row.version_code].join(" / ")).join("、");
    const approval = await PortalUI.confirmAction({
      title: label, action: label, message,
      details: {项目:batch.project_id, 环境:batch.env_key, 批次:batch.batch_id, 交付线:targets,
        变更说明:batch.shared_plan.release_description || "未填写"},
      acknowledgement:"已核对目标环境、影响范围和恢复方式",
    });
    if (!approval) return null;
    return action === "publish" ? {confirm_production:batch.env_key === "production"} : {};
  }

  function outcome(result) {
    const rows = result.results || [];
    if (!rows.length) return report("当前没有符合执行条件的交付线，请核对批次状态");
    const failed = rows.filter(row => !row.ok);
    const lines = failed.map(row => [row.channel_id, row.platform, row.error || "执行失败"].join(" / "));
    if (failed.length) return report("以下交付线执行失败：" + lines.join("；"));
    PortalUI.notify(`已处理 ${rows.length} 条交付线`, "success");
  }

  function pending() {
    progress.hidden = false;
    progress.textContent = "执行中…";
  }

  window.ReleaseBatchActions = {run, askApproval, pending, report, outcome};
})();
