(() => {
  "use strict";
  const ui = window.PortalUI;
  const form = document.getElementById("productForm");
  const catalog = "/admin/products";
  const route = id => catalog + "/" + encodeURIComponent(id);

  async function remove(button) {
    const {id, name, version} = button.dataset;
    if (!await ui.confirmAction({title: "删除产品", message: "删除后官网入口也会一起消失。",
      action: "删除", details: {"产品名称": name}})) return;
    await ui.run("remove-" + id, button, async () => {
      await ui.request(route(id), {method: "DELETE", headers: {"X-Product-Version": version}});
      location.reload();
    });
  }

  document.querySelectorAll(".prod-del").forEach(button => {
    button.onclick = () => remove(button).catch(error => ui.notify(error.message, "error"));
  });
  if (!form) return;
  const existing = form.elements.namedItem("draft_id") ? "" : form.elements.namedItem("id").value;
  const gallery = JSON.parse(form.dataset.gallery);
  const submit = form.querySelector("[type=submit]");
  const feedback = document.getElementById("formResult");
  const clear = document.getElementById("clearVideoBtn");
  const inputs = Array.from(form.querySelectorAll("[type=file]"));
  let busy = false;

  function message(text, error = false) {
    feedback.setAttribute("role", error ? "alert" : "status");
    feedback.textContent = text;
    if (error) feedback.scrollIntoView({block: "nearest"});
  }

  async function perform(label, task) {
    if (busy) return;
    busy = true;
    message(label);
    for (const control of [...inputs, submit, clear]) control.disabled = true;
    try {
      await task();
    } catch (error) {
      message(error.message, true);
    } finally {
      for (const control of [...inputs, submit, clear]) control.disabled = false;
      busy = false;
    }
  }

  form.onsubmit = event => {
    event.preventDefault();
    perform("正在保存…", async () => {
      const body = new FormData(form);
      body.set("version", form.dataset.version);
      body.set("gallery", JSON.stringify(gallery));
      body.set("cover_image", form.dataset.cover);
      const result = await ui.request(existing ? route(existing) : catalog, {
        method: existing ? "PUT" : "POST", body
      });
      if (!result.ok) throw new Error("未确认保存结果，请刷新列表核对");
      message("保存成功，正在返回…");
      location.assign(catalog);
    });
  };

  function showVideo(url, preview) {
    form.elements.namedItem("video_url").value = url;
    const box = document.getElementById("videoPreview");
    document.getElementById("videoStatus").textContent = url ? "当前视频：" + url : "未上传视频";
    box.replaceChildren();
    box.classList.toggle("is-hidden", !url);
    if (!url) return;
    const video = document.createElement("video");
    video.controls = true;
    video.src = preview;
    box.appendChild(video);
  }

  function preview(kind, data) {
    if (kind === "video") return showVideo(data.url, data.preview);
    const image = new Image();
    image.alt = data.path;
    image.src = data.preview;
    if (kind === "cover") {
      form.dataset.cover = data.path;
      document.getElementById("coverPreview").replaceChildren(image);
      document.getElementById("coverStatus").textContent = "封面已上传：" + data.path;
      return;
    }
    gallery.push(data.path);
    const box = document.createElement("div");
    box.className = "gallery-item";
    const label = document.createElement("div");
    label.textContent = data.path;
    box.append(image, label);
    document.getElementById("galleryPreviews").appendChild(box);
  }

  async function upload(kind, files) {
    if (kind === "gallery" && gallery.length + files.length > 20) throw new Error("画廊最多支持 20 张图片");
    const id = form.elements.namedItem("id");
    for (const file of files) {
      const body = new FormData();
      body.append("file", file);
      body.append("product_id", id.value);
      const data = await ui.request(catalog + "/upload-" + kind, {method: "POST", body, timeout: 120000});
      if (!data.product_id || !data.path || !data.preview || (id.value && id.value !== data.product_id)) {
        throw new Error("素材与当前产品不一致，请重试");
      }
      id.value = data.product_id;
      preview(kind, data);
    }
    message("上传成功，请保存产品");
  }

  clear.onclick = () => showVideo("", "");
  for (const input of inputs) {
    input.onchange = () => {
      const files = Array.from(input.files);
      input.value = "";
      if (files.length) perform("正在上传…", () => upload(input.id.replace("Input", ""), files));
    };
  }
})();
