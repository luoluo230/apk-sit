(() => {
  "use strict";
  const vw = window.VersionWorkspace;
  const {state, get, versionIdsMatch, versionApi, orderApi, sameScope} = vw;
  const live = ["published", "verified", "verifying", "verify_failed"];
  const ended = ["cancelled", "rolled_back"];
  const failures = ["FAILURE", "ABORTED", "UNSTABLE"];
  const statusText = {
    draft: "草稿", building: "打包中", build_failed: "打包失败", artifacts_ready: "产物已生成",
    prechecking: "预检中", precheck_failed: "预检失败", ready: "待发布", awaiting_approval: "待审批",
    approved: "已审批", publishing: "上线中", publish_failed: "上线失败", published: "已上线",
    verified: "已验证", verifying: "验证中", verify_failed: "线上验证失败", rolled_back: "已回滚", cancelled: "已取消",
  };
  const orderFor = row => row && state.orders.find(order => versionIdsMatch(order.version_id, row.id));
  const byTime = (a, b) => String(b.started_at || "").localeCompare(String(a.started_at || "")) ||
    Number(b.build_number) - Number(a.build_number);

  function records(groups) {
    return groups.flatMap(group => group.version_codes.flatMap(vc => {
      const row = state.rows.find(item => versionIdsMatch(item.id, vc.version_id));
      if (!row || (vc.channel_id && !sameScope(vc, state.scope))) return [];
      return vc.builds.filter(build => (!build.project_id || build.project_id === vw.project) &&
        versionIdsMatch(build.version_id || vc.version_id, row.id))
        .map(build => ({...build, row, version_id: vc.version_id}));
    })).sort(byTime);
  }

  function choose(group) {
    const rows = state.rows.filter(row => row.version_name === group.version_name);
    const latest = state.builds.find(item => item.row.version_name === group.version_name);
    return rows.find(row => orderFor(row)?.status === "building") || latest?.row ||
      rows.sort((a, b) => String(b.updated_at || "").localeCompare(String(a.updated_at || "")) ||
        String(b.version_code).localeCompare(String(a.version_code), undefined, {numeric: true}))[0];
  }

  function blockers(group, row, order) {
    const readiness = group.pipeline_readiness || {};
    const missing = (readiness.missing || []).map(label => ({label, config: true}));
    if (!group.pipeline_ready || readiness.can_trigger_build === false) {
      if (!missing.length) missing.push({label: readiness.blocker_hint || "管线未配置完整", config: true});
    }
    if (!row) missing.push({label: "当前交付线缺少 VersionCode"});
    const plan = order?.payload || {};
    const fields = {owner: "负责人", reason: "发布原因"};
    if (["production", "staging", "canary"].includes(state.scope.env_key)) {
      Object.assign(fields, {release_window: "发布窗口", release_description: "对内说明"});
    }
    for (const [field, label] of Object.entries(fields)) {
      const value = plan[field] || (field === "owner" ? order?.created_by : order?.reason);
      if (!String(value || "").trim()) missing.push({field, label: `${label}未填写`});
    }
    return missing;
  }

  function derive(group, row) {
    const order = orderFor(row);
    const status = order?.status;
    const history = state.builds.filter(item => item.row === row);
    const job = order?.payload?.build_job_id;
    const instance = order?.payload?.jenkins_instance_id;
    const build = job ? history.find(item => String(item.build_number) === String(job) &&
      (!instance || instance === item.instance_id)) : history[0];
    const missing = blockers(group, row, order);
    const inactive = live.includes(status) && order.bundle_id && order.bundle_id !== order.active_bundle_id;
    const published = live.includes(status) && !inactive || (!order && !!row?.active_bundle_id);
    const running = status === "building" || build?.building;
    const failed = status === "build_failed" || failures.includes(build?.result);
    // An old file or acceptance must never unlock a newer failed/running attempt.
    const artifact = row?.apk_status === "found" && !running && !failed;
    const verifiedAt = row?.client_acceptance?.updated_at;
    const older = verifiedAt && build?.started_at && Date.parse(verifiedAt) < Date.parse(build.started_at);
    const decision = !older && artifact && row.client_acceptance?.status;
    const accepted = published || decision === "passed";
    const closed = ended.includes(status) || !!inactive;
    const readonly = group.status === "archived" || ["archived", "disabled"].includes(row?.version_status);
    const common = {group, row, order, build, missing, artifact, accepted, published, readonly, closed,
      links: vw.links(group, row, order)};
    function step(index, title, desc, action, label, tone = "primary") {
      return {...common, index, title, desc, action, label, tone};
    }
    if (inactive) {
      const label = order.active_bundle_id ? "已被替换" : "已下线";
      return step(0, label, label, "release", "查看上线信息", "warning");
    }
    if (closed) return step(0, statusText[status], statusText[status], "new", "添加 VersionCode", "warning");
    if (published) return step(3, statusText[status] || "已上线", statusText[status] || "已上线",
      "release", "查看上线信息", status === "verify_failed" ? "danger" : "success");
    if (running) return step(1, "打包中", "打包中", "journey", "查看打包进度");
    if (failed) return step(1, "打包失败", "打包失败", "retry", "重试打包", "danger");
    if (accepted) return step(3, statusText[status] || "待上线", "验收已通过",
      order ? "release" : "edit", order ? "查看上线信息" : "填写上线信息",
      status?.endsWith("_failed") ? "danger" : "primary");
    if (artifact) return decision === "failed"
      ? step(2, "验收未通过", "验收未通过", "accept", "重新验收", "danger")
      : step(2, "待验收", "等待确认", "accept", "开始验收");
    if (missing.length) {
      if (missing.some(item => item.config)) return step(0, "待配置", "配置未就绪", "fix", "去修正配置", "warning");
      if (!row) return step(0, "待准备", "缺少版本", "new", "添加 VersionCode", "warning");
      return step(0, "待准备", "发版信息不全", "edit", "修正发版信息", "warning");
    }
    return step(1, "待打包", "等待打包", "journey", "进入打包流程");
  }

  async function downloadInfo(row, signal) {
    const info = await get(`${versionApi(row)}/apk-download-info`, signal);
    if (!info.available || info.project_id !== vw.project || !versionIdsMatch(info.version_id, row.id) ||
        info.channel !== state.scope.channel_id || info.platform !== state.scope.platform) {
      throw new Error("产物与当前交付线不匹配，请刷新核实");
    }
    return info;
  }

  async function resolve(group, row = choose(group), signal) {
    const pipe = derive(group, row);
    if (pipe.action === "retry" && pipe.order) {
      const {data} = await get(orderApi(pipe.order), signal);
      const event = data.events?.find(item => item.event_type === "build_failed");
      pipe.failure = event?.payload || {};
    } else if (pipe.artifact && !pipe.published) {
      pipe.file = await downloadInfo(row, signal);
      if (pipe.file.build_number && pipe.build && String(pipe.file.build_number) !== String(pipe.build.build_number)) {
        throw new Error("安装包与当前构建任务不匹配，请检查构建记录");
      }
    }
    return pipe;
  }

  Object.assign(vw, {resolve, derive, choose, records, orderFor, downloadInfo, statusText});
})();
