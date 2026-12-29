(() => {
  "use strict";
  const impact = {
    publish: "按发布计划切换客户端版本。异常时可回滚至已验证的历史版本。",
    rollback: "当前线上包将被替换。恢复时需重新核对交付线和历史包。",
    "expand-gray": "将向全部设备开放当前版本。发生异常请停止推广并核对回滚目标。",
    cancel: "本单取消后无法继续处理。如需发布，请重新建单。",
    approve: "审批意见会写入审计。后续发布仍需单独执行。",
    verify: "将检查线上资源和客户端配置。验证失败会按项目策略处理。",
  };
  const results = {
    verified: "验证通过", verify_failed: "验证失败，请查看验证记录和当前线上版本",
    published: "发布已生效", cancelled: "发布单已取消", approved: "审批通过",
    precheck_failed: "预检失败，请修正阻塞项", build_failed: "构建失败，请检查日志",
    building: "已提交构建", awaiting_approval: "等待后续审批", ready: "预检通过",
  };
  const listeners = new WeakMap();
  window.bindOrderActions = (page, item, next, reload) => {
    listeners.get(page)?.abort();
    const controller = new AbortController();
    listeners.set(page, controller);
    const {signal} = controller;
    const toggle = page.querySelector("[data-toggle-order-more]");
    const menu = page.querySelector("[data-order-more]");
    function close() {
      menu?.classList.remove("open");
      toggle?.setAttribute("aria-expanded", "false");
    }
    toggle?.setAttribute("aria-expanded", "false");
    toggle?.addEventListener("click", () => {
      toggle.setAttribute("aria-expanded", String(menu.classList.toggle("open")));
    }, {signal});
    document.addEventListener("click", event => {
      if (!event.target.closest(".order-more-menu")) close();
    }, {signal});
    document.addEventListener("keydown", event => {
      if (event.key === "Escape" && menu?.classList.contains("open")) {
        close();
        toggle.focus();
      }
    }, {signal});

    let pending = false;
    async function submit(button, label) {
      const action = button.dataset.nextAction;
      if (!action || ["view", "view_build", "edit", "wait"].includes(action)) return;
      if (menu?.contains(button)) {
        close();
        toggle.focus();
      }
      const target = next.more?.find(x => x.action === action)?.target;
      if (action === "rollback" && (!target?.release_order_id || !item.active_bundle_id)) {
        return PortalUI.notify("缺少可核对的回滚目标，请刷新后重试", "error");
      }
      const body = {};
      if (action === "publish") body.expected_live = item.active_bundle_id || "";
      if (impact[action]) {
        const details = {项目:item.project_id, 环境:item.env_key, 渠道:item.channel_id, 平台:item.platform,
          版本:item.version_name + " / " + item.version_code, 发布单:item.release_order_id,
          线上包:item.active_bundle_id || "暂无"};
        if (target) {
          details.目标包 = target.bundle_id;
          details.目标发布单 = target.release_order_id;
          body.expected_live = item.active_bundle_id;
        }
        const answer = await PortalUI.confirmAction({
          title: label, message: impact[action], details,
          action: "确认执行", reason: ["publish", "rollback", "cancel", "approve"].includes(action),
          acknowledgement: "已核对项目、交付范围和影响", danger: !["approve","verify"].includes(action),
        });
        if (!answer || signal.aborted) return;
        body.reason = answer.reason;
      }
      if (action === "expand-gray") body.target_ratio = 100;
      const project = encodeURIComponent(item.project_id);
      const id = encodeURIComponent(target?.release_order_id || item.release_order_id);
      const path = "/api/projects/" + project + "/release-orders/" + id + "/" + action;
      const group = page.querySelector("#orderActions");
      group.inert = true;
      try {
        await PortalUI.run("release-order:" + item.release_order_id, button, () => execute(action, target, path, body));
      } finally {
        group.inert = false;
      }
    }

    async function execute(action, target, path, body) {
      const {data} = await PortalUI.request(path, {
        method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(body),
      });
      const status = data?.status || "";
      const failed = status.endsWith("_failed") || (action === "verify" && status !== "verified");
      const message = action === "expand-gray" ? "已扩大至 100%" :
        action === "rollback" ? "已回滚至 " + target.bundle_id : results[status] || "操作已提交";
      PortalUI.notify(message, failed ? "error" : "success");
      await reload();
    }
    for (const button of page.querySelectorAll("button[data-next-action]")) {
      if (page.dataset.operate !== "yes") {
        button.disabled = true;
        button.title = "当前账号仅可查看";
        continue;
      }
      button.addEventListener("click", async () => {
        if (button.disabled || pending) return;
        pending = true;
        try {
          await submit(button, button.textContent.trim());
        } catch (error) {
          PortalUI.notify(error.message, "error", {retry:reload});
          await reload();
        } finally {
          pending = false;
        }
      }, {signal});
    }
  };
})();
