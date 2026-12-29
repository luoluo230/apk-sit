(() => {
  "use strict";
  const vw = window.VersionWorkspace;
  const {state, dialog, el, esc, button, canEdit, get, report, admin, query, versionApi, submit, write} = vw;
  let view = 0;

  function show(title, body, footer = "", wide = false) {
    const id = ++view;
    dialog.classList.toggle("vw-wide", wide);
    dialog.innerHTML = `<form>
      <h2 id="vwDialogTitle">${esc(title)}</h2>
      <button type="button" class="p7-close" data-do="close" aria-label="关闭">×</button>
      <small>${esc(state.caption)}</small>
      <div data-error tabindex="-1" role="alert" hidden></div>
      ${body}${footer ? `<footer>${footer}</footer>` : ""}
    </form>`;
    if (!dialog.open) dialog.showModal();
    dialog.querySelector("input:not([readonly]), textarea, .p7-close")?.focus();
    dialog.querySelector("form").onsubmit = event => event.preventDefault();
    dialog.scrollTop = 0;
    return () => dialog.open && id === view && state.ready;
  }

  function form(title, body, label, handler) {
    show(title, `<div class="vw-fields">${body}</div>`, button("close", "取消") +
      `<button class="p7-button" type="submit" data-tone="primary">${label}</button>`);
    const node = dialog.querySelector("form");
    node.onsubmit = event => {
      event.preventDefault();
      const payload = Object.fromEntries(new FormData(node));
      handler(event.submitter || node.querySelector('[type="submit"]'), payload);
    };
    node.querySelector("input:not([readonly]), select")?.focus();
    return node;
  }

  function groupForm(group) {
    if (!canEdit) return;
    const action = group ? "update" : "create";
    const node = form(group ? "编辑版本组" : "新建版本组", `
      <label>版本号<input name="version_name" placeholder="例如 1.0.0" required pattern=".*\\S.*" ${group ? "readonly" : ""}></label>
      <label>版本模式<select name="version_mode"><option value="general">通用版本</option><option value="commercial">商业化版本</option></select></label>
      <label>状态<select name="status"><option value="active">有效</option><option value="archived">归档</option></select></label>
      <label class="vw-check"><input type="checkbox" name="recommended">标记为推荐版本组</label>
      <label class="vw-full">说明<textarea name="notes" rows="3" placeholder="版本组说明（对外大版本说明等）"></textarea></label>
      <small class="vw-full">版本组由当前环境和平台下的全部渠道共享。</small>`, group ? "保存" : "创建版本组",
    (trigger, data) => {
      data.version_name = data.version_name.trim();
      data.recommended = !!data.recommended;
      submit(trigger, () => write(`${admin}/version-groups/${action}`, {...data, ...state.scope}),
        group ? "版本组已更新" : "版本组已创建", {version_name: data.version_name, version_id: ""});
    });
    if (group) {
      for (const key of ["version_name", "version_mode", "status", "notes"]) node.elements[key].value = group[key] || "";
      node.elements.recommended.checked = !!group.recommended;
    }
  }

  function versionForm(group) {
    if (!canEdit) return;
    const groups = state.groups.filter(item => item.status !== "archived");
    if (!groups.length) return groupForm();
    const node = form("创建版本", `
      <label>版本组<select name="version_name" required>${groups.map(item =>
        `<option>${esc(item.version_name)}</option>`).join("")}<option value="">＋ 新建版本组…</option></select></label>
      <label>VersionCode<input name="version_code" placeholder="例如 20260613" required pattern=".*\\S.*"></label>
      <label>状态<select name="version_status"><option value="draft">草稿</option><option value="testing">测试中</option><option value="active">有效</option></select></label>
      <label class="vw-full">说明<textarea name="notes" rows="3" placeholder="本次 VersionCode 的变更说明"></textarea></label>`,
    "创建并编辑发版", (trigger, data) => submit(trigger, () =>
      write(`${admin}/versions/create`, {...data, ...state.scope}), "VersionCode 已创建", result => ({
      version_id: result.version?.id || result.version_id || result.versions?.[0]?.id || "",
      version_code: data.version_code.trim(), version_name: data.version_name, action: "edit_release",
    })));
    if (groups.includes(group)) node.elements.version_name.value = group.version_name;
    node.elements.version_name.onchange = event => { if (!event.target.value) groupForm(); };
  }

  async function removeGroup(trigger, group) {
    if (!canEdit) return;
    const ok = await PortalUI.confirmAction({title: "删除版本组", action: "删除",
      message: `当前环境和平台下所有渠道共享该版本组，删除将同时移除 ${group.version_code_count} 个 VersionCode，无法撤销。`,
      details: {项目: vw.project, 环境: state.scope.env_key, 平台: state.scope.platform, 版本组: group.version_name},
      acknowledgement: "已确认删除范围及影响"});
    if (ok) submit(trigger, () => write(`${admin}/versions/delete-group`, {...state.scope, version_name: group.version_name}),
      "版本组已删除", {version_id: "", version_name: ""});
  }

  async function logs(item) {
    if (!item) {
      const pipe = state.current;
      show("打包日志", `<p>${esc(pipe.failure?.failure_summary || "暂无构建日志")}</p>
        <a href="${esc(pipe.links.history)}">打开构建与产物</a>`);
      return;
    }
    const active = show(`任务 #${item.build_number} · 构建日志`, `<pre>日志加载中…</pre>
      <a href="${esc(vw.links(null, item.row).history)}&build_number=${esc(item.build_number)}">查看构建详情</a>`);
    try {
      const qs = query({project_id: vw.project, instance_id: item.instance_id, version_id: item.version_id});
      const {build} = await get(`/api/build/${vw.segment(item.build_number)}/detail?${qs}`);
      if (!active()) return;
      if (!vw.versionIdsMatch(build.version_id, item.version_id) || build.project_id !== vw.project ||
          build.instance_id !== item.instance_id) throw new Error("日志与任务范围不匹配");
      el("pre").textContent = build.log || build.failure_summary || "暂无构建日志";
    } catch (error) {
      if (active()) {
        el("pre").remove();
        report(error, () => logs(item));
      }
    }
  }

  async function download(row) {
    const active = show("下载产物", "<p>正在核实产物…</p>");
    try {
      const info = await vw.downloadInfo(row);
      if (!active()) return;
      const entries = [[info.local_download_url, "本地下载", info.local_qr_dataurl],
        [info.public_download_url || info.oss_download_url, "公网下载", info.public_qr_dataurl || info.oss_qr_dataurl]];
      const links = entries.filter(([url]) => url && /^https?:$/.test(new URL(url, location.href).protocol));
      if (!links.length) throw new Error("暂无有效的下载地址");
      show(info.file_name, `<p>VersionCode ${esc(row.version_code)} · ${esc(info.size_label)}</p>
        <div class="vw-tools">${links.map(([url, label, qr]) => `<a href="${esc(url)}" target="_blank" rel="noopener" download>
          ${/^data:image\/png;base64,/.test(qr) ? `<img width="148" src="${esc(qr)}" alt="${label}二维码">` : ""}${label}</a>`).join("")}</div>
        <small>${esc(info.public_download_hint || "")}</small>`);
    } catch (error) {
      if (active()) { el("#vwDialog p").remove(); report(error, () => download(row)); }
    }
  }

  function accept(pipe) {
    if (!pipe.artifact || pipe.closed || pipe.published || !pipe.file) return;
    const writable = canEdit && !pipe.readonly;
    show("产物验收", `<strong>${esc(pipe.file.file_name)}</strong>
      <p>VersionCode ${esc(pipe.row.version_code)} · ${esc(pipe.file.size_label)} · ${esc(pipe.title)}</p>
      <div class="vw-tools">${button("download", "下载产物")}<a href="${esc(pipe.links.history)}">打开构建与产物</a>
      <a href="${esc(pipe.links.journey)}">打包流程</a></div>
      ${writable ? '<label>验收说明<textarea name="note" maxlength="500" rows="3"></textarea></label>' : "<p>当前版本仅可查看</p>"}`,
    writable ? button("failed", "验收不通过") + button("passed", "通过验收", true) : button("close", "关闭"));
  }

  function decide(trigger, status) {
    const pipe = state.current;
    if (!pipe?.artifact || !pipe.file || pipe.readonly || pipe.closed || pipe.published || !el("[name=note]")) return;
    const note = el("[name=note]").value.trim();
    submit(trigger, async () => {
      const file = await vw.downloadInfo(pipe.row);
      if (["build_number", "file_name", "size_bytes", "build_time"].some(key => file[key] !== pipe.file[key])) {
        throw new Error("产物已变更，请刷新后重新验收");
      }
      return write(`${versionApi(pipe.row)}/client-acceptance`, {status, note});
    }, status === "passed" ? "已标记验收通过" : "已标记验收不通过");
  }
  Object.assign(vw, {show, groupForm, versionForm, removeGroup, logs, download, accept, decide});
})();
