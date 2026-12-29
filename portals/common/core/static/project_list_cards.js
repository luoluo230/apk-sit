(() => {
  "use strict";
  const states = {
    draft: ["开发中", "dev"], building: ["打包中", "info"], build_failed: ["打包失败", "danger"],
    artifacts_ready: ["验收中", "info"], awaiting_approval: ["待审批", "warning"],
    prechecking: ["预检中", "info"], precheck_failed: ["预检失败", "danger"],
    ready: ["待上线", "warning"], approved: ["待上线", "warning"],
    publishing: ["发布中", "info"], publish_failed: ["发布失败", "danger"],
    verifying: ["验证中", "info"], verify_failed: ["验证失败", "danger"],
    published: ["已发布", "success"], verified: ["已验证", "success"],
    rolled_back: ["已回滚", "warning"], cancelled: ["已取消", "muted"],
  };

  function prepare(p, index) {
    const release = p.latest_release;
    const status = p.status === "archived" ? ["已归档", "muted"]
      : p.production_live ? ["已上线", "success"]
      : states[release?.status] || (release ? [release.status_label, "muted"] : states.draft);
    return {...p, label: status[0], tone: status[1], art: index % 6,
      url: `/admin/projects/${encodeURIComponent(p.id)}`, owner: p.owner || p.created_by || "—",
      version: p.latest_version || "—", platform: p.platforms.join(" · ") || "—"};
  }

  function timeLabel(raw) {
    const date = new Date(raw);
    if (!Number.isFinite(date.valueOf())) return "暂无更新时间";
    const today = new Date();
    const day = date.toDateString() === today.toDateString() ? "今天"
      : date.toDateString() === new Date(today.setDate(today.getDate() - 1)).toDateString() ? "昨天" : "";
    const clock = date.toTimeString().slice(0, 5);
    return `${day ? `${day} ${clock}` : `${date.getMonth() + 1} 月 ${date.getDate()} 日`} 更新`;
  }

  function element(tag, text, cls) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text != null) node.textContent = text;
    return node;
  }

  function image(p) {
    const img = element("img");
    const fallback = `/static/project_list_${p.art}.webp`;
    img.alt = "";
    img.src = p.icon || fallback;
    if (p.icon) img.onerror = () => { img.onerror = null; img.src = fallback; };
    return img;
  }

  function more(p) {
    const button = element("button", "", "pl-more");
    button.dataset.cardMenu = p.id;
    button.setAttribute("aria-label", `更多：${p.name}`);
    button.setAttribute("aria-expanded", "false");
    button.innerHTML = '<img src="/static/project_ui/svg/action_more.svg" alt="">';
    return button;
  }

  function badge(p) {
    return element("span", p.label, `pl-badge pl-${p.tone}`);
  }

  function card(p, owners) {
    const node = element("article", null, "pl-card");
    node.dataset.projectId = p.id;
    const cover = element("div", null, "pl-cover");
    cover.append(image(p));
    const title = element("a", p.name || p.id);
    title.href = p.url;
    title.title = p.name;
    const heading = element("h2");
    heading.append(title, badge(p));
    const details = element("div", null, "pl-details");
    const facts = element("div", null, "pl-facts");
    for (const [label, value] of [["最新版本", p.version], ["平台", p.platform]]) {
      const field = element("div", label);
      field.title = value;
      field.append(element("strong", value));
      facts.append(field);
    }
    const foot = element("footer");
    const avatar = element("b", Array.from(p.owner)[0], "pl-" + owners.get(p.owner));
    foot.append(avatar, element("span", p.owner), element("time", timeLabel(p.updated_at)));
    details.append(heading, element("p", p.id), facts, foot);
    node.append(cover, details, more(p));
    return node;
  }

  function tableRow(p) {
    const row = element("tr");
    const title = element("a", p.name);
    title.href = p.url;
    for (const val of [image(p), p.id, title, badge(p), p.owner, p.platform, p.version,
      p.env_health_pct == null ? "—" : `${p.env_health_pct}%`, p.prod_version || "—",
      p.pending_approval, p.blocker_count, p.task_count, more(p)]) {
      const td = row.insertCell();
      td.append(val);
    }
    return row;
  }

  function menu(p, target, actions) {
    target.replaceChildren();
    function link(label, href) {
      const a = element("a", label);
      a.href = href;
      target.append(a);
    }
    function button(label, callback, cls) {
      const b = element("button", label, cls);
      b.onclick = () => { actions.close(); callback(p.id); };
      target.append(b);
    }
    link("进入项目", p.url);
    if (p.status !== "archived") {
      link("版本与管线", `${p.url}/versions`);
      link("环境健康", `${p.url}/overview?tab=environments`);
      link("待审批", `/admin/approval?project_id=${encodeURIComponent(p.id)}`);
      link("阻塞项", `${p.url}/overview?tab=channels`);
      if (p.server_mode === "casual_baas") {
        const service = p.baas_service_id ? `/${encodeURIComponent(p.baas_service_id)}` : "";
        link("休闲服务", `${p.url}/casual-services${service}`);
      }
    }
    button(PmUserFavorites.isProjectFavorite(p.id) ? "取消收藏" : "收藏项目", actions.favorite);
    if (p.can_edit) {
      button("编辑项目", actions.editProject);
      button(p.status === "archived" ? "取消归档" : "归档项目", id => actions.archiveProject(id, p.status !== "archived"));
      button("删除项目", actions.deleteProject, "pl-delete");
    }
  }
  window.ProjectListCards = {prepare, card, tableRow, menu};
})();
