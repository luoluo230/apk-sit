(() => {
  "use strict";
  const vw = window.VersionWorkspace;
  const {state,el,esc,canEdit,dialog,links} = vw;
  function matrix(host) {
    const details = el(".vw-matrix");
    details.ontoggle = async () => {
      if (!details.open) return;
      host.textContent = "加载中…";
      try {
        const {data} = await vw.get(vw.api + "/version-delivery-matrix?" + vw.query({env_key:state.scope.env_key}));
        if (!host.isConnected || data.env_key !== state.scope.env_key) return;
        host.replaceChildren();
        for (const cell of data.cells) {
          const button = document.createElement("button");
          button.type = "button";
          button.textContent = [cell.channel_name,cell.platform_label,cell.label].join(" · ");
          button.setAttribute("aria-pressed", String(cell.channel_id === state.scope.channel_id && cell.platform === state.scope.platform));
          button.onclick = () => vw.change(cell.channel_id,cell.platform);
          host.append(button);
        }
        if (!data.cells.length) host.textContent = "暂无交付线";
      } catch (error) { host.textContent = vw.errorText(error); }
    };
    if (!state.groups.length) details.open = true;
  }

  function favorite() {
    const button = el(".pm-page-star");
    const key = document.querySelector(".ops-shell-app")?.dataset.page || "versions";
    const fav = window.PmUserFavorites;
    const sync = () => {
      button.textContent = fav.isPageFavorite(vw.project, key) ? "取消收藏" : "收藏页面";
    };
    button.disabled = true;
    fav.load().then(sync).catch(error => vw.report(error)).finally(() => { button.disabled = false; });
    button.onclick = async () => {
      button.disabled = true;
      try {
        await fav.togglePageFavorite(vw.project, key);
        sync();
      } catch (error) {
        vw.report(error);
      } finally {
        button.disabled = false;
      }
    };
  }

  function exportRows(groups) {
    const rows = [["版本组","VersionCode","环境","渠道","平台","状态"]];
    for (const {group,items} of groups) {
      for (const row of items.length ? items : [{}]) {
        rows.push([group.version_name,row.version_code,state.scope.env_key,state.scope.channel_id,
          state.scope.platform,row.version_status || group.status]);
      }
    }
    const quote = value => '"' + String(value ?? "").replace(/^[=+@\-\t\r]/,"'$&").replaceAll('"','""') + '"';
    const csv = rows.map(row => row.map(quote).join(",")).join("\r\n");
    const link = document.createElement("a");
    link.href = URL.createObjectURL(new Blob(["\ufeff", csv], {type:"text/csv;charset=utf-8"}));
    link.download = vw.project + "-versions.csv";
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  }

  function manage() {
    vw.show("版本组管理", el("#vwManager").innerHTML, "", true);
    matrix(el("[data-matrix]"));
    favorite();
    let page = 1;
    const search = el("#versionSearch"), status = el("#versionStatus"), artifact = el("#versionArtifactStatus");
    const host = el("[data-groups]"), pages = el("[data-pages]");
    function filtered() {
      const query = search.value.trim().toLowerCase();
      return state.groups.map(group => {
        const name = group.version_name;
        const items = state.rows.filter(row => row.version_name === name &&
          (!status.value || row.version_status === status.value) &&
          (!artifact.value || (artifact.value === "ready") === (row.apk_status === "found")) &&
          (name + " " + row.version_code).toLowerCase().includes(query));
        return {group,items};
      }).filter(({group,items}) => items.length ||
        (!artifact.value && !status.value && group.version_name.toLowerCase().includes(query)));
    }
    function add(parent,label,action,danger=false) {
      const button = document.createElement("button");
      button.type = "button";
      button.textContent = label;
      if (danger) button.dataset.tone = "danger";
      button.onclick = () => action(button);
      parent.append(button);
    }
    function render() {
      const groups = filtered();
      host.replaceChildren();
      for (const {group,items} of groups.slice((page-1)*5,page*5)) {
        const box = document.createElement("section");
        const title = document.createElement("div");
        title.className = "vw-tools";
        const selection = {version_name:group.version_name, version_id:""};
        add(title,group.version_name,() => vw.load(selection));
        if (canEdit) {
          add(title,"编辑版本组",() => vw.groupForm(group));
          if (group.status !== "archived") add(title,"添加 VersionCode",() => vw.versionForm(group));
          add(title,"删除版本组",button => vw.removeGroup(button,group),true);
        }
        box.append(title);
        for (const row of items) {
          const line = document.createElement("div");
          line.className = "vw-tools";
          const select = {version_id:row.id, version_name:row.version_name};
          add(line, "VersionCode " + row.version_code, () => vw.load(select));
          line.insertAdjacentHTML("beforeend", '<a href="' + esc(links(group,row).config) + '">构建配置</a>');
          add(line,"详情",() => vw.load({...select,drawer:true}));
          if (canEdit && !vw.derive(group,row).readonly) add(line,"发版信息",() => vw.load({...select,action:"edit_release"}));
          box.append(line);
        }
        host.append(box);
      }
      if (!groups.length) host.textContent = "暂无匹配的版本组";
      pages.replaceChildren();
      if (page > 1) add(pages,"上一页",() => { page--; render(); });
      pages.append("第 " + page + " 页 · 共 " + groups.length + " 个版本组");
      if (page*5 < groups.length) add(pages,"下一页",() => { page++; render(); });
    }
    const first = () => { page=1; render(); };
    for (const control of [search,status,artifact]) control.oninput = first;
    el('[data-do="reset"]').onclick = () => { search.value=status.value=artifact.value=""; first(); };
    el('[data-do="refresh"]').onclick = () => vw.load({action:"manage"});
    el('[data-do="export"]').onclick = () => exportRows(filtered());
    render();
  }
  vw.manage = manage;
})();
