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
  const result = document.querySelector("#reportResult");
  const retry = document.querySelector("#retryHistory");
  const links = document.querySelectorAll(".report-run");
  let busy = false;

  function feedback(message, error = false, retryable = false) {
    result.parentElement.hidden = false;
    result.parentElement.toggleAttribute("data-error", error);
    result.textContent = message;
    retry.hidden = !retryable;
  }

  async function refreshHistory() {
    const url = new URL(location.href);
    url.searchParams.delete("exports_page");
    url.searchParams.set("section", "exports");
    const response = await fetch(url, {cache: "no-store", redirect: "error"});
    if (!response.ok) throw new Error("history");
    const doc = new DOMParser().parseFromString(await response.text(), "text/html");
    const history = doc.getElementById("exports_page");
    if (!history) throw new Error("history");
    document.querySelector("#exports_page").replaceWith(history);
    url.searchParams.delete("section");
    window.history.replaceState(window.history.state, "", url);
  }

  async function download(link) {
    const response = await fetch(link.href, {cache: "no-store", redirect: "manual"});
    if (response.type === "opaqueredirect" || response.status === 401) return "登录已失效，请重新登录。";
    if (response.status === 403) return "没有导出权限，请检查项目访问权限。";
    if ([404, 409].includes(response.status)) return "模板或项目已失效，请重新选择。";
    const disposition = response.headers.get("Content-Disposition") || "";
    const match = disposition.match(/^attachment;\s*filename="?([a-zA-Z0-9_.-]+\.csv)"?$/i);
    if (!response.ok || !match || !/^text\/csv\b/i.test(response.headers.get("Content-Type") || "")) {
      return "未收到有效的 CSV 文件，请先核对导出记录。";
    }
    const blob = await response.blob();
    if (!blob.size) return "收到空文件，请先核对导出记录。";
    const anchor = document.createElement("a");
    anchor.href = URL.createObjectURL(blob);
    anchor.download = match[1];
    anchor.click();
    setTimeout(() => URL.revokeObjectURL(anchor.href), 60000);
    return "";
  }

  async function run(link) {
    if (busy) return;
    busy = true;
    retry.disabled = true;
    links.forEach(item => item.setAttribute("aria-disabled", "true"));
    let reading = !link;
    try {
      if (link) {
        feedback("报表生成中…");
        const error = await download(link);
        if (error) return feedback(error, true, true);
        reading = true;
      }
      await refreshHistory();
      feedback(link ? "已发起 CSV 下载，导出记录已刷新。" : "导出记录已刷新。");
    } catch {
      const message = reading ? "导出记录刷新失败，请仅重试刷新。" : "下载结果未知，请先核对导出记录。";
      feedback(message, true, true);
    } finally {
      busy = false;
      retry.disabled = false;
      links.forEach(item => item.removeAttribute("aria-disabled"));
    }
  }

  retry.addEventListener("click", () => run(null));
  links.forEach(link => link.addEventListener("click", event => {
    if (event.button || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    run(link);
  }));
})();
