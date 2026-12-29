(() => {
  "use strict";
  const vw = window.VersionWorkspace;
  const {state,root,dialog,el,esc} = vw;
  function details(pipe) {
    const {row,links} = pipe;
    if (!row) return vw.manage();
    const link = (url,name) => url ? '<a href="' + esc(url) + '">' + name + '</a>' : "";
    const buttons = link(links.config,"构建配置") + link(links.journey,"打包流程") +
      link(links.history,"构建记录") + link(links.release,"查看发布单");
    vw.show("版本详情 · " + row.version_name,
      "<p>VersionCode " + esc(row.version_code) + " · " + esc(pipe.title) + "</p>" +
      '<div class="vw-tools">' + buttons + "</div>", vw.button("close","关闭"));
  }
  function deepLink(target) {
    const pipe = state.current;
    if (target.hint || target.error) PortalUI.notify(target.error || target.hint,target.error ? "error" : "info");
    if (target.action === "manage") return vw.manage();
    if (target.action === "create_vc") return vw.versionForm(pipe?.group);
    if (!pipe) return;
    if (target.drawer) return details(pipe);
    if (target.download && pipe.row) return vw.download(pipe.row);
    if (target.action === "edit_release") return vw.edit(pipe);
    if (["open_build","focus_build"].includes(target.action)) {
      const button = el('[data-step="1"] button');
      button.scrollIntoView({block:"center"});
      if (!button.disabled) button.focus();
      if (target.action === "open_build" && pipe.row) location.assign(pipe.links.journey);
    }
  }
  vw.canWithdraw = pipe => vw.canEdit && !pipe.readonly && pipe.published &&
    ["verified", "verify_failed"].includes(pipe.order?.status) && !!pipe.order.scope_id &&
    !!pipe.order.bundle_id && pipe.order.bundle_id === pipe.order.active_bundle_id;

  async function withdraw(trigger, pipe) {
    if (!vw.canWithdraw(pipe)) return;
    const order = pipe.order;
    const confirmed = await PortalUI.confirmAction({
      title: "撤回下线", action: "撤回下线", reason: true,
      message: "将撤下当前线上包，不会自动启用历史版本。",
      details: {项目: vw.project, 环境: order.env_key, 渠道: order.channel_id, 平台: order.platform,
        版本: order.version_name + " / " + order.version_code, 生效包: order.active_bundle_id}
    });
    if (!confirmed || state.current !== pipe) return;
    await vw.submit(trigger, () => vw.write(vw.api + "/scopes/" + vw.segment(order.scope_id) + "/unpublish", {
      expected_active_bundle_id: order.active_bundle_id, reason: confirmed.reason,
    }), "已撤回下线");
  }

  function act(action,trigger,pipe) {
    if (action === "manage") return vw.manage();
    if (!pipe) return;
    switch (action) {
      case "logs": return vw.logs(pipe.build);
      case "accept": return vw.accept(pipe);
      case "download": return vw.download(pipe.row);
      case "failed": case "passed": return vw.decide(trigger,action);
      case "new": return vw.versionForm(pipe.group);
      case "edit": return vw.edit(pipe);
      case "withdraw": return withdraw(trigger, pipe);
      case "retry": return vw.retry(trigger,pipe);
      case "release": return location.assign(pipe.links.release || pipe.links.journey);
      case "journey": case "fix": case "config": return location.assign(pipe.links[action]);
      case "details": return details(pipe);
    }
  }
  root.addEventListener("click",event => {
    const trigger = event.target.closest("button");
    if (!trigger || trigger.disabled || state.writing) return;
    const d = trigger.dataset;
    if (d.do === "close") return dialog.close();
    if (!state.ready) return;
    if (d.log || d.task) return vw.logs(state.builds[Number(d.log || d.task)]);
    const pipe = state.current;
    let action = d.do;
    if (d.step && pipe) {
      const index = Number(d.step);
      action = index === pipe.index ? pipe.action : ["config","journey","details","release"][index];
    }
    act(action,trigger,pipe);
  });
  dialog.oncancel = event => { if (state.writing) event.preventDefault(); };
  const create = el("#btnCreateVersionGroup");
  if (create) create.onclick = () => vw.groupForm();
  vw.deepLink = deepLink;
  vw.bindScope();
})();
