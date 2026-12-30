(function () {
  'use strict';

  var currentPlane = 'build';

  function esc(v) {
    return String(v == null ? '' : v)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function setActiveTab(plane) {
    currentPlane = plane;
    document.querySelectorAll('#bnTabs [data-plane]').forEach(function (btn) {
      var active = btn.getAttribute('data-plane') === plane;
      btn.classList.toggle('is-active', active);
      btn.setAttribute('aria-pressed', String(active));
    });
    var buildSection = document.getElementById('bnBuildSection');
    var installHelp = document.getElementById('bnInstallHelp');
    if (buildSection) buildSection.style.display = plane === 'runtime' ? 'none' : '';
    if (installHelp) installHelp.style.display = plane === 'runtime' ? 'none' : '';
    var title = document.getElementById('bnTableTitle');
    if (title) title.textContent = {runtime: '运行节点（集群同步）', all: '全部节点', build: '构建节点'}[plane];
    renderTableHead(plane);
    showCurrent();
  }

  function renderTableHead(plane) {
    var head = document.getElementById('bnTableHead');
    if (!head) return;
    if (plane === 'all') {
      head.innerHTML = '<tr><th>节点</th><th>角色</th><th>系统 / 主机</th><th>Unity / 端口</th><th>状态</th><th>最近心跳</th><th>操作</th></tr>';
      return;
    }
    if (plane === 'runtime') {
      head.innerHTML = '<tr><th>节点</th><th>角色</th><th>Host</th><th>Port</th><th>状态</th><th>最近心跳</th></tr>';
      return;
    }
    head.innerHTML = '<tr><th>节点</th><th>角色</th><th>OS</th><th>Unity</th><th>状态</th><th>最近心跳</th><th>操作</th></tr>';
  }

  const refresh = document.getElementById('bnRefresh');
  const rows = document.getElementById('bnNodeRows');
  const cards = document.getElementById('bnRoleCards');
  let snapshot = null;
  let loading = null;
  let deleting = false;
  let timer = null;
  let failed = false;

  function showCurrent() {
    if (!snapshot) {
      const label = failed ? '节点暂不可用，请刷新重试' : '加载中…';
      rows.innerHTML = '<tr><td class="bn-empty" colspan="' + (currentPlane === 'runtime' ? 6 : 7) + '">' + label + '</td></tr>';
      return;
    }
    renderNodes(snapshot[currentPlane]);
  }

  async function refreshAll() {
    if (loading || deleting || document.hidden) return;
    const signal = new AbortController();
    loading = signal;
    refresh.disabled = true;
    failed = false;
    if (!snapshot) showCurrent();
    try {
      const data = await PortalUI.request('/api/admin/infra-nodes/summary', {signal: signal.signal});
      if (loading !== signal) return;
      if (!data.ok || ![data.roles, data.nodes, data.runtime_nodes].every(Array.isArray)) throw new Error('节点数据缺失');
      snapshot = {build: data.nodes, runtime: data.runtime_nodes, all: [...data.nodes, ...data.runtime_nodes]};
      renderRoles(data.roles);
    } catch (error) {
      if (loading !== signal) return;
      failed = true;
      snapshot = null;
      cards.replaceChildren();
    } finally {
      if (loading === signal) {
        loading = null;
        refresh.disabled = deleting;
        showCurrent();
      }
    }
  }

  function pause() {
    clearInterval(timer);
    timer = null;
    loading?.abort();
    loading = null;
    snapshot = null;
    cards.replaceChildren();
    showCurrent();
  }

  function resume() {
    if (document.hidden || timer !== null) return;
    refreshAll();
    timer = setInterval(refreshAll, 30000);
  }

  function renderRoles(roles) {
    var host = document.getElementById('bnRoleCards');
    if (!host) return;
    host.innerHTML = roles
      .filter(function (r) { return r.role_id !== 'control'; })
      .map(function (r) {
        var ok = r.healthy;
        return (
          '<div class="bn-role-card ' + (ok ? 'is-ok' : 'is-bad') + '">' +
          '<div class="bn-role-card__top">' +
          '<div class="bn-role-card__title">' + esc(r.display_name) + '</div>' +
          '<span class="bn-badge ' + (ok ? 'is-ok' : 'is-bad') + '">' + (ok ? '可用' : '不可用') + '</span></div>' +
          '<div class="bn-role-card__meta">label: ' + esc(r.label) + '</div>' +
          '<div class="bn-role-card__meta">job: ' + esc(r.job_name) + '</div>' +
          '<div class="bn-role-card__count">在线 ' + esc(r.online_count) + ' / 注册 ' + esc(r.total_count) + '</div>' +
          '</div>'
        );
      })
      .join('');
  }

  function renderNodes(nodes) {
    var tbody = document.getElementById('bnNodeRows');
    if (!tbody) return;
    if (!nodes.length) {
      const empty = {runtime: '暂无运行节点，请执行集群同步', all: '暂无注册节点',
        build: '暂无注册节点，请在各构建机运行 Install-ReleasePlatform'};
      tbody.innerHTML = '<tr><td colspan="' + (currentPlane === 'runtime' ? 6 : 7) + '" class="bn-empty">' + empty[currentPlane] + '</td></tr>';
      return;
    }
    tbody.innerHTML = nodes.map(function (n) {
      if (n.plane === 'runtime') {
        return '<tr><td>' + esc(n.display_name || n.id) + '</td><td>' + esc(n.role_display_name || n.role) +
          '</td><td>' + esc(n.host || '-') + '</td><td>' + esc(n.port || '-') + '</td><td>' +
          esc(n.status || '-') + '</td><td class="bn-muted">' + esc(n.last_heartbeat_at || '-') +
          '</td>' + (currentPlane === 'all' ? '<td>集群同步</td>' : '') + '</tr>';
      }
      var st = n.online ? '在线' : '离线';
      var cls = n.online ? 'bn-online' : 'bn-offline';
      return (
        '<tr>' +
        '<td>' + esc(n.agent_name || n.hostname || n.id) + '</td>' +
        '<td>' + esc(n.role_display_name || n.role) + '</td>' +
        '<td>' + esc(n.os) + '</td>' +
        '<td>' + esc(n.unity_version || '-') + '</td>' +
        '<td class="' + cls + '">' + st + '</td>' +
        '<td class="bn-muted">' + esc(n.last_heartbeat || n.last_heartbeat_at || '-') + '</td>' +
        '<td><button type="button" class="bn-del" data-del="' + esc(n.id) + '">移除</button></td>' +
        '</tr>'
      );
    }).join('');
  }

  rows.addEventListener('click', async event => {
    const button = event.target.closest('[data-del]');
    const id = button?.dataset.del;
    if (!id || deleting) return;
    const accepted = await PortalUI.confirmAction({title: '移除构建节点', action: '移除',
      message: '确定移除该节点的注册记录？', details: {'节点编号': id}});
    if (!accepted || deleting || !button.isConnected) return;
    deleting = true;
    button.disabled = refresh.disabled = true;
    loading?.abort();
    loading = null;
    try {
      const data = await PortalUI.request('/api/admin/infra-nodes/' + encodeURIComponent(id), {method: 'DELETE'});
      if (!data.ok) throw new Error('没有收到移除确认');
      snapshot = null;
      showCurrent();
      PortalUI.notify('构建节点已移除');
    } catch (error) {
      PortalUI.notify(error.message, 'error');
    } finally {
      deleting = false;
      button.disabled = false;
      await refreshAll();
    }
  });

  document.querySelectorAll('#bnTabs [data-plane]').forEach(btn => {
    btn.addEventListener('click', () => setActiveTab(btn.dataset.plane));
  });
  refresh.addEventListener('click', refreshAll);
  document.addEventListener('visibilitychange', () => document.hidden ? pause() : resume());
  window.addEventListener('pagehide', pause);
  window.addEventListener('pageshow', resume);
  setActiveTab('build');
  resume();
})();
