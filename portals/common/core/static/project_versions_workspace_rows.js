(() => {
  "use strict";
  const vw = window.VersionWorkspace;
  const {state, el, esc, canEdit} = vw;
  const paths = {
    arrow: "M3 12h17m-7-7 7 7-7 7", tick: "M4 12l5 5L20 6", cross: "M5 5l14 14M5 19 19 5",
    warn: "M12 2 1 21h22L12 2ZM12 9v5m0 3v.3", next: "m9 5 7 7-7 7",
    retry: "M20 3v7h-7m7-1a8 8 0 1 0-.6 7", check: "M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0ZM7 12l3 3 7-7",
  };
  const icon = name => `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${paths[name]}"/></svg>`;
  const tag = (text, tone) => `<span class="vw-tag" data-color="${tone}">${esc(text)}</span>`;
  const button = (action, text, primary = false, glyph = "", disabled = "") =>
    `<button type="button" data-do="${action}" class="p7-button"${primary ? ' data-tone="primary"' : ""}
      ${disabled ? `disabled title="${esc(disabled)}"` : ""}>${glyph ? icon(glyph) : ""}${esc(text)}</button>`;
  const headings = [...el(".vw-history thead").querySelectorAll("th")].map(th => th.textContent);
  const pad = number => String(number).padStart(2, "0");
  const date = text => String(text || "—").replace(/^\d{4}-(\d\d)-(\d\d)[ T](\d\d:\d\d).*$/, "$1 月 $2 日 $3");
  const duration = item => item.duration_seconds != null
    ? `${pad(Math.floor(item.duration_seconds / 60))}:${pad(Math.floor(item.duration_seconds % 60))}`
    : item.duration || "—";

  function buildRows() {
    const link = el("#versionBuildHistoryLink");
    link.href = vw.links().history;
    link.hidden = false;
    el("#vwBuilds").innerHTML = state.builds.slice(0, 2).map((item, i) => {
      const tone = item.building ? "primary" : item.result === "SUCCESS" ? "success" :
        ["FAILURE", "ABORTED"].includes(item.result) ? "danger" : "warning";
      const cells = [
        `<button type="button" data-task="${i}">#${esc(item.build_number)}</button>`,
        esc(item.row.version_code), esc(item.instance_name || item.instance_id || "—"), esc(date(item.started_at)),
        esc(duration(item)), tag(item.status_label || "未知", tone), `<button type="button" data-log="${i}">日志</button>`,
      ];
      return `<tr>${cells.map((cell, index) => `<td data-label="${headings[index]}">${cell}</td>`).join("")}</tr>`;
    }).join("") || '<tr><td colspan="7">暂无构建记录</td></tr>';
  }

  function track(pipe) {
    const desc = ["配置已就绪", pipe.index > 1 ? "产物已生成" : "等待准备",
      pipe.index > 2 ? "已通过验收" : "等待打包", "等待验收"];
    desc[pipe.index] = pipe.index === 3 ? pipe.title : pipe.desc;
    return ["准备", "打包", "验收", "上线"].map((label, i) => {
      const done = i < pipe.index || (pipe.published && pipe.tone === "success");
      const locked = i > pipe.index;
      const color = done ? "success" : locked ? "muted" : pipe.tone;
      const badge = done ? icon("tick") : color === "danger" ? icon("cross") : i + 1;
      const reason = locked ? `请先完成${["准备", "打包", "验收"][i - 1]}` : "";
      return `<div class="vw-stage" data-color="${color}">
        <button type="button" data-step="${i}" ${locked ? `disabled title="${reason}"` : ""}
          ${i === pipe.index ? 'aria-current="step"' : ""}>
          <b>${badge}</b><span><strong>${label}</strong>${esc(desc[i])}</span>
        </button>${i < 3 ? icon("arrow") : ""}</div>`;
    }).join("");
  }

  function summary(pipe) {
    const {row, order, failure, file, action, build, missing} = pipe;
    const plan = order?.payload || {};
    if (action === "retry") {
      const task = failure?.build_number || plan.build_job_id || build?.build_number;
      const raw = failure?.failure_summary || build?.failure_summary || "";
      const offline = /断开连接|离线|offline|connection|unreachable/i.test(raw);
      const title = offline ? "构建节点断开连接" : raw && raw !== "FAILURE" ? raw : "打包失败";
      const hint = offline ? "请检查节点连接，再重试打包。" : failure?.retry_hint || "请查看日志，修正后再重试打包。";
      return [title, `${task ? `任务 #${task} ` : "本次打包"}未生成安装包。${hint}`, button("logs", "查看日志"), "retry"];
    }
    if (file) {
      const details = [`VersionCode ${row.version_code}`, file.size_label, plan.owner && `负责人 ${plan.owner}`,
        plan.release_window && `${date(plan.release_window)} 上线窗口`];
      return [file.file_name, details.filter(Boolean).join("    ·    "), button("download", "下载产物"), "check"];
    }
    return [pipe.title, pipe.index === 0 && !pipe.closed ? missing.map(item => item.label).join("；")
      : [row && `VersionCode ${row.version_code}`, state.caption].filter(Boolean).join(" · "), "", ""];
  }

  function result(pipe) {
    const [title, hint, secondary, glyph] = summary(pipe);
    const platform = {android: "android", ios: "ios", windows: "windows"}[state.scope.platform];
    const danger = pipe.tone === "danger";
    const symbol = danger || pipe.index === 0 ? icon("warn") : platform
      ? `<span class="vw-artifact-icon" aria-hidden="true" style="--symbol:url('/static/project_ui/svg/file_${platform}.svg')"></span>` : icon("check");
    const write = ["retry", "edit", "new"].includes(pipe.action);
    const revoke = vw.canWithdraw(pipe)
      ? '<button type="button" data-do="withdraw" class="p7-button" data-tone="danger">撤回下线</button>' : "";
    const reason = pipe.action === "retry" && vw.root.dataset.canBuild !== "true" ? "无构建权限"
      : write && !canEdit ? "当前账号仅可查看" : write && pipe.readonly ? "归档或失效版本不可操作" : "";
    return `<div class="vw-result" data-color="${danger ? "danger" : "primary"}">
      <div><strong>${symbol}${esc(title)}</strong><p>${esc(hint)}</p></div>
      <div class="vw-actions">${secondary}${revoke}${button(pipe.action, pipe.label, true, glyph, reason)}</div>
    </div>`;
  }

  function empty(message, retry, clear) {
    el("#versionGroups").setAttribute("aria-busy", "false");
    el("#versionGroups").innerHTML = `<div class="vw-empty" role="${retry ? "alert" : "status"}">
      <h2>版本组</h2><p>${esc(message)}</p><div class="vw-tools">
      ${retry ? button("reload", "重试", true) + button("clear", "重新选择") : button("manage", "交付线矩阵")}
      <a href="${vw.admin}/overview?${vw.query({env_key: el("#versionEnv").value})}">项目总览</a></div></div>`;
    if (retry) {
      el('[data-do="reload"]').onclick = retry;
      el('[data-do="clear"]').onclick = clear;
      el("#vwBuilds").innerHTML = '<tr><td colspan="7">当前交付线加载失败</td></tr>';
    }
  }

  function trackBuild(host, pipe) {
    const order = pipe.order;
    if (order?.status !== "building") return;
    const panel = host.querySelector(".vw-result > div");
    const stop = PortalTask.watch(panel, async signal => {
      const {data} = await vw.get(vw.orderApi(order) + "?view=build", signal);
      const payload = order.payload || {};
      if (data.project_id !== vw.project || data.release_order_id !== order.release_order_id ||
          String(payload.build_job_id || "") !== data.build_number ||
          String(payload.jenkins_instance_id || "") !== data.instance_id ||
          String(payload.jenkins_job || "") !== data.job) {
        return {phase: "unknown", message: "构建任务已变更，请刷新核实"};
      }
      if (["success", "failure", "cancelled"].includes(data.phase)) {
        const refresh = () => {
          if (state.current === pipe && panel.isConnected && !state.writing && !vw.dialog.open) vw.load();
        };
        if (vw.dialog.open) vw.dialog.addEventListener("close", refresh, {once: true, signal: state.controller.signal});
        else setTimeout(refresh, 0);
      }
      return data;
    }, 5000, phase => {
      const [label, tone] = ({
        running: ["打包中", "primary"], accepted: ["排队中", "primary"],
        failure: ["打包失败", "danger"], success: ["产物已生成", "success"],
        cancelled: ["已取消", "warning"],
      })[phase] || ["结果未知", "warning"];
      const badge = host.querySelector(".vw-head .vw-tag");
      badge.textContent = label;
      badge.dataset.color = tone;
      const stage = host.querySelector('[data-step="1"]');
      stage.parentElement.dataset.color = tone;
      stage.querySelector("span").lastChild.textContent = label;
    });
    state.controller.signal.addEventListener("abort", stop, {once: true});
  }

  function render() {
    buildRows();
    const pipe = state.current;
    if (!pipe) return empty(canEdit ? "当前交付线尚无版本组，请先新建版本组。" : "当前交付线尚无版本组。");
    const host = el("#versionGroups");
    host.setAttribute("aria-busy", "false");
    host.innerHTML = `<div class="vw-head"><h2>版本组</h2>
      <button type="button" class="vw-select" data-do="manage" aria-label="选择和管理版本组" aria-haspopup="dialog">
        <span>${esc(pipe.group.version_name)}</span></button>
      ${tag(pipe.title, pipe.action === "accept" && pipe.tone === "primary" ? "warning" : pipe.tone)}
      ${pipe.links.release ? `<a href="${esc(pipe.links.release)}" class="vw-release">查看发布单${icon("next")}</a>` : ""}
    </div><div class="vw-track" aria-label="发版四步">${track(pipe)}</div>${result(pipe)}`;
    trackBuild(host, pipe);
  }
  Object.assign(vw, {render, empty, button, date});
})();
