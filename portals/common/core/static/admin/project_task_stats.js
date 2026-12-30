(() => {
  const config = document.getElementById('taskStatsConfig');
  const statuses = JSON.parse(config.textContent);
  const loading = document.getElementById('statsLoading');
  const retry = document.getElementById('statsRetry');
  const content = document.getElementById('statsContent');
  const url = '/admin/projects/' + encodeURIComponent(config.dataset.project) + '/tasks/list';

  const colors = new Map([
    ['done', '#15803d'], ['review_passed', '#15803d'], ['abandoned', '#64748b'],
    ['pending_review', '#b45309'], ['review_failed', '#b91c1c'],
    ['overdue', '#b91c1c'], ['soon_overdue', '#b45309']
  ]);

  function renderBars(id, items) {
    const max = Math.max(1, ...items.map(item => item.value));
    const rows = items.map(({key, label, value}) => {
      const row = document.createElement('div');
      row.className = 'studio-bar-row';
      row.innerHTML = '<span></span><div class="studio-bar-track"><div class="studio-bar-fill"></div></div><strong></strong>';
      row.firstChild.textContent = label;
      row.lastChild.textContent = value;
      const bar = row.querySelector('.studio-bar-fill');
      if (colors.has(key)) bar.style.backgroundColor = colors.get(key);
      bar.style.width = Math.round(value * 100 / max) + '%';
      return row;
    });
    document.getElementById(id).replaceChildren(...rows);
  }

  function renderOwners(tasks) {
    const owners = new Map();
    for (const task of tasks) {
      const owner = task.current_assignee || '未分配';
      if (!owners.has(owner)) owners.set(owner, [0, 0, 0, 0, 0]);
      const counts = owners.get(owner);
      counts[0]++;
      const index = ['in_progress', 'pending_review', 'done'].indexOf(task.status);
      counts[index < 0 ? 4 : index + 1]++;
    }
    const table = document.getElementById('assigneeTable');
    table.replaceChildren();
    if (!owners.size) {
      const cell = table.insertRow().insertCell();
      cell.colSpan = 6;
      cell.innerHTML = '<div class="pm-placeholder-page"><h2>暂无任务</h2><p>创建任务后这里会显示负责人分布。</p><a class="pm-btn pm-btn--primary">去任务列表</a></div>';
      cell.querySelector('a').href = document.getElementById('taskListLink').href;
    }
    for (const [name, counts] of owners) {
      const row = table.insertRow();
      for (const value of [name, ...counts]) row.insertCell().textContent = value;
    }
  }

  async function load() {
    if (retry.disabled) return;
    retry.disabled = retry.hidden = true;
    loading.textContent = '加载中…';
    loading.style.color = '';
    try {
      const response = await fetch(url, {credentials: 'same-origin', cache: 'no-store'});
      if (!response.ok) throw new Error();
      const {tasks, stats} = await response.json();
      const fields = {statTotal: 'total', statOverdue: 'overdue', statSoonOverdue: 'soon_overdue', statDone: 'done'};
      const keys = [...Object.values(fields), ...statuses.map(item => item.id)];
      if (!Array.isArray(tasks) || stats?.total !== tasks.length ||
          keys.some(key => !Number.isInteger(stats[key]) || stats[key] < 0)) throw new Error();
      for (const [id, key] of Object.entries(fields)) document.getElementById(id).textContent = stats[key];
      renderBars('statusBars', statuses.map(({id, label}) => ({key: id, label, value: stats[id]})));
      renderBars('overdueBars', [
        {key: 'overdue', label: '已超时', value: stats.overdue}, {key: 'soon_overdue', label: '即将超时', value: stats.soon_overdue}
      ]);
      renderOwners(tasks);
      loading.classList.add('is-hidden');
      content.classList.remove('is-hidden');
    } catch {
      loading.textContent = '统计读取失败，请重试';
      loading.style.color = '#b91c1c';
      retry.hidden = false;
    } finally {
      retry.disabled = false;
    }
  }

  retry.addEventListener('click', load);
  load();
})();
