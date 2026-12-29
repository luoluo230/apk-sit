(() => {
  const form = document.getElementById("reportTemplateForm");
  const info = document.getElementById("reportFeedback");
  form.addEventListener("submit", event => {
    event.preventDefault();
    const name = form.querySelector("#tplName").value.trim();
    const project = form.querySelector("#tplProjectId").value;
    const description = form.querySelector("#tplDesc").value.trim();
    info.textContent = "";
    if (!name) {
      info.textContent = "模板名称不能为空";
      form.querySelector("#tplName").focus();
      return;
    }
    PortalUI.run("report-template", form.querySelector("button[type=submit]"), async () => {
      try {
        await PortalUI.request("/admin/reports/templates", {
          method:"POST", headers:{"Content-Type":"application/json"},
          body: JSON.stringify({name, description, project_id:project})
        });
        const url = new URL(location.href);
        if (project) url.searchParams.set("project_id", project);
        else url.searchParams.delete("project_id");
        url.searchParams.delete("templates_page");
        url.searchParams.delete("exports_page");
        url.hash = "templates_page";
        if (url.search === location.search) location.reload();
        else location.assign(url);
      } catch (error) {
        info.textContent = error.message;
      }
    });
  });
})();
