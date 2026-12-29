(() => {
  "use strict";
  const root = document.querySelector(".knowledge");
  if (!root) return;
  const error = root.querySelector("#docError");
  const suffix = root.dataset.suffix;
  window.addEventListener("pageshow", event => {
    if (event.persisted) location.reload();
  });

  function submit(button, task) {
    error.hidden = true;
    PortalUI.run("knowledge", button, task).catch(err => {
      error.textContent = err.message;
      error.hidden = false;
      error.scrollIntoView({block: "center"});
    });
  }

  const star = root.querySelector("[data-star-doc]");
  if (star) {
    star.disabled = false;
    const label = star.querySelector("span");
    star.addEventListener("click", () => submit(star, async () => {
      const desired = star.getAttribute("aria-pressed") !== "true";
      let active;
      try {
        active = await window.PmUserFavorites.togglePageFavorite("document", star.dataset.starDoc, desired);
      } catch {
        throw new Error("未能确认收藏状态，请检查网络后重试");
      }
      star.setAttribute("aria-pressed", String(active));
      label.textContent = active ? "取消收藏" : "收藏文档";
    }));
  }

  const write = (url, method, data) => PortalUI.request(url, {
    method, headers: {"Content-Type": "application/json"}, body: JSON.stringify(data)
  });

  root.querySelectorAll("[data-delete]").forEach(button => {
    button.addEventListener("click", async () => {
      if (!await PortalUI.confirmAction({title: "删除文档", action: "删除",
        message: "删除后无法恢复。", details: {"文档": button.dataset.title}})) return;
      submit(button, async () => {
        await write("/docs/" + button.dataset.delete, "DELETE", {expected_updated_at: button.dataset.version});
        location.assign("/docs" + suffix);
      });
    });
  });

  const permissions = root.querySelector("#permForm");
  if (permissions) {
    permissions.querySelector("[type=submit]").disabled = false;
    const change = (button, data) => submit(button, async () => {
      await write(location.pathname, "POST", {...data, expected_updated_at: permissions.dataset.version});
      location.reload();
    });
    permissions.addEventListener("submit", event => {
      event.preventDefault();
      change(event.submitter, Object.fromEntries(new FormData(permissions)));
    });
    root.querySelectorAll("[data-revoke]").forEach(button => {
      button.addEventListener("click", async () => {
        const user = button.dataset.revoke;
        if (await PortalUI.confirmAction({title: "移除文档权限", message: "该用户将无法阅读或下载此文档。",
          action: "移除", details: {"用户": user}})) change(button, {user, role: "remove"});
      });
    });
  }

  const form = root.querySelector("#docForm");
  if (!form) return;
  const id = form.dataset.id;
  const input = form.querySelector("#docAttInput");
  const list = form.querySelector("#docAttList");
  const pending = new WeakMap();
  input.disabled = false;
  form.querySelector("[type=submit]").disabled = false;
  input.addEventListener("change", () => {
    for (const file of input.files) {
      const chip = document.createElement("button");
      chip.type = "button";
      chip.className = "pm-btn";
      chip.title = "移除附件";
      chip.textContent = file.name + " ×";
      pending.set(chip, file);
      list.append(chip);
    }
    input.value = "";
  });
  list.addEventListener("click", event => event.target.closest("button")?.remove());

  form.addEventListener("submit", event => {
    event.preventDefault();
    submit(event.submitter, async () => {
      const data = Object.fromEntries(new FormData(form));
      data.pinned = form.elements.pinned.checked;
      data.expected_updated_at = form.dataset.version;
      data.attachments = [];
      form.inert = true;
      try {
        for (const chip of list.children) {
          if (!chip.dataset.id) {
            const body = new FormData();
            body.append("file", pending.get(chip));
            body.append("doc_id", id);
            const result = await PortalUI.request("/docs/upload", {method: "POST", body});
            chip.dataset.id = result.id;
          }
          data.attachments.push({id: chip.dataset.id});
        }
        const doc = await write(id ? "/docs/" + id : "/docs", id ? "PUT" : "POST", data);
        location.assign("/docs/" + doc.id + suffix);
      } finally {
        form.inert = false;
      }
    });
  });
})();
