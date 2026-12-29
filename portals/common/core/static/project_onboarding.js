(() => {
  "use strict";
  const el = id => document.getElementById(id);
  const form = el("obForm"), f = form.elements, status = el("obStatus");
  const panels = [...form.querySelectorAll("section")];
  let step = 0, visited = 0;
  const value = key => f[key].value.trim();
  const selected = key => f[key].selectedOptions[0]?.text || "";
  const baas = () => value("mode") === "casual_baas";

  function preview() {
    const mode = !value("mode") ? "" : baas() ? "休闲服务 · BaaS" : "自建服务器 · Topology";
    const tier = baas() ? value("tier") && value("tier") + " 档" : mode && "不适用";
    const scope = ["env","channel","platform"].map(selected);
    const values = [mode, tier, ...scope, value("version")];
    el("obCapacity").hidden = !baas();
    for (const radio of f.tier) radio.disabled = !baas();
    el("obName").textContent = value("game") || "待设置";
    el("obId").textContent = value("pid") || "待设置";
    document.querySelectorAll(".ob dd").forEach((dd, i) => {
      dd.textContent = visited >= (i === 5 ? 2 : 1) && values[i] || "待设置";
    });
    const limit = {S:"1,000", M:"10,000", L:"100,000"}[value("tier")];
    const rows = [
      [value("game"), "项目 ID：" + value("pid") + "   ·   访问短名：" + (value("slug") || "—")],
      [mode + (baas() ? "   /   " + tier + "（目标 " + limit + " CCU 以内）" : ""), scope.join("   /   ")],
      [(value("job") || "暂不构建") + "   ·   " + value("branch"),
        "首版 " + value("version") + "   ·   VersionCode " + value("code") + "   ·   " + selected("instance").split(" · ")[0]]
    ];
    form.querySelectorAll(".ob-review").forEach((row,i) => {
      row.querySelector("b").textContent = rows[i][0];
      row.querySelector("small").textContent = rows[i][1];
    });
    const reason = !["development","testing"].includes(value("env")) ? "请选择开发或测试环境"
      : !value("job") ? "请选择有权限的在线 Jenkins 实例和任务"
      : !value("git") || !value("unity") ? "请填写 Git 仓库和 Unity 项目路径" : "";
    el("obBuild").disabled = !!reason;
    el("obBuild").title = reason;
    if (step === 3) status.textContent = reason;
  }

  function show(index) {
    step = index;
    visited = Math.max(visited, step);
    status.textContent = "";
    panels.forEach((panel,i) => panel.hidden = i !== step);
    document.querySelectorAll(".ob li").forEach((li,i) => {
      li.classList.toggle("is-past", i < step);
      if (i === step) li.setAttribute("aria-current","step");
      else li.removeAttribute("aria-current");
      li.firstChild.textContent = i < step ? "✓" : i+1;
    });
    el("obBack").textContent = step ? "上一步" : "取消";
    el("obNext").hidden = step === 3;
    el("obCreate").hidden = el("obBuild").hidden = step !== 3;
    preview();
  }
  f.instance.onchange = () => {
    const jobs = JSON.parse(f.instance.selectedOptions[0]?.dataset.jobs || "[]");
    f.job.replaceChildren(...(jobs.length ? jobs.map(job => new Option(job,job))
      : [new Option(value("instance") ? "暂无可用任务" : "请先选择实例","")]));
    f.job.disabled = !jobs.length;
    preview();
  };
  form.oninput = event => { event.target.setCustomValidity(""); preview(); };
  form.onsubmit = event => {
    event.preventDefault();
    if (step === 3) return;
    for (const input of panels[step].querySelectorAll("input,select")) {
      if (input.required && input.type === "text" && !input.value.trim()) input.setCustomValidity("请填写此字段");
      if (!input.reportValidity()) return;
    }
    show(step+1);
  };
  el("obBack").onclick = () => step ? show(step-1) : location.assign("/admin/projects");
  form.querySelectorAll("[data-edit]").forEach(button => button.onclick = () => show(+button.dataset.edit));
  const conflict = key => { show(0); requestAnimationFrame(() => f[key].focus()); };
  el("obCreate").onclick = () => submitOnboarding(form,false,conflict);
  el("obBuild").onclick = () => submitOnboarding(form,true,conflict);
  el("obPick").onclick = () => el("obFile").click();
  el("obFile").onchange = async event => {
    const file = event.target.files[0];
    if (!file) return;
    const body = new FormData();
    body.append("icon",file);
    form.inert = true;
    status.textContent = "正在上传…";
    try {
      const result = await PortalUI.request("/admin/projects/upload-icon",{method:"POST",body});
      if (!result.url) throw new Error("上传失败");
      form.dataset.icon = el("obIcon").src = el("obCover").src = result.url;
      status.textContent = "图标已更新";
    } catch (error) { status.textContent = error.message; }
    finally { form.inert = false; event.target.value = ""; }
  };
  show(0);
})();
