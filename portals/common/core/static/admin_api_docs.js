(() => {
  const reader = document.getElementById('api-reader');
  const input = reader.querySelector('input');
  const status = reader.querySelector('[role=status]');
  const list = document.getElementById('api-operations');
  const retry = document.getElementById('api-retry');
  const more = document.getElementById('api-more');
  let spec, operations, matches;

  function describe(operation) {
    const schemas = Object.create(null);
    const pending = [operation];
    const prefix = '#/components/schemas/';
    while (pending.length) {
      const value = pending.pop();
      if (!value || typeof value !== 'object') continue;
      if (typeof value.$ref === 'string' && value.$ref.startsWith(prefix)) {
        const key = value.$ref.slice(prefix.length);
        if (!Object.hasOwn(schemas, key) && Object.hasOwn(spec.components?.schemas || {}, key)) {
          schemas[key] = spec.components.schemas[key];
          pending.push(schemas[key]);
        }
      }
      pending.push(...Object.values(value));
    }
    const data = Object.keys(schemas).length ? {operation, components: {schemas}} : operation;
    return JSON.stringify(data, null, 2);
  }

  function element(name, text) {
    const node = document.createElement(name);
    node.textContent = text;
    return node;
  }

  function render({path, method, operation}) {
    const row = document.createElement('details');
    const title = document.createElement('summary');
    const badge = element('b', method.toUpperCase());
    badge.dataset.method = method;
    title.append(badge, element('code', path), element('span', operation.summary || operation.operationId || ''));
    row.append(title);
    row.addEventListener('toggle', () => {
      if (row.open && row.childElementCount === 1) row.append(element('pre', describe(operation)));
    });
    return row;
  }

  function appendRows() {
    const start = list.childElementCount;
    const rows = matches.slice(start, start + 40).map(render);
    list.append(...rows);
    more.hidden = list.childElementCount === matches.length;
    status.textContent = !operations.length ? '当前定义没有接口。' : !matches.length ? '没有匹配的接口。' :
      '版本 ' + spec.info.version + ' · 共 ' + matches.length + ' 个接口，已显示 ' + list.childElementCount + ' 个';
    if (start) rows[0]?.querySelector('summary').focus();
  }

  function filter() {
    const words = input.value.toLowerCase().trim().split(/\s+/);
    matches = operations.filter(item => words.every(word => item.search.includes(word)));
    list.replaceChildren();
    appendRows();
  }

  async function load() {
    retry.hidden = true;
    status.removeAttribute('data-error');
    status.textContent = '正在加载接口定义…';
    try {
      const response = await fetch('/api/openapi.json', {signal: AbortSignal.timeout(30000)});
      if (!response.ok) throw new Error();
      spec = await response.json();
      if (!spec.info?.version || !spec.paths || typeof spec.paths !== 'object' || Array.isArray(spec.paths)) throw new Error();
      operations = [];
      for (const [path, item] of Object.entries(spec.paths)) {
        for (const [method, operation] of Object.entries(item)) {
          if (!/^(get|post|patch|put|delete|head|options|trace)$/.test(method)) continue;
          const search = [path, method, operation.summary, operation.operationId, ...(operation.tags || [])].join(' ').toLowerCase();
          operations.push({method, path, operation, search});
        }
      }
      input.disabled = !operations.length;
      retry.hidden = operations.length !== 0;
      filter();
    } catch {
      status.textContent = '接口定义加载失败，请重试或打开上方接口定义。';
      status.setAttribute('data-error', '');
      retry.hidden = false;
    }
  }

  function debug() {
    reader.hidden = true;
    const panel = document.getElementById('api-debug');
    panel.hidden = false;
    const message = panel.querySelector('[role=status]');
    const root = 'https://unpkg.com/swagger-ui-dist@5/';
    const style = document.createElement('link');
    style.rel = 'stylesheet';
    style.href = root + 'swagger-ui.css';
    const script = document.createElement('script');
    script.src = root + 'swagger-ui-bundle.js';
    const ready = node => new Promise((resolve, reject) => {
      node.onload = resolve;
      node.onerror = reject;
      document.head.append(node);
    });
    Promise.all([ready(style), ready(script)]).then(() => {
      window.SwaggerUIBundle({
        url: '/api/openapi.json', dom_id: '#swagger-ui', deepLinking: true,
        docExpansion: 'none', filter: true, validatorUrl: null,
        presets: [window.SwaggerUIBundle.presets.apis], layout: 'BaseLayout'
      });
      message.hidden = true;
    }).catch(() => {
      message.textContent = 'Swagger 加载失败，可返回接口目录查看定义。';
    });
  }

  if (new URLSearchParams(location.search).get('view') === 'swagger' || location.hash.startsWith('#/')) {
    debug();
  } else {
    input.addEventListener('input', filter);
    retry.addEventListener('click', load);
    more.addEventListener('click', appendRows);
    load();
  }
})();
