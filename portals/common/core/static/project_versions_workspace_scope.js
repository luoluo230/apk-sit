(() => {
  "use strict";
  const vw = window.VersionWorkspace;
  const {root, project, admin, api, state, el, dialog, get, query, segment, sameScope, versionIdsMatch} = vw;
  const env = el("#versionEnv"), channel = el("#versionChannel"), platform = el("#versionPlatform");
  const params = new URLSearchParams(location.search);
  const initial = {
    env_key: root.dataset.envKey, channel_id: root.dataset.channelFilter, platform: root.dataset.platformFilter,
    version_name: params.get("version_name"), version_code: params.get("version_code"),
    version_id: params.get("vc_drawer") || params.get("download_vc") || params.get("version_id"),
    action: params.get("action"), drawer: params.has("vc_drawer"), download: params.has("download_vc"),
    hint: params.get("hint"), error: params.get("error"),
  };
  const skeleton = el("#versionGroups").innerHTML;
  const placeholders = el("#vwBuilds").innerHTML;
  const create = el("#btnCreateVersionGroup");

  function reset() {
    state.controller?.abort();
    state.controller = new AbortController();
    state.ready = false;
    state.current = null;
    state.rows = state.groups = state.builds = state.orders = [];
    root.inert = false;
    dialog.close();
    window.ArtifactDownload?.close();
    el("#versionGroups").innerHTML = skeleton;
    el("#versionGroups").setAttribute("aria-busy", "true");
    el("#vwBuilds").innerHTML = placeholders;
    el("#versionBuildHistoryLink").hidden = true;
    el("#versionBuildHistoryLink").removeAttribute("href");
    if (create) {
      create.disabled = true;
      create.title = "正在加载当前交付线";
    }
    return state.controller.signal;
  }

  function options(select, items, requested) {
    select.replaceChildren(...items.map(([key, label]) => new Option(label || key, key)));
    if (!items.length) select.add(new Option("暂无可选项", ""));
    if (requested && select.querySelector("option")) select.value = requested;
    select.disabled = !items.length;
  }

  function populate(context, target, versions) {
    if (context.env_key !== target.env_key || context.project_id !== project) throw new Error("交付环境不匹配，请刷新核实");
    if (target.version_id?.includes("::") && !target.version_id.startsWith(project + "::")) {
      throw new Error("该版本不属于当前项目，请重新选择版本");
    }
    const selected = target.version_id && versions.find(row => versionIdsMatch(row.id, target.version_id));
    const v = selected || versions.find(row => vw.normalizedEnv(row) === target.env_key &&
      (!target.channel_id || row.channel_id === target.channel_id) && (!target.platform || row.platform === target.platform) &&
      (!target.version_name || row.version_name === target.version_name) &&
      (!target.version_code || String(row.version_code) === target.version_code) && row.active_bundle_id);
    options(env, context.environments.map(item => [item.env_key, item.label]), target.env_key);
    options(channel, context.channels.map(({channel_id: id, channel_name: name}) =>
      [id, name && name !== id ? `${name} · ${id}` : id]), target.channel_id || v?.channel_id);
    options(platform, context.platforms.map(item => [item.value, item.label]), target.platform || v?.platform);
    if (!env.value || !channel.value || !platform.value) {
      throw new Error(context.channels.length && context.platforms.length
        ? "指定交付线不可用，请重新选择环境、渠道和平台" : "当前环境没有交付线，请先在项目总览配置渠道和平台");
    }
    state.scope = {env_key: env.value, channel_id: channel.value, platform: platform.value};
    state.caption = [env, channel, platform].map(select => select.selectedOptions[0].text).join(" · ");
    state.rows = versions.filter(row => sameScope(row, state.scope));
    root.dataset.channelFilter = channel.value;
    root.dataset.platformFilter = platform.value;
  }

  function syncUrl(selection = {}) {
    const url = new URL(location.href);
    for (const key of ["action", "hint", "error", "download_vc", "vc_drawer", "version_id", "version_name",
      "version_code", "build_number", "release_order_id", "channel_id", "platform"]) url.searchParams.delete(key);
    for (const [key, value] of Object.entries({...state.scope, ...selection})) {
      if (value) url.searchParams.set(key, value);
    }
    history.replaceState({}, "", url);
  }

  async function load(selection = {}) {
    if (state.writing) return;
    const target = {...state.scope, version_name: state.current?.group.version_name, version_id: state.current?.row?.id, ...selection};
    const signal = reset();
    try {
      const [context, versions] = await Promise.all([
        get(`${api}/context-options?${query({env_key: target.env_key})}`), get(`${admin}/versions/list`),
      ]);
      if (signal.aborted) return;
      populate(context.data, target, versions.versions);
      const qs = query(state.scope);
      const [groups, orders, history] = await Promise.all([
        get(`${admin}/version-groups?${qs}`), get(`${api}/release-orders?${qs}`),
        get(`/api/build/history-by-project?${query({project_id: project})}`),
      ]);
      if (signal.aborted) return;
      state.groups = groups.version_groups.filter(g =>
        g.env_key === state.scope.env_key && g.platform === state.scope.platform);
      state.orders = orders.data.filter(order => sameScope(order, state.scope));
      state.builds = vw.records(history.groups);
      const row = state.rows.find(item => target.version_id ? versionIdsMatch(item.id, target.version_id)
        : target.version_code && String(item.version_code) === String(target.version_code) &&
          (!target.version_name || item.version_name === target.version_name));
      const name = row?.version_name || target.version_name;
      const group = name ? state.groups.find(item => item.version_name === name)
        : state.groups.find(item => item.recommended) || state.groups[0];
      if ((target.version_id || target.version_code) && !row) throw new Error("该版本不属于当前交付线，请重新选择版本");
      if (name && !group) throw new Error("当前交付线没有指定的版本组，请重新选择版本");
      if (group) {
        const current = await vw.resolve(group, row, signal);
        if (signal.aborted) return;
        state.current = current;
      }
      syncUrl({version_name: group?.version_name, version_id: row?.id});
      state.ready = true;
      if (create) { create.disabled = false; create.removeAttribute("title"); }
      vw.render();
      vw.deepLink(target);
    } catch (error) {
      if (signal.aborted) return;
      state.ready = false;
      vw.empty(vw.errorText(error), () => load(target), () =>
        load({env_key: target.env_key, channel_id: "", platform: "", version_id: "", version_name: "", version_code: ""}));
    }
  }

  function change(channelId, platformId) {
    if (state.writing) return;
    state.scope = {env_key: env.value, channel_id: channelId, platform: platformId};
    syncUrl();
    load({version_id: "", version_name: ""});
  }

  function bindScope() {
    const projectSelect = el("#vwProject");
    projectSelect.options[0].text = document.querySelector("[data-context-trigger] span")?.textContent || project;
    get("/api/projects/context-catalog").then(({data}) => {
      if (data.some(row => row.project_id === project)) {
        options(projectSelect, data.map(row => [row.project_id, row.project_name]), project);
      }
    }).catch(error => vw.report(error));
    projectSelect.onchange = async () => {
      const next = segment(projectSelect.value);
      projectSelect.disabled = true;
      try {
        const {data} = await get(`/api/projects/${next}/context-options`);
        const supported = data.environments.map(item => item.env_key);
        const key = supported.includes(env.value) ? env.value : supported[0];
        if (!key) throw new Error("目标项目没有可用环境");
        reset();
        location.assign(`/admin/projects/${next}/versions?${query({env_key: key})}`);
      } catch (error) {
        projectSelect.value = project;
        projectSelect.disabled = false;
        if (error.name !== "AbortError") vw.report(error);
      }
    };
    env.onchange = () => {
      reset();
      channel.disabled = platform.disabled = true;
      location.assign(`${admin}/versions?${query({env_key: env.value})}`);
    };
    channel.onchange = platform.onchange = () => change(channel.value, platform.value);
    root.addEventListener("vw-select-line", event => change(event.detail.channel_id, event.detail.platform));
    window.addEventListener("pageshow", event => { if (event.persisted) location.reload(); });
    load(initial);
  }

  Object.assign(vw, {load, bindScope, change});
})();
