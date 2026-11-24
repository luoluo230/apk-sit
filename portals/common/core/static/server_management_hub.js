(function () {
  var root = document.querySelector('.sm-hub-page');
  if (!root) return;

  var lockedProject = root.dataset.lockedProject || '';
  var showTopology = root.dataset.showTopology === 'true';
  var showBaas = root.dataset.showBaas === 'true';
  var monitorOnly = root.dataset.monitorOnly === 'true';
  var state = {
    tab: root.dataset.defaultTab || (showTopology ? 'topology' : 'baas'),
    items: [],
    projects: [],
    editing: null,
    pollTimer: null,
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
    return fetch(path, Object.assign({
      credentials: 'same-origin',
      headers: Object.assign({ 'Content-Type': 'application/json' }, csrfHeaders(), opts.headers || {}),
    }, opts)).then(function (r) {
      return r.json().then(function (j) {
        if (!r.ok || j.ok === false) throw new Error((j && j.error) || ('HTTP ' + r.status));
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
        host.innerHTML += '<option value="' + esc(p.id) + '">' + esc(p.name || p.id) + '</option>';
      });
      if (current) host.value = current;
    });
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
    if (!silent) document.getElementById('smGrid').innerHTML = '<div class="ops-workspace-empty">正在加载…</div>';
    return api(endpointList(), { method: 'GET', headers: { 'Content-Type': 'application/json' } })
      .then(function (data) {
        state.items = (data && data.items) || [];
        render();
        syncUrl();
      })
      .catch(function (e) {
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
    form.env_key.value = item ? (item.env_key || 'development') : 'development';
    form.env_key.disabled = isEdit;
    if (lockedProject) form.project_id.value = lockedProject;
    else form.project_id.value = item ? ((item.project && item.project.id) || '') : (document.getElementById('smProject').value || '');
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
    return state.tab === 'baas'
      ? '/api/server-management/baas-services/' + encodeURIComponent(id)
      : '/api/server-management/topologies/' + encodeURIComponent(id);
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
    var fb = document.getElementById('smDialogFeedback');
    var payload = {
      name: form.name.value.trim(),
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
      if (state.tab === 'baas') payload.service_id = form.resource_id.value.trim();
      else payload.topology_id = form.resource_id.value.trim();
    }
    api(path, { method: mode === 'create' ? 'POST' : 'PATCH', body: JSON.stringify(payload) })
      .then(function (data) {
        if (data && data.api_secret) {
          fb.textContent = '已创建。API Secret（仅显示一次）：' + data.api_secret;
          loadCards();
          return;
        }
        closeDialog();
        loadCards();
      })
      .catch(function (e) { fb.textContent = e.message; });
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
    state.pollTimer = setInterval(function () { loadCards(true); }, 25000);
  }

  function renderQualify(data) {
    var q = (data && data.qualify) || {};
    var badge = document.getElementById('smQualifyBadge');
    var hint = document.getElementById('smQualifyTierHint');
    var body = document.getElementById('smQualifyBody');
    if (badge) badge.textContent = q.badge_zh || '未测';
    var profile = (data && data.capacity_profile) || (q.profile) || {};
    if (hint) {
      hint.textContent = '档位 ' + (data.capacity_tier || q.capacity_tier || '—') +
        ' · CCU≤' + (profile.ccu_target || '—') +
        ' · ' + (profile.recommend && profile.recommend.api ? profile.recommend.api : '') +
        ' · 规则: ' + (q.rule_zh || '联调∧压测∧基建');
    }
    if (body && q.contract) {
      body.textContent = JSON.stringify({
        deployment_qualified: q.deployment_qualified,
        badge: q.badge_zh,
        contract: q.contract,
        load: q.load,
        infra: q.infra
      }, null, 2);
    }
  }

  function qualifyApiKey() {
    var input = document.getElementById('smQualifyApiKey');
    return input ? String(input.value || '').trim() : '';
  }

  function runQualify(kind) {
    if (!state.runtime || !state.runtime.service_id) {
      alert('无服务 ID');
      return;
    }
    var key = qualifyApiKey();
    if (!key) {
      alert('请填写服务密钥（创建服务时下发的 api_secret）');
      return;
    }
    var sid = state.runtime.service_id;
    var path = '/api/projects/' + encodeURIComponent(lockedProject) +
      '/baas/services/' + encodeURIComponent(sid) + '/qualify/' + kind;
    var payload = { api_key: key, use_local_app: true, smoke: kind === 'load' };
    var out = document.getElementById('smQualifyBody');
    if (out) out.textContent = '运行中…';
    api(path, { method: 'POST', body: JSON.stringify(payload) })
      .then(function (data) {
        if (out) out.textContent = JSON.stringify(data, null, 2);
        return api('/api/projects/' + encodeURIComponent(lockedProject) +
          '/baas/services/' + encodeURIComponent(sid) + '/qualify/status');
      })
      .then(function (status) {
        renderQualify({ capacity_tier: state.runtime.capacity_tier, capacity_profile: state.runtime.capacity_profile, qualify: status });
      })
      .catch(function (e) {
        if (out) out.textContent = '失败: ' + (e.message || e);
      });
  }

  function loadBaasMonitor() {
    var panel = document.getElementById('smBaasMonitor');
    if (!panel || !monitorOnly || !lockedProject) {
      if (panel) panel.hidden = true;
      return;
    }
    panel.hidden = false;
    var body = document.getElementById('smBaasMonitorBody');
    api('/api/projects/' + encodeURIComponent(lockedProject) + '/baas/runtime-status')
      .then(function (data) {
        state.runtime = data;
        if (body) {
          body.textContent = [
            '模式: ' + (data.server_mode || ''),
            '规模档: ' + (data.capacity_tier || '—'),
            '监听: ' + ((data.listen && data.listen.host) || '') + ':' + ((data.listen && data.listen.port) || ''),
            'Health: ' + (data.health && data.health.ok ? 'OK' : 'FAIL') + '  Ready: ' + (data.ready && data.ready.ok ? 'OK' : 'FAIL'),
            '数据库: ' + (data.database && data.database.ok ? 'OK' : 'FAIL'),
            'Redis: ' + (data.redis_ping && data.redis_ping.ok ? 'OK' : (data.redis && data.redis.configured ? '配置了但不通' : '未配置')),
            'Workers: ' + (data.workers_env || '1'),
            'Service: ' + (data.service_id || '—'),
            '合格: ' + ((data.qualify && data.qualify.badge_zh) || '未测'),
            '更新: ' + (data.at || ''),
          ].join('\n');
        }
        renderQualify(data);
        var gm = document.getElementById('smOpenGm');
        var casual = document.getElementById('smOpenCasual');
        if (gm) gm.href = data.gm_href || '#';
        if (casual) casual.href = data.casual_href || '#';
        return data.service_id
          ? api('/api/projects/' + encodeURIComponent(lockedProject) + '/baas/services/' + encodeURIComponent(data.service_id) + '/realms')
          : null;
      })
      .then(function (realmData) {
        var host = document.getElementById('smRealmPanel');
        if (!host || !realmData) return;
        var items = realmData.items || [];
        host.innerHTML = '<strong>逻辑区服</strong><ul style="margin:6px 0 0 18px;">' +
          items.map(function (r) {
            return '<li>' + esc(r.name || r.realm_id) + ' · ' + esc(r.status) + ' · ' + esc(r.realm_id) + '</li>';
          }).join('') + '</ul>' +
          '<button type="button" class="pm-btn pm-btn--compact" id="smOpenRealm">新开区（滚服）</button>';
        var btn = document.getElementById('smOpenRealm');
        if (btn && state.runtime && state.runtime.service_id) {
          btn.onclick = function () {
            var name = window.prompt('新区名称', '新区');
            if (!name) return;
            api('/api/projects/' + encodeURIComponent(lockedProject) + '/baas/services/' + encodeURIComponent(state.runtime.service_id) + '/realms', {
              method: 'POST',
              body: JSON.stringify({ name: name, status: 'new' }),
            }).then(function () { loadBaasMonitor(); }).catch(function (e) { alert(e.message || e); });
          };
        }
      })
      .catch(function (e) {
        if (body) body.textContent = '状态加载失败: ' + (e.message || e);
      });
  }

  var monRefresh = document.getElementById('smMonitorRefresh');
  if (monRefresh) monRefresh.onclick = function () { loadBaasMonitor(); };
  var qContract = document.getElementById('smQualifyContractBtn');
  if (qContract) qContract.onclick = function () { runQualify('contract'); };
  var qLoad = document.getElementById('smQualifyLoadBtn');
  if (qLoad) qLoad.onclick = function () { runQualify('load'); };
  var qStatus = document.getElementById('smQualifyStatusBtn');
  if (qStatus) qStatus.onclick = function () {
    if (!state.runtime || !state.runtime.service_id) return;
    api('/api/projects/' + encodeURIComponent(lockedProject) +
      '/baas/services/' + encodeURIComponent(state.runtime.service_id) + '/qualify/status')
      .then(function (status) {
        renderQualify({ capacity_tier: state.runtime.capacity_tier, capacity_profile: state.runtime.capacity_profile, qualify: status });
      })
      .catch(function (e) { alert(e.message || e); });
  };

  var cardsMode = !(monitorOnly && lockedProject);
  loadProjects();
  if (cardsMode) {
    bindEvents();
    syncDeployPackBtn();
    loadCards();
    startPoll();
  }
  loadBaasMonitor();
})();
