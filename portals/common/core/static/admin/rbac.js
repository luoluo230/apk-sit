(() => {
    const target = document.getElementById('targetUser');
    const load = document.getElementById('loadUser');
    const save = document.getElementById('saveUser');
    const output = document.getElementById('output');
    const boxes = Array.from(document.querySelectorAll('.module-opt'));
    const editable = boxes.filter(box => box.dataset.restricted === '0');
    let generation = 0;
    let current = null;

    function message(text, state = '') {
        output.dataset.state = state;
        output.textContent = text;
    }

    function refresh() {
        const enabled = current && current.username === target.value.trim() && !target.disabled && !current.locked;
        boxes.forEach(box => {
            box.disabled = !enabled || box.dataset.restricted === '1';
        });
        save.disabled = !enabled || !editable.some(box => box.checked !== current.selected.has(box.value));
    }

    function reset() {
        generation++;
        current = null;
        boxes.forEach(box => { box.checked = false; });
        load.disabled = false;
        refresh();
        message('请输入用户名并加载权限');
    }

    async function request(name, modules) {
        const options = {credentials: 'same-origin', cache: 'no-store'};
        if (modules) {
            options.method = 'PUT';
            options.headers = {
                'Content-Type': 'application/json',
                'X-CSRFToken': document.querySelector('meta[name="csrf-token"]').content
            };
            options.body = JSON.stringify({allowed_modules: modules});
        }
        const response = await fetch('/admin/rbac/users/' + encodeURIComponent(name), options);
        const data = await response.json().catch(() => null);
        if (!response.ok || !data || data.error || response.redirected) {
            throw new Error(data?.error || '请求失败，请重新加载或登录后重试');
        }
        return data;
    }

    async function read(name, expected) {
        const version = generation;
        load.disabled = true;
        message('正在读取 ' + name + ' 的权限');
        try {
            const {user} = await request(name);
            if (generation !== version || target.value.trim() !== name) return;
            if (user?.username !== name || !Array.isArray(user.allowed_modules)) {
                throw new Error('账号信息不匹配，请重新加载');
            }
            const locked = ['admin', 'super_admin'].includes(user.role) || name === 'admin';
            const selected = new Set(user.allowed_modules);
            boxes.forEach(box => {
                box.checked = locked || (box.dataset.restricted === '0' &&
                    (selected.has('*') || selected.has(box.value)));
                if (box.checked) selected.add(box.value);
            });
            current = {username: name, selected, locked, modules: user.allowed_modules};
            if (expected && (expected.length !== user.allowed_modules.length || !expected.every(m => user.allowed_modules.includes(m)))) {
                message(name + ' 的权限已变化，请核对当前结果', 'error');
            } else if (locked) {
                message(name + ' 为管理员，模块权限只读');
            } else {
                message((expected ? '已保存并核对 ' : '已加载 ') + name + ' 的权限。用户与权限、系统与安全设置仅限管理员。', 'success');
            }
        } catch (error) {
            if (version === generation) message((expected ? '保存后未能核对，请重新加载。' : '') + error.message, 'error');
        } finally {
            if (version === generation) {
                load.disabled = false;
                refresh();
            }
        }
    }

    target.addEventListener('input', reset);
    boxes.forEach(box => box.addEventListener('change', () => {
        refresh();
        if (current) message(current.username + (save.disabled ? ' 的权限未改变' : ' 的权限有未保存的修改'));
    }));
    document.getElementById('lookup').addEventListener('submit', event => {
        event.preventDefault();
        if (load.disabled) return;
        reset();
        const name = target.value.trim();
        if (name) read(name);
    });
    save.addEventListener('click', async () => {
        refresh();
        if (save.disabled) return;
        const name = current.username;
        const modules = current.modules.filter(m => m !== '*' && !editable.some(box => box.value === m));
        modules.push(...editable.filter(box => box.checked).map(box => box.value));
        target.disabled = load.disabled = true;
        refresh();
        message('正在保存 ' + name + ' 的权限');
        try {
            await request(name, modules);
            current = null;
            await read(name, modules);
        } catch (error) {
            message('未确认保存结果，请重新加载核对或重试。' + error.message, 'error');
        } finally {
            target.disabled = load.disabled = false;
            refresh();
        }
    });
})();
