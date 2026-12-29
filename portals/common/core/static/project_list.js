(() => {
  "use strict";
  const el = id => document.getElementById(id);
  const escapeHtml = text => String(text ?? "").replaceAll("&", "&amp;").replaceAll("<", "&lt;")
    .replaceAll('"', "&quot;").replaceAll("'", "&#39;");
  const {channels: ALL_CHANNELS} = JSON.parse(el("p01InitData").textContent);
  const cards = window.ProjectListCards;
  const list = ProjectListView(el, cards);
  const ctx = {el, escapeHtml, ALL_CHANNELS, getState: () => list.state, loadProjects: list.loadProjects,
    getParticipants: () => participants};
  const forms = ProjectListForms.create(ctx);
  const participants = ProjectListParticipants.create({...ctx, ...forms});
  const edit = ProjectListEdit.create({...ctx, ...forms});
  const channels = ProjectListChannels.create(ctx);
  const menu = el("p01CardMenu"), create = el("p01Actions"), trigger = el("p01New");
  const favorites = window.PmUserFavorites;
  let anchor;

  function close(restore = true) {
    create.hidden = menu.hidden = true;
    anchor?.setAttribute("aria-expanded", "false");
    if (restore) anchor?.focus({preventScroll: true});
    anchor = null;
  }

  function open(button, panel) {
    const repeat = anchor === button;
    close(false);
    if (repeat) return;
    anchor = button;
    button.setAttribute("aria-expanded", "true");
    panel.hidden = false;
    if (panel === menu) {
      const r = button.getBoundingClientRect();
      panel.style.top = `${Math.max(8, Math.min(innerHeight - panel.offsetHeight - 8, r.bottom + 4))}px`;
      panel.style.left = `${Math.max(8, r.right - panel.offsetWidth)}px`;
    }
    panel.firstElementChild.focus({preventScroll: true});
  }

  function syncFavorite() {
    el("p01Favorite").textContent = favorites.isPageFavorite("global", "projects") ? "取消页面收藏" : "收藏页面";
  }
  trigger.onclick = () => { syncFavorite(); open(trigger, create); };
  create.addEventListener("click", e => { if (e.target.closest("button,a")) close(); }, true);
  document.addEventListener("click", e => {
    const button = e.target.closest("[data-card-menu]");
    if (button) {
      const p = list.state.projects.find(row => row.id === button.dataset.cardMenu);
      cards.menu(p, menu, {...edit, close, favorite: async id => {
        try {
          const on = await favorites.toggleProjectFavorite(id);
          PortalUI.notify(on ? "已收藏项目" : "已取消收藏");
        } catch {
          PortalUI.notify("未能确认项目收藏，请刷新后重试", "error");
        }
      }});
      open(button, menu);
    } else if (!e.target.closest(".pl-menu,#p01New")) close(false);
    participants.handleClick(e);
    channels.handleClick(e);
  });
  document.addEventListener("keydown", e => { if (e.key === "Escape" && anchor) close(); });
  document.addEventListener("scroll", e => { if (!menu.hidden && !menu.contains(e.target)) close(false); }, true);
  el("p01Favorite").onclick = async () => {
    try {
      const on = await favorites.togglePageFavorite("global", "projects");
      PortalUI.notify(on ? "已收藏页面" : "已取消页面收藏");
    } catch {
      PortalUI.notify("未能确认页面收藏，请刷新后重试", "error");
    }
  };
  el("p01Channels").onclick = () => { forms.openModal("channelManageModal"); channels.load(); };
  el("p01CreateBtn").onclick = forms.openCreateModal;
  el("p01QuickCreate").onclick = () => {
    if (!list.state.projects.some(p => p.is_template)) return PortalUI.notify("暂无可用模板，请选择普通创建。", "warning");
    forms.openCreateFromTemplate();
  };
  el("btnGenerateCredentials").onclick = forms.generateProjectCredentials;
  el("addProjectBtn").onclick = forms.addProject;
  el("btnSaveEditProject").onclick = edit.saveEditProject;
  el("editProjectValidateGitBtn").onclick = () => forms.validateProjectGit("editProject", "editProjectGitValidateResult");
  for (const prefix of ["newProject", "editProject"]) {
    const input = el(prefix + "IconFile");
    input.onchange = () => forms.uploadProjectIcon(input, prefix + "Icon", prefix + "IconPreview");
  }
  document.querySelectorAll("[data-copy-input]").forEach(b => b.onclick = async () => {
    const input = el(b.dataset.copyInput);
    if (!input.value) return PortalUI.notify("暂无凭据可复制", "warning");
    try {
      await navigator.clipboard.writeText(input.value);
      PortalUI.notify("已复制");
    } catch {
      input.select();
      PortalUI.notify("请手动复制已选内容", "warning");
    }
  });
  document.querySelectorAll(".p01-server-mode-card").forEach(b => b.onclick = () => forms.selectServerMode(b.dataset.serverMode));
  ProjectListCapacity.bind();
  ProjectListCsv(el, list.loadProjects);
  forms.bindEditAdvancedDisclosure();
  forms.bindModalControls();
  participants.bind();
  channels.bind();
  document.addEventListener("pm-favorites-changed", syncFavorite);
  list.loadProjects();
})();
