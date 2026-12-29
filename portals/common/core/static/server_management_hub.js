(function () {
  var root = document.querySelector('.sm-hub-page');
  if (!root) return;

  var lockedProject = root.dataset.lockedProject || '';
  var showTopology = root.dataset.showTopology === 'true';
  var showBaas = root.dataset.showBaas === 'true';
  var monitorOnly = root.dataset.monitorOnly === 'true';
  var canEditRealms = root.dataset.canEditRealms === 'true';
  var monitorRevision = 0;
  var state = {
    tab: root.dataset.defaultTab || (showTopology ? 'topology' : 'baas'),
    items: [],
    projects: [],
    editing: null,
    pollTimer: null,
    cardRevision: 0,
    runtime: null,
  };

  var envNames = { development: '开发', testing: '测试', staging: '预发', production: '生产' };
  var statusNames = {
    running: '运行中', active: '运行中', validated: '已验证', draft: '草稿',
    stopped: '已停止', archived: '已归档', disabled: '已禁用', error: '异常', failed: '失败',
  };

  function esc(v) {
    return String(v == null ? '' : v)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }

  function csrfHeaders() {
    var token = document.querySelector('meta[name="csrf-token"]');
    return token ? { 'X-CSRFToken': token.getAttribute('content') } : {};
  }

  function api(path, opts) {
    opts = opts || {};
    if (monitorOnly && lockedProject && path.includes('/baas/')) {
      var scoped = new URL(path, location.origin);
      scoped.searchParams.set('env_key', root.dataset.filterEnv);
      path = scoped.pathname + scoped.search;
    }
    return fetch(path, Object.assign({
      credentials: 'same-origin',
      headers: Object.assign({ 'Content-Type': 'application/json' }, csrfHeaders(), opts.headers || {}),
    }, opts)).then(function (r) {
      return r.json().then(function (j) {
        if (!r.ok || j.ok === false) throw new Error((j && (j.message || j.error)) || ('HTTP ' + r.status));
        return j.data;
      });
    });
  }

  function queryParams() {
    var searchEl = document.getElementById('smSearch');
    var projectEl = document.getElementById('smProject');
    var envEl = document.getElementById('smEnv');
    var statusEl = document.getElementById('smStatus');
    var q = ((searchEl && searchEl.value) || '').trim();
    var project = lockedProject || ((projectEl && projectEl.value) || '');
    var env = (envEl && envEl.value) || '';
    var status = (statusEl && statusEl.value) || '';
    var parts = ['tab=' + encodeURIComponent(state.tab)];
    if (project) parts.push('project_id=' + encodeURIComponent(project));
    if (env) parts.push('env_key=' + encodeURIComponent(env));
    if (status) parts.push('status=' + encodeURIComponent(status));
    if (q) parts.push('q=' + encodeURIComponent(q));
    return parts.join('&');
  }

  function defaultIconUrl() {
    return state.tab === 'baas'
      ? '/static/project_ui/svg/nav_project_setting.svg'
      : '/static/project_ui/svg/nav_topology.svg';
  }

  function setIconPreview(url) {
    var host = document.getElementById('smIconPreview');
    if (!host) return;
    var u = String(url || '').trim();
    if (u) host.innerHTML = '<img src="' + esc(u) + '" alt="">';
    else host.innerHTML = '<span class="p01-icon-upload__placeholder">图标</span>';
  }

  function uploadIconFile(file) {
    if (!file) return Promise.resolve();
    var fd = new FormData();
    fd.append('icon', file);
    return fetch('/admin/projects/upload-icon', {
      method: 'POST',
      body: fd,
      credentials: 'same-origin',
      headers: csrfHeaders(),
    }).then(function (r) { return r.json(); }).then(function (d) {
      if (!d.url) throw new Error(d.error || '上传失败');
      document.getElementById('smIconUrl').value = d.url;
      setIconPreview(d.url);
      return d.url;
    });
  }

  function syncDeployPackBtn() {
    var btn = document.getElementById('smDeployPackBtn');
    if (!btn) return;
    var kind = state.tab === 'baas' ? 'baas' : 'topology';
    btn.href = '/api/server-management/deploy-pack/' + kind;
    btn.setAttribute('download', kind + '-server-architecture.zip');
    btn.hidden = false;
  }

  function syncUrl() {
    var base = lockedProject
      ? '/admin/projects/' + encodeURIComponent(lockedProject) + '/server-management'
      : '/admin/server-management';
    var qs = queryParams();
    history.replaceState(null, '', base + (qs ? '?' + qs : ''));
  }

  function filtersQuery() {
    var searchEl = document.getElementById('smSearch');
    var projectEl = document.getElementById('smProject');
    var envEl = document.getElementById('smEnv');
    var statusEl = document.getElementById('smStatus');
    var q = ((searchEl && searchEl.value) || '').trim();
    var project = lockedProject || ((projectEl && projectEl.value) || '');
    var env = (envEl && envEl.value) || '';
    var status = (statusEl && statusEl.value) || '';
    var qs = new URLSearchParams();
    if (project) qs.set('project_id', project);
    if (env) qs.set('env_key', env);
    if (status) qs.set('status', status);
    if (q) qs.set('q', q);
    var s = qs.toString();
    return s ? '?' + s : '';
  }

  function loadProjects() {
    try {
      state.projects = JSON.parse(document.getElementById('smProjectsJson').textContent || '[]');
    } catch (e) {
      state.projects = [];
    }
    var sel = document.getElementById('smProject');
    var formSel = document.querySelector('#smForm select[name="project_id"]');
    [sel, formSel].forEach(function (host) {
      if (!host) return;
      var current = host.value || root.dataset.filterProject || lockedProject || '';
      host.innerHTML = host === sel ? '<option value="">全部项目</option>' : '';
      state.projects.forEach(function (p) {
        if (host === formSel && !p.can_manage) return;
        host.innerHTML += '<option value="' + esc(p.id) + '">' + esc(p.name || p.id) + '</option>';
      });
      if (current) host.value = current;
    });
    var create = document.getElementById('smCreateBtn');
    if (create) create.disabled = !state.projects.some(function (project) { return project.can_manage; });
    var envEl = document.getElementById('smEnv');
    var statusEl = document.getElementById('smStatus');
    if (envEl && root.dataset.filterEnv) envEl.value = root.dataset.filterEnv;
    if (statusEl && root.dataset.filterStatus) statusEl.value = root.dataset.filterStatus;
  }

  function endpointList() {
    return state.tab === 'baas'
      ? '/api/server-management/baas-services' + filtersQuery()
      : '/api/server-management/topologies' + filtersQuery();
  }

  function loadCards(silent) {
    var revision = ++state.cardRevision;
    if (!silent) document.getElementById('smGrid').innerHTML = '<div class="ops-workspace-empty">正在加载…</div>';
    return api(endpointList(), { method: 'GET', headers: { 'Content-Type': 'application/json' } })
      .then(function (data) {
        if (revision !== state.cardRevision) return;
        state.items = (data && data.items) || [];
        render();
        syncUrl();
      })
      .catch(function (e) {
        if (revision !== state.cardRevision) return;
        state.items = [];
        renderMeta();
        document.getElementById('smGrid').innerHTML = '<div class="ops-workspace-empty">加载失败：' + esc(e.message) + '</div>';
      });
  }

  function renderMeta() {
    var host = document.getElementById('smMeta');
    if (!host) return;
    var running = state.items.filter(function (x) {
      var st = (x.runtime && x.runtime.status) || '';
      return st === 'running' || st === 'active' || st === 'validated';
    }).length;
    host.textContent = state.items.length ? ('共 ' + state.items.length + ' · 运行 ' + running) : '暂无匹配服务器';
  }

  function renderLogs(item) {
    var logs = item.log_snippets || [];
    if (!logs.length) return '';
    var errors = logs.filter(function (lg) { return lg.level === 'error'; }).length;
    var summary = errors ? ('告警 ' + logs.length + ' · 错误 ' + errors) : ('告警 ' + logs.length);
    return '<details class="sm-hub-logs-wrap"><summary>' + esc(summary) + '</summary><ul class="sm-hub-logs">' + logs.map(function (lg) {
      var cls = lg.level === 'error' ? ' is-error' : '';
      return '<li class="' + cls + '">' + esc(lg.message || '') + '</li>';
    }).join('') + '</ul></details>';
  }

  function renderBindings(item) {
    var chips = (item.bindings || []).slice(0, 4).map(function (b) {
      var parts = [];
      if (b.env_key) parts.push(envNames[b.env_key] || b.env_key);
      if (b.platform) parts.push(b.platform);
      if (b.channel_name) parts.push(b.channel_name);
      return '<span class="sm-hub-chip">' + esc(parts.join(' / ') || b.level_label || '-') + '</span>';
    }).join('');
    return chips || '<span class="sm-hub-chip">未绑定</span>';
  }

  function renderStats(item) {
    if (item.kind === 'topology') {
      return '<div class="sm-hub-runtime"><div><dt>节点</dt><dd>' + esc((item.stats && item.stats.node_count) || 0) + '</dd></div>'
        + '<div><dt>连线</dt><dd>' + esc((item.stats && item.stats.edge_count) || 0) + '</dd></div></div>';
    }
    return '<div class="sm-hub-runtime"><div><dt>配置版本</dt><dd>v' + esc((item.stats && item.stats.config_version) || 0) + '</dd></div>'
      + '<div><dt>玩家</dt><dd>' + esc((item.stats && item.stats.player_count) || 0) + '</dd></div></div>';
  }

  function renderActions(item) {
    var btns = [];
    if (item.kind === 'topology') {
      btns.push('<a class="pm-btn pm-btn--primary pm-btn--compact" href="' + esc(item.actions.canvas_url) + '">打开画布</a>');
      btns.push('<a class="pm-btn pm-btn--compact" href="' + esc(item.actions.binding_url) + '">绑定</a>');
    } else {
      btns.push('<a class="pm-btn pm-btn--primary pm-btn--compact" href="' + esc(item.actions.config_url) + '">打开配置</a>');
      btns.push('<a class="pm-btn pm-btn--compact" href="' + esc(item.actions.gm_url) + '">GM</a>');
    }
    btns.push('<button type="button" class="pm-btn pm-btn--compact" data-edit="' + esc(item.id) + '">编辑</button>');
    btns.push('<button type="button" class="pm-btn pm-btn--compact sm-btn-warn" data-toggle="' + esc(item.id) + '">' + (item.disabled ? '启用' : '禁用') + '</button>');
    btns.push('<button type="button" class="pm-btn pm-btn--compact pm-btn--danger" data-delete="' + esc(item.id) + '">删除</button>');
    return '<div class="sm-hub-card-actions">' + btns.join('') + '</div>';
  }

  function renderCard(item) {
    var cls = item.card_class || 'neutral';
    var badge = item.badge_class || 'neutral';
    var st = (item.runtime && item.runtime.status) || 'unknown';
    var proj = item.project || {};
    return '<article class="env-line-card sm-hub-card ' + cls + '" data-id="' + esc(item.id) + '">'
      + '<div class="env-line-card-head"><span class="env-line-platform-icon"><img src="' + esc(item.icon_url) + '" alt=""></span>'
      + '<div class="env-line-card-title"><span class="env-line-platform">' + esc(item.name || item.id) + '</span>'
      + '<span class="env-line-badge ' + badge + '">' + esc(item.status_label || statusNames[st] || st) + '</span></div></div>'
      + '<p class="sm-hub-card-id" title="' + esc(item.id) + '">ID: ' + esc(item.id) + '</p>'
      + '<p class="sm-hub-card-desc">' + esc(item.description || '暂无描述') + '</p>'
      + '<div class="sm-hub-project-row"><img src="' + esc(proj.icon_url) + '" alt=""><span>' + esc(proj.name || proj.id || '-') + '</span></div>'
      + '<div class="sm-hub-chips">' + renderBindings(item) + '</div>'
      + '<div class="sm-hub-runtime"><div><dt>运行状态</dt><dd>' + esc(item.status_label || statusNames[st] || st)
      + ((item.runtime && item.runtime.has_error) ? ' ⚠' : '') + '</dd></div>'
      + '<div><dt>持续时长</dt><dd>' + esc((item.runtime && item.runtime.uptime_label) || '-') + '</dd></div></div>'
      + renderStats(item)
      + renderLogs(item)
      + renderActions(item)
      + '</article>';
  }

  function render() {
    renderMeta();
    var host = document.getElementById('smGrid');
    host.innerHTML = state.items.length ? state.items.map(renderCard).join('') : '<div class="ops-workspace-empty">无匹配服务器</div>';
    state.items.forEach(function (item, index) {
      if (state.projects.some(p => p.id === item.project.id && p.can_manage)) return;
      host.children[index].querySelectorAll('button[data-edit], button[data-toggle], button[data-delete]')
        .forEach(button => { button.disabled = true; button.title = '当前项目仅可查看'; });
    });
    host.querySelectorAll('[data-edit]').forEach(function (btn) {
      btn.addEventListener('click', function () { openEdit(btn.getAttribute('data-edit')); });
    });
    host.querySelectorAll('[data-toggle]').forEach(function (btn) {
      btn.addEventListener('click', function () { toggleDisabled(btn.getAttribute('data-toggle')); });
    });
    host.querySelectorAll('[data-delete]').forEach(function (btn) {
      btn.addEventListener('click', function () { removeItem(btn.getAttribute('data-delete')); });
    });
  }

  function setTab(tab) {
    if (tab === 'topology' && !showTopology) tab = 'baas';
    if (tab === 'baas' && !showBaas) tab = 'topology';
    state.tab = tab;
    document.querySelectorAll('.sm-hub-tab').forEach(function (el) {
      el.classList.toggle('is-active', el.getAttribute('data-tab') === tab);
    });
    loadCards();
    syncDeployPackBtn();
  }

  function openDialog(mode, item) {
    var dlg = document.getElementById('smDialog');
    var form = document.getElementById('smForm');
    var isEdit = mode === 'edit';
    form.mode.value = mode;
    form.kind.value = state.tab;
    document.getElementById('smDialogTitle').textContent = mode === 'create' ? ('新建' + (state.tab === 'baas' ? '轻度服务器' : '拓扑')) : '编辑';
    form.name.value = item ? item.name : '';
    form.resource_id.value = item ? item.id : '';
    form.resource_id.readOnly = isEdit;
    form.resource_id.disabled = isEdit;
    form.name.readOnly = isEdit;
    form.name.disabled = isEdit;
    form.description.value = item ? (item.description || '') : '';
    var iconUrl = item ? (item.icon_url || '') : defaultIconUrl();
    document.getElementById('smIconUrl').value = iconUrl;
    setIconPreview(iconUrl);
    var iconFile = document.getElementById('smIconFile');
    if (iconFile) iconFile.value = '';
    form.env_key.value = item ? item.env_key : document.getElementById('smEnv').value || 'development';
    form.env_key.disabled = isEdit;
    if (lockedProject) form.project_id.value = lockedProject;
    else form.project_id.value = item ? ((item.project && item.project.id) || '') : (document.getElementById('smProject').value || '');
    form.project_id.disabled = isEdit || !!lockedProject;
    document.querySelector('.sm-project-field').style.display = lockedProject ? 'none' : '';
    document.getElementById('smDialogFeedback').textContent = '';
    state.editing = item || null;
    dlg.hidden = false;
  }

  function closeDialog() {
    document.getElementById('smDialog').hidden = true;
    state.editing = null;
  }

  function detailPath(id) {
    const item = state.editing?.id === id ? state.editing : state.items.find(row => row.id === id);
    if (!item) throw new Error('该拓扑已失效，请重新选择');
    const scope = '?' + new URLSearchParams({project_id: item.project.id, env_key: item.env_key});
    return state.tab === 'baas'
      ? '/api/server-management/baas-services/' + encodeURIComponent(id)
      : '/api/server-management/topologies/' + encodeURIComponent(id) + scope;
  }

  function openEdit(id) {
    var item = state.items.find(function (x) { return x.id === id; });
    if (!item) return;
    openDialog('edit', item);
  }

  function toggleDisabled(id) {
    var item = state.items.find(function (x) { return x.id === id; });
    if (!item) return;
    var next = !item.disabled;
    api(detailPath(id), { method: 'PATCH', body: JSON.stringify({ disabled: next }) })
      .then(function () { loadCards(true); })
      .catch(function (e) { alert(e.message); });
  }

  function removeItem(id) {
    if (!confirm('确认删除？此操作不可撤销。')) return;
    api(detailPath(id), { method: 'DELETE' })
      .then(function () { loadCards(); })
      .catch(function (e) { alert(e.message); });
  }

  function submitForm(ev) {
    ev.preventDefault();
    var form = ev.target;
    const submit = form.querySelector('[type="submit"]');
    if (submit.disabled) return;
    var fb = document.getElementById('smDialogFeedback');
    var payload = {
      description: form.description.value.trim(),
      icon_url: (document.getElementById('smIconUrl').value || defaultIconUrl()).trim(),
      env_key: form.env_key.value,
      project_id: lockedProject || form.project_id.value,
    };
    var mode = form.mode.value;
    var path = mode === 'create'
      ? (state.tab === 'baas' ? '/api/server-management/baas-services' : '/api/server-management/topologies')
      : detailPath(form.resource_id.value.trim());
    if (mode === 'create') {
      payload.name = form.name.value.trim();
      if (state.tab === 'baas') payload.service_id = form.resource_id.value.trim();
      else payload.topology_id = form.resource_id.value.trim();
    }
    submit.disabled = true;
    api(path, { method: mode === 'create' ? 'POST' : 'PATCH', body: JSON.stringify(payload) })
      .then(function (data) {
        if (data && data.api_secret) {
          fb.textContent = '已创建。API Secret（仅显示一次）：' + data.api_secret;
          loadCards();
          return;
        }
        if (mode === 'create') {
          document.getElementById('smEnv').value = payload.env_key;
          document.getElementById('smProject').value = payload.project_id;
          document.getElementById('smSearch').value = '';
          document.getElementById('smStatus').value = '';
        }
        closeDialog();
        loadCards();
      })
      .catch(function (e) { fb.textContent = e.message; })
      .finally(function () { submit.disabled = false; });
  }

  function bindEvents() {
    document.querySelectorAll('.sm-hub-tab').forEach(function (btn) {
      btn.addEventListener('click', function () { setTab(btn.getAttribute('data-tab')); });
    });
    ['smSearch', 'smProject', 'smEnv', 'smStatus'].forEach(function (id) {
      var el = document.getElementById(id);
      if (!el) return;
      el.addEventListener('change', function () { loadCards(); });
      if (id === 'smSearch') el.addEventListener('input', debounce(function () { loadCards(); }, 300));
    });
    var refresh = document.getElementById('smRefresh');
    if (refresh) refresh.addEventListener('click', function () { loadCards(); });
    var createBtn = document.getElementById('smCreateBtn');
    if (createBtn) createBtn.addEventListener('click', function () { openDialog('create', null); });
    var form = document.getElementById('smForm');
    if (form) form.addEventListener('submit', submitForm);
    var dialogClose = document.getElementById('smDialogClose');
    if (dialogClose) dialogClose.addEventListener('click', closeDialog);
    var dialogCancel = document.getElementById('smDialogCancel');
    if (dialogCancel) dialogCancel.addEventListener('click', closeDialog);
    var iconFile = document.getElementById('smIconFile');
    if (iconFile) {
      iconFile.addEventListener('change', function () {
        if (!iconFile.files || !iconFile.files[0]) return;
        var fb = document.getElementById('smDialogFeedback');
        uploadIconFile(iconFile.files[0]).catch(function (e) {
          if (fb) fb.textContent = e.message;
        });
      });
    }
  }

  function debounce(fn, ms) {
    var t;
    return function () {
      clearTimeout(t);
      var args = arguments;
      var self = this;
      t = setTimeout(function () { fn.apply(self, args); }, ms);
    };
  }

  function startPoll() {
    if (state.pollTimer) clearInterval(state.pollTimer);
    state.pollTimer = setInterval(function () {
      if (!document.hidden && document.getElementById("smDialog").hidden) loadCards(true);
    }, 25000);
  }

  var qualifyPanel = window.ServerManagementQualify
    ? window.ServerManagementQualify.create({
        api: api,
        getRuntime: function () { return state.runtime; },
        getProjectId: function () { return lockedProject; }
      })
    : null;

  function renderQualify(data) {
    if (qualifyPanel) qualifyPanel.renderQualify(data);
  }

  function kpiTone(ok, warn) {
    if (warn) return 'is-warn';
    if (ok === true) return 'is-ok';
    if (ok === false) return 'is-bad';
    return '';
  }

  function renderBaasMonitorBody(data) {
    var body = document.getElementById('smBaasMonitorBody');
    if (!body) return;
    var healthOk = !!(data.health && data.health.ok);
    var readyOk = !!(data.ready && data.ready.ok);
    var dbOk = !!(data.database && data.database.ok);
    var redisConfigured = !!(data.redis && data.redis.configured);
    var redisOk = !!(data.redis_ping && data.redis_ping.ok);
    var redisLabel = redisOk ? 'OK' : (redisConfigured ? '不通' : '未配置');
    var listen = ((data.listen && data.listen.host) || '—') + ':' + ((data.listen && data.listen.port) || '—');
    var qualifyZh = (data.qualify && data.qualify.badge_zh) || '未测';
    body.innerHTML =
      '<div class="sm-kpi-grid">' +
      '<div class="sm-kpi"><div class="lab">模式</div><div class="val">' + esc(data.server_mode || '—') + '</div></div>' +
      '<div class="sm-kpi"><div class="lab">规模档</div><div class="val">' + esc(data.capacity_tier || '—') + '</div></div>' +
      '<div class="sm-kpi"><div class="lab">监听</div><div class="val">' + esc(listen) + '</div></div>' +
      '<div class="sm-kpi"><div class="lab">Workers</div><div class="val">' + esc(data.workers_env || '1') + '</div></div>' +
      '<div class="sm-kpi ' + kpiTone(healthOk) + '"><div class="lab">Health</div><div class="val">' + (healthOk ? 'OK' : 'FAIL') + '</div></div>' +
      '<div class="sm-kpi ' + kpiTone(readyOk) + '"><div class="lab">Ready</div><div class="val">' + (readyOk ? 'OK' : 'FAIL') + '</div></div>' +
      '<div class="sm-kpi ' + kpiTone(dbOk) + '"><div class="lab">数据库</div><div class="val">' + (dbOk ? 'OK' : 'FAIL') + '</div></div>' +
      '<div class="sm-kpi ' + (redisConfigured ? kpiTone(redisOk, !redisOk) : '') + '"><div class="lab">Redis</div><div class="val">' + esc(redisLabel) + '</div></div>' +
      '</div>' +
      '<div class="sm-meta-row">' +
      '<span class="sm-pill sm-pill--neutral">Service ' + esc(data.service_id || '—') + '</span>' +
      '<span class="sm-pill">' + esc(qualifyZh) + '</span>' +
      '<span class="sm-pill sm-pill--neutral">更新 ' + esc(data.at || '—') + '</span>' +
      '</div>';
  }

  function realmBasePath() {
    if (!state.runtime || !state.runtime.service_id) return '';
    return '/api/projects/' + encodeURIComponent(lockedProject) +
      '/baas/services/' + encodeURIComponent(state.runtime.service_id) + '/realms';
  }

  function runtimeListenText() {
    var listen = state.runtime && state.runtime.listen;
    if (!listen) return '';
    if (typeof listen === 'string') return listen;
    var h = listen.host || '';
    var p = listen.port;
    if (h || p != null) return String(h || '') + ':' + String(p == null ? '' : p);
    return '';
  }

  function entryLabel(r) {
    var host = String((r && r.entry_host) || '').trim();
    var port = Number((r && r.entry_port) || 0);
    if (host && port > 0) return host + ':' + port;
    if (host) return host;
    if (port > 0) return ':' + port;
    var listen = runtimeListenText();
    return listen ? ('默认 ' + listen) : '默认服务监听';
  }

  function closeRealmDialog() {
    var dlg = document.getElementById('smRealmDialog');
    if (dlg) dlg.hidden = true;
  }

  function openRealmDialog(mode, realm) {
    var dlg = document.getElementById('smRealmDialog');
    var form = document.getElementById('smRealmForm');
    var title = document.getElementById('smRealmDialogTitle');
    var fb = document.getElementById('smRealmDialogFeedback');
    if (!dlg || !form || !canEditRealms || !state.runtime) return;
    form.dataset.serviceId = state.runtime.service_id;
    form.mode.value = mode === 'create' ? 'create' : 'edit';
    form.realm_id.value = (realm && realm.realm_id) || '';
    form.name.value = (realm && realm.name) || (mode === 'create' ? '新区' : '');
    form.status.value = (realm && realm.status) || 'new';
    form.entry_host.value = (realm && realm.entry_host) || '';
    form.entry_port.value = (realm && realm.entry_port) ? String(realm.entry_port) : '';
    form.max_registrations.value = (realm && realm.max_registrations != null) ? String(realm.max_registrations) : '0';
    form.max_online.value = (realm && realm.max_online != null) ? String(realm.max_online) : '0';
    form.remark.value = (realm && realm.remark) || '';
    if (title) title.textContent = mode === 'create' ? '新开区' : '编辑区服';
    if (fb) fb.textContent = '';
    dlg.hidden = false;
    try { form.name.focus(); } catch (e) {}
  }

  function bindRealmDialog() {
    var form = document.getElementById('smRealmForm');
    var closeBtn = document.getElementById('smRealmDialogClose');
    var cancelBtn = document.getElementById('smRealmDialogCancel');
    if (closeBtn) closeBtn.onclick = closeRealmDialog;
    if (cancelBtn) cancelBtn.onclick = closeRealmDialog;
    if (!form || form.dataset.bound === '1') return;
    form.dataset.bound = '1';
    form.onsubmit = function (ev) {
      ev.preventDefault();
      var submit = form.querySelector('[type="submit"]');
      if (!canEditRealms || submit.disabled) return;
      var base = realmBasePath();
      if (!base || form.dataset.serviceId !== state.runtime.service_id) {
        document.getElementById('smRealmDialogFeedback').textContent = '服务已变化，请重新选择';
        return;
      }
      var fb = document.getElementById('smRealmDialogFeedback');
      var payload = {
        name: String(form.name.value || '').trim(),
        status: String(form.status.value || 'new'),
        entry_host: String(form.entry_host.value || '').trim(),
        entry_port: Number(form.entry_port.value || 0),
        max_registrations: Number(form.max_registrations.value || 0),
        max_online: Number(form.max_online.value || 0),
        remark: String(form.remark.value || '').trim(),
      };
      if (!payload.name) {
        if (fb) fb.textContent = '名称不能为空';
        return;
      }
      var mode = form.mode.value;
      var rid = String(form.realm_id.value || '').trim();
      submit.disabled = true;
      var req = mode === 'create'
        ? api(base, { method: 'POST', body: JSON.stringify(payload) })
        : api(base + '/' + encodeURIComponent(rid), { method: 'PATCH', body: JSON.stringify(payload) });
      if (fb) fb.textContent = '保存中…';
      req.then(function () {
        closeRealmDialog();
        loadBaasMonitor();
      }).catch(function (e) {
        if (fb) fb.textContent = e.message || String(e);
      }).finally(function () { submit.disabled = false; });
    };
  }

  function deleteRealm(realm) {
    var base = realmBasePath();
    if (!base || !realm || !realm.realm_id) return;
    if (!window.confirm('确认删除区服「' + (realm.name || realm.realm_id) + '」？\n有玩家绑定时需强制删除。')) return;
    var path = base + '/' + encodeURIComponent(realm.realm_id);
    api(path, { method: 'DELETE' })
      .then(function () { loadBaasMonitor(); })
      .catch(function (e) {
        var msg = e.message || String(e);
        if (msg.indexOf('玩家') >= 0) {
          if (window.confirm(msg + '\n是否强制删除并解绑玩家？')) {
            api(path + '?force=1', { method: 'DELETE' })
              .then(function () { loadBaasMonitor(); })
              .catch(function (e2) { alert(e2.message || e2); });
          }
          return;
        }
        alert(msg);
      });
  }

  function displayStatusPill(r) {
    var ds = String((r && (r.display_status || r.status)) || '—');
    var zh = String((r && r.display_status_zh) || ds);
    var cls = 'sm-pill';
    if (ds === 'open' || ds === 'new') cls += ' sm-pill--ok';
    else if (ds === 'full' || ds === 'busy' || ds === 'offline') cls += ' sm-pill--bad';
    else if (ds === 'merging') cls += ' sm-pill--warn';
    var runtimeOk = r && r.runtime && r.runtime.ok;
    var tip = runtimeOk === false ? '入口离线' : (r.reason || '');
    return '<span class="' + cls + '" title="' + esc(tip) + '">' + esc(zh) + '</span>';
  }

  function capLabel(cur, max) {
    var c = Number(cur || 0);
    var m = Number(max || 0);
    if (m > 0) return c + ' / ' + m;
    return c + ' / ∞';
  }

  function runtimeLabel(r) {
    var rt = (r && r.runtime) || {};
    if (rt.ok === true) return '<span class="sm-pill sm-pill--ok">运行中</span>';
    if (rt.ok === false) return '<span class="sm-pill sm-pill--bad" title="' + esc(rt.error || '') + '">离线</span>';
    return '<span class="sm-pill sm-pill--neutral">未探测</span>';
  }

  function renderRealmPanel(realmData) {
    var host = document.getElementById('smRealmPanel');
    if (!host) return;
    var items = (realmData && realmData.items) || [];
    state.realms = items;
    var rows = items.length
      ? items.map(function (r) {
        return '<tr data-realm-id="' + esc(r.realm_id) + '">' +
          '<td>' + esc(r.name || r.realm_id) + '</td>' +
          '<td><code class="sm-code">' + esc(r.realm_id) + '</code></td>' +
          '<td>' + displayStatusPill(r) + '</td>' +
          '<td>' + runtimeLabel(r) + '</td>' +
          '<td><code class="sm-code">' + esc(entryLabel(r)) + '</code></td>' +
          '<td>' + esc(capLabel(r.registered_count, r.max_registrations)) + '</td>' +
          '<td>' + esc(capLabel(r.online_count, r.max_online)) + '</td>' +
          '<td class="sm-realm-actions">' +
          '<button type="button" class="pm-btn pm-btn--compact sm-realm-edit">编辑</button>' +
          '<button type="button" class="pm-btn pm-btn--compact sm-realm-rename">改名</button>' +
          '<button type="button" class="pm-btn pm-btn--compact pm-btn--danger sm-realm-del">删除</button>' +
          '</td></tr>';
      }).join('')
      : '<tr><td colspan="8" class="sm-mon-empty">暂无区服</td></tr>';
    host.innerHTML =
      '<div class="sm-mon-card-head">' +
      '<div><h2 class="sm-mon-title">逻辑区服</h2>' +
      '<p class="sm-mon-sub ui-explain">可设最大注册/在线；达上限自动「已满/繁忙」，入口 /health 不通显示「离线」。客户端 POST …/realms/presence 上报在线。</p></div>' +
      '<div class="sm-mon-actions"><button type="button" class="pm-btn pm-btn--compact" id="smOpenRealm">新开区</button></div>' +
      '</div>' +
      '<table class="sm-realm-table"><thead><tr>' +
      '<th>名称</th><th>区服 ID</th><th>显示状态</th><th>运行</th><th>入口 IP:端口</th><th>注册</th><th>在线</th><th>操作</th>' +
      '</tr></thead><tbody>' + rows + '</tbody></table>';
    if (!canEditRealms) {
      host.querySelectorAll('button').forEach(function (button) { button.disabled = true; });
      return;
    }
    var btn = document.getElementById('smOpenRealm');
    if (btn) {
      btn.onclick = function () {
        var listen = state.runtime && state.runtime.listen;
        var host = '';
        var port = 0;
        if (listen && typeof listen === 'object') {
          host = String(listen.host || '');
          port = Number(listen.port || 0);
        } else if (listen) {
          var parts = String(listen).split(':');
          host = parts.length >= 2 ? parts.slice(0, -1).join(':') : parts[0];
          port = parts.length >= 2 ? Number(parts[parts.length - 1]) || 0 : 0;
        }
        openRealmDialog('create', {
          name: '新区',
          status: 'new',
          entry_host: host,
          entry_port: port,
          max_registrations: 0,
          max_online: 0,
        });
      };
    }
    host.querySelectorAll('.sm-realm-edit').forEach(function (el) {
      el.onclick = function () {
        var tr = el.closest('tr');
        var id = tr && tr.getAttribute('data-realm-id');
        var realm = (state.realms || []).find(function (x) { return String(x.realm_id) === String(id); });
        if (realm) openRealmDialog('edit', realm);
      };
    });
    host.querySelectorAll('.sm-realm-rename').forEach(function (el) {
      el.onclick = function () {
        var tr = el.closest('tr');
        var id = tr && tr.getAttribute('data-realm-id');
        var realm = (state.realms || []).find(function (x) { return String(x.realm_id) === String(id); });
        if (!realm) return;
        var name = window.prompt('修改名称', realm.name || '');
        if (name == null) return;
        name = String(name).trim();
        if (!name) return;
        api(realmBasePath() + '/' + encodeURIComponent(realm.realm_id), {
          method: 'PATCH',
          body: JSON.stringify({ name: name }),
        }).then(function () { loadBaasMonitor(); }).catch(function (e) { alert(e.message || e); });
      };
    });
    host.querySelectorAll('.sm-realm-del').forEach(function (el) {
      el.onclick = function () {
        var tr = el.closest('tr');
        var id = tr && tr.getAttribute('data-realm-id');
        var realm = (state.realms || []).find(function (x) { return String(x.realm_id) === String(id); });
        if (realm) deleteRealm(realm);
      };
    });
  }

  function secretStorageKey() {
    var sid = state.runtime && state.runtime.service_id;
    return sid ? ('baas_api_secret:' + sid) : '';
  }

  function setApiSecretValue(secret, opts) {
    opts = opts || {};
    var input = document.getElementById('smQualifyApiKey');
    if (!input) return;
    input.value = String(secret || '');
    var key = secretStorageKey();
    if (key && secret) {
      try { sessionStorage.setItem(key, String(secret)); } catch (e) {}
    }
    if (opts.showOnce) {
      var box = document.getElementById('smSecretOnce');
      if (box) {
        box.hidden = false;
        box.innerHTML =
          '<strong>新密钥（仅此一次，请立刻复制保存）：</strong> ' +
          '<code class="sm-code" id="smSecretOnceVal">' + esc(secret) + '</code> ' +
          '<button type="button" class="pm-btn pm-btn--compact" id="smSecretOnceCopy">复制新密钥</button>';
        var c = document.getElementById('smSecretOnceCopy');
        if (c) {
          c.onclick = function () {
            copyText(secret).then(function () { c.textContent = '已复制'; }).catch(function () { alert('复制失败'); });
          };
        }
      }
    }
  }

  function restoreApiSecret() {
    var input = document.getElementById('smQualifyApiKey');
    if (!input || input.value) return;
    var key = secretStorageKey();
    if (!key) return;
    try {
      var v = sessionStorage.getItem(key);
      if (v) input.value = v;
    } catch (e) {}
  }

  function copyText(text) {
    var t = String(text || '');
    if (navigator.clipboard && navigator.clipboard.writeText) {
      return navigator.clipboard.writeText(t);
    }
    return new Promise(function (resolve, reject) {
      var ta = document.createElement('textarea');
      ta.value = t;
      ta.style.position = 'fixed';
      ta.style.left = '-9999px';
      document.body.appendChild(ta);
      ta.select();
      try {
        document.execCommand('copy');
        resolve();
      } catch (e) {
        reject(e);
      } finally {
        document.body.removeChild(ta);
      }
    });
  }

  function bindSecretUx() {
    var input = document.getElementById('smQualifyApiKey');
    var toggle = document.getElementById('smSecretToggle');
    var copyBtn = document.getElementById('smSecretCopy');
    var rotateBtn = document.getElementById('smSecretRotate');
    if (toggle && !toggle.dataset.bound) {
      toggle.dataset.bound = '1';
      toggle.onclick = function () {
        if (!input) return;
        var show = input.type === 'password';
        input.type = show ? 'text' : 'password';
        toggle.textContent = show ? '隐藏' : '显示';
      };
    }
    if (copyBtn && !copyBtn.dataset.bound) {
      copyBtn.dataset.bound = '1';
      copyBtn.onclick = function () {
        var v = input ? String(input.value || '').trim() : '';
        if (!v) {
          alert('当前没有可复制的密钥。请粘贴已有密钥，或点「轮换密钥」生成。');
          return;
        }
        copyText(v).then(function () {
          copyBtn.textContent = '已复制';
          setTimeout(function () { copyBtn.textContent = '复制'; }, 1200);
        }).catch(function () { alert('复制失败，请手动选中复制'); });
      };
    }
    if (rotateBtn && !rotateBtn.dataset.bound) {
      rotateBtn.dataset.bound = '1';
      rotateBtn.onclick = function () {
        if (!state.runtime || !state.runtime.service_id) {
          alert('无服务 ID');
          return;
        }
        if (!window.confirm('轮换后旧密钥立即失效，客户端需改用新密钥。继续？')) return;
        api('/api/projects/' + encodeURIComponent(lockedProject) +
          '/baas/services/' + encodeURIComponent(state.runtime.service_id) + '/rotate-secret', {
          method: 'POST',
          body: '{}',
        }).then(function (data) {
          var secret = (data && data.api_secret) || '';
          if (!secret) {
            alert('轮换成功但未返回明文，请检查服务端');
            return;
          }
          setApiSecretValue(secret, { showOnce: true });
          if (input) input.type = 'text';
          if (toggle) toggle.textContent = '隐藏';
        }).catch(function (e) { alert(e.message || e); });
      };
    }
    if (input && !input.dataset.boundPersist) {
      input.dataset.boundPersist = '1';
      input.addEventListener('change', function () {
        var key = secretStorageKey();
        var v = String(input.value || '').trim();
        if (!key) return;
        try {
          if (v) sessionStorage.setItem(key, v);
          else sessionStorage.removeItem(key);
        } catch (e) {}
      });
    }
  }

  function loadBaasMonitor() {
    var panel = document.getElementById('smBaasMonitor');
    if (!panel || !monitorOnly || !lockedProject) {
      if (panel) panel.hidden = true;
      return;
    }
    panel.hidden = false;
    var body = document.getElementById('smBaasMonitorBody');
    var revision = ++monitorRevision;
    var realmPanel = document.getElementById('smRealmPanel');
    var qualify = document.getElementById('smQualifyPanel');
    var links = [document.getElementById('smOpenGm'), document.getElementById('smOpenCasual')];
    state.runtime = null;
    state.realms = [];
    body.textContent = '正在加载运行状态…';
    qualify.hidden = true;
    realmPanel.textContent = '正在加载区服…';
    links.forEach(function (link) {
      link.removeAttribute('href');
      link.setAttribute('aria-disabled', 'true');
    });
    return api('/api/projects/' + encodeURIComponent(lockedProject) + '/baas/runtime-status')
      .then(function (data) {
        if (revision !== monitorRevision) return;
        if (!data.service_id || data.env_key !== root.dataset.filterEnv) {
          throw new Error('当前环境没有匹配的服务');
        }
        state.runtime = data;
        renderBaasMonitorBody(data);
        renderQualify(data);
        qualify.hidden = false;
        if (canEditRealms) restoreApiSecret();
        [data.gm_href, data.casual_href].forEach(function (href, i) {
          if (!href) return;
          links[i].href = href;
          links[i].removeAttribute('aria-disabled');
        });
        return api(realmBasePath());
      })
      .then(function (realmData) {
        if (revision === monitorRevision && realmData) renderRealmPanel(realmData);
      })
      .catch(function (e) {
        if (revision !== monitorRevision) return;
        var message = String(e.message || e);
        if (!state.runtime) body.textContent = '状态加载失败，请刷新重试。' + message;
        realmPanel.textContent = '区服加载失败，请刷新重试。' + message;
      });
  }

  var monRefresh = document.getElementById('smMonitorRefresh');
  if (monRefresh) monRefresh.onclick = function () { loadBaasMonitor(); };
  if (qualifyPanel) qualifyPanel.bind();
  bindRealmDialog();
  bindSecretUx();

  var cardsMode = !(monitorOnly && lockedProject);
  if (cardsMode) {
    loadProjects();
    bindEvents();
    syncDeployPackBtn();
    loadCards();
    startPoll();
  }
  loadBaasMonitor();
  window.addEventListener("pagehide", function () {
    clearInterval(state.pollTimer);
    state.cardRevision++;
    monitorRevision++;
  });
  window.addEventListener("pageshow", function (event) {
    if (!event.persisted) return;
    if (cardsMode) {
      loadCards();
      startPoll();
    } else {
      loadBaasMonitor();
    }
  });
})();
