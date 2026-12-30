(() => {
  "use strict";
  const feedback = document.getElementById("wsFeedback");
  const form = document.querySelector(".ws-card form");
  const {request, confirmAction, run} = window.PortalUI;
  const types = {wsNoteForm: "notes", wsBookmarkForm: "bookmarks", wsCredForm: "credentials"};
  const show = (text, error = false) => {
    feedback.setAttribute("role", error ? "alert" : "status");
    feedback.textContent = text;
  };
  const here = new URL(location.href);
  const result = sessionStorage.getItem("workspace-result");
  if (result) {
    sessionStorage.removeItem("workspace-result");
    const text = {saved: "已保存", deleted: "已删除", uploaded: "上传成功"}[result];
    if (text) show(text);
  }

  function refresh(result) {
    here.searchParams.delete("edit");
    sessionStorage.setItem("workspace-result", result);
    location.replace(here);
  }

  async function upload() {
    const input = document.getElementById("wsFileInput");
    const files = Array.from(input.files);
    if (!files.length) return show("请选择文件", true);
    const errors = [];
    input.disabled = true;
    try {
      for (const file of files) {
        const body = new FormData();
        body.append("file", file);
        try {
          await request("/workspace/upload", {method: "POST", body, timeout: 120000});
        } catch (error) {
          errors.push(file.name + " — " + error.message);
        }
      }
    } finally {
      input.disabled = false;
    }
    if (!errors.length) return refresh("uploaded");
    const count = files.length - errors.length;
    if (count) {
      const response = await fetch(location.href, {cache: "no-store"});
      const doc = new DOMParser().parseFromString(await response.text(), "text/html");
      const rows = doc.querySelector(".ws-card tbody");
      if (rows) document.querySelector(".ws-card tbody").replaceWith(rows);
    }
    show("已上传 " + count + " 个文件。" + errors.join("。"), true);
  }

  async function save() {
    if (form.getAttribute("id") === "wsUploadForm") return upload();
    const data = Object.fromEntries(new FormData(form));
    const id = data.id;
    if (id) data.version = form.dataset.version;
    const path = "/workspace/" + types[form.getAttribute("id")] + (id ? "/" + encodeURIComponent(id) : "");
    await request(path, {method: id ? "PUT" : "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify(data)});
    refresh("saved");
  }

  form?.addEventListener("submit", event => {
    event.preventDefault();
    show("");
    run("workspace-save", form.querySelector("button[type=submit]"), save).catch(error => show(error.message, true));
  });

  // Enable writes only once the asynchronous submit handler owns the form.
  if (form) form.querySelector("button[type=submit]").disabled = false;

  async function remove(button, type) {
    const key = button.dataset.name || button.dataset.id;
    const accepted = await confirmAction({title: "确认删除", message: "删除后无法恢复。",
      details: {"删除内容": button.dataset.name || button.closest("tr")?.cells[0].textContent ||
        button.closest(".ws-note")?.querySelector("h3")?.textContent}, action: "删除"});
    if (!accepted) return;
    const headers = type === "notes" ? {"X-Note-Version": button.dataset.version} : {};
    await run("delete-" + key, button, async () => {
      await request("/workspace/" + type + "/" + encodeURIComponent(key), {method: "DELETE", headers});
      refresh("deleted");
    });
  }

  async function toggle(button) {
    const output = button.previousElementSibling;
    if (button.textContent === "隐藏") {
      output.textContent = "••••••••";
      button.textContent = "显示";
      return;
    }
    const data = await request("/workspace/credentials/" + encodeURIComponent(button.dataset.id) + "/reveal");
    output.textContent = data.password;
    button.textContent = "隐藏";
  }

  const actions = {"ws-del-file": "file", "ws-del-bookmark": "bookmarks",
    "ws-del-cred": "credentials", "ws-del-note": "notes"};
  document.querySelector(".ws-card").addEventListener("click", event => {
    const button = event.target.closest("button[type=button]");
    if (!button || button.disabled) return;
    const key = Object.keys(actions).find(name => button.classList.contains(name));
    const job = key ? remove(button, actions[key]) : button.matches(".ws-show-pwd") && toggle(button);
    if (job) job.catch(error => show(error.message, true));
  });
})();
