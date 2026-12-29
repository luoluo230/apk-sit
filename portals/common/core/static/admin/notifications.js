(() => {
  const root = document.querySelector(".notice-page");
  const message = document.getElementById("noticeError");
  const actions = [...root.querySelectorAll("[data-notice],#markAllNotices")];
  let saving = false;
  async function readNotice(event) {
    if (saving) return;
    const button = event.currentTarget;
    const id = button.dataset.notice;
    const path = id ? encodeURIComponent(id) + "/read" : "read-all";
    saving = true;
    actions.forEach(item => { item.disabled = true; });
    message.textContent = "";
    try {
      const response = await PortalUI.request("/admin/notifications/" + path, {method: "POST"});
      if (!response.success) throw new Error();
      location.reload();
    } catch {
      message.textContent = "标记失败，请重试";
      actions.forEach(item => { item.disabled = false; });
      saving = false;
      button.focus();
      message.scrollIntoView({block: "nearest"});
    }
  }
  actions.forEach(item => item.addEventListener("click", readNotice));
})();
