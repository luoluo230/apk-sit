(() => {
  "use strict";
  const vw = window.VersionWorkspace;
  const {state,dialog,button,write,submit,orderApi,versionApi,canEdit} = vw;
  const fields = {
    owner:"负责人", reason:"发布原因", release_window:"发布窗口", release_description:"对内说明",
    validation_plan:"验证计划", rollback_plan:"回滚计划", target_topology_id:"目标拓扑",
    min_server_version:"最低服务端版本", announcement_title:"公告标题", announcement_body:"公告正文"
  };

  function edit(pipe) {
    const {order,row,readonly,links} = pipe;
    if (!row) return vw.versionForm(pipe.group);
    if (!canEdit || readonly || order && !["draft","artifacts_ready","precheck_failed"].includes(order.status)) {
      return location.assign(links.release || links.config);
    }
    const controls = Object.entries(fields).map(([key,label]) =>
      '<label>' + label + '<input name="' + key + '"' + (["owner","reason"].includes(key) ? " required" : "") + '></label>');
    vw.show("发版信息 · " + row.version_code,
      '<div class="vw-fields">' + controls.join("") +
      '<label>发布策略<select name="release_strategy"><option value="full">全量</option><option value="gray">灰度</option></select></label>' +
      '<label>灰度比例（%）<input name="gray_ratio" type="number" min="1" max="100"></label></div>',
      button("close","取消") + '<button class="p7-button" data-tone="primary" type="submit">保存发版信息</button>',true);
    const form = dialog.querySelector("form");
    const plan = {...order?.payload,reason:order?.reason,owner:order?.payload?.owner || order?.created_by};
    for (const control of form.elements) {
      if (control.name && plan[control.name] != null) control.value = plan[control.name];
    }
    const sync = () => {
      const ratio = form.elements.gray_ratio;
      ratio.required = form.elements.release_strategy.value === "gray";
      ratio.disabled = !ratio.required;
    };
    form.elements.release_strategy.onchange = sync;
    sync();
    form.onsubmit = event => {
      event.preventDefault();
      const payload = Object.fromEntries(new FormData(form));
      submit(event.submitter, async () => {
        const target = order || await write(versionApi(row) + "/ensure-release-order");
        if (!target.release_order_id || !vw.sameScope(target,state.scope) || !vw.versionIdsMatch(row.id,target.version_id)) {
          throw new Error("发布单与当前版本不匹配，请刷新核实");
        }
        return write(orderApi(target),payload,"PATCH");
      },"发版信息已保存");
    };
  }

  async function retry(trigger, pipe) {
    if (!canEdit || vw.root.dataset.canBuild !== "true" || pipe.readonly || pipe.action !== "retry") return;
    const {order,row,build} = pipe;
    const ok = await PortalUI.confirmAction({
      title:"重试打包",action:"重试打包",message:"将提交新的构建任务，不会自动上线。",
      details:{项目:vw.project,交付范围:state.caption,版本:row.version_name,VersionCode:row.version_code,
        发布单:order?.release_order_id || "创建草稿",原任务:build?.build_number || "—"},
      acknowledgement:"已核对交付范围和版本"
    });
    if (!ok || state.current !== pipe) return;
    submit(trigger, async () => {
      if (!order) return write(versionApi(row) + "/quick-build");
      const {data} = await vw.get(orderApi(order));
      if (data.status !== order.status || !vw.versionIdsMatch(data.version_id,row.id) ||
          !vw.sameScope(data,state.scope) || data.payload?.build_job_id !== order.payload?.build_job_id) {
        throw new Error("发布单已变化，请刷新核实");
      }
      return write(orderApi(order) + "/build");
    },"已提交打包请求");
  }
  vw.edit = edit;
  vw.retry = retry;
})();
