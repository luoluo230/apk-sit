window.submitOnboarding = (() => {
  let created, pending = false;
  async function post(url, payload) {
    const result = await PortalUI.request(url, {
      method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(payload)
    });
    return result.data || result;
  }

  return async function submit(form, build, onConflict) {
    if (pending) return;
    const field = key => form.elements[key].value.trim();
    const status = document.getElementById("obStatus");
    const create = document.getElementById("obCreate");
    const start = document.getElementById("obBuild");
    const back = document.getElementById("obBack");
    const payload = {
      name:field("game"), id:field("pid"), slug:field("slug"), icon:form.dataset.icon || "",
      server_mode:field("mode"), capacity_tier:field("mode") === "casual_baas" ? field("tier") : "",
      env_keys:[field("env")], channels:[field("channel")], platforms:[field("platform")],
      git_url:field("git"), unity_project_path:field("unity"), default_git_branch:field("branch"),
      jenkins_instance_id:field("instance"), jenkins_job_id:field("job"), prepare_test_build:build,
      seed_version_group:{env_key:field("env"), channel_id:field("channel"), platform:field("platform"),
        version_name:field("version"), version_code:field("code")}
    };
    pending = true;
    form.inert = true;
    status.textContent = created ? "正在重试构建…" : "正在创建项目…";
    try {
      created ||= await post("/api/admin/projects/onboard", payload);
      const project = encodeURIComponent(created.project_id);
      const versions = "/admin/projects/" + project + "/versions";
      if (build) {
        status.textContent = "项目已创建，正在请求测试构建…";
        back.hidden = true;
        form.querySelectorAll("[data-edit]").forEach(b => b.disabled = true);
        create.textContent = "查看版本";
        create.onclick = () => location.assign(versions);
        if (!created.version_id) throw new Error("缺少首版本标识，请查看版本");
        const order = await post("/api/projects/" + project + "/versions/" +
          encodeURIComponent(created.version_id) + "/quick-build", {first_build:true});
        if (order.status === "build_failed") throw new Error("构建失败，请检查构建记录");
        if (!order.payload?.build_job_id || !["building", "artifacts_ready"].includes(order.status)) {
          throw new Error("未确认构建任务，请在版本页核实后再操作");
        }
        status.textContent = "测试构建请求已受理";
        location.assign(versions);
      } else {
        status.textContent = "项目已创建";
        location.assign("/admin/projects");
      }
    } catch (error) {
      if (created) {
        start.textContent = "重试测试构建";
        start.disabled = !error.status && !error.result;
        status.textContent = "项目已创建。" + error.message;
      } else {
        if (error.status === 409) onConflict(error.message.includes("短名") ? "slug" : "pid");
        status.textContent = error.message;
      }
    } finally {
      pending = false;
      form.inert = false;
    }
  };
})();
