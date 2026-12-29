# -*- coding: utf-8 -*-
"""Admin users management page template."""

USERS_PAGE = '''
<link rel="stylesheet" href="/static/admin/accounts.css?v=20261230-2">
<section class="account-directory" aria-labelledby="accountsTitle">
<div class="account-heading">
    <h1 id="accountsTitle">成员</h1>
    <div class="account-tools">
        <form id="importUserForm" enctype="multipart/form-data">
            <input type="file" name="file" accept=".csv" id="importFile" hidden>
            <button type="button" onclick="document.getElementById('importFile').click()"><i class="upload"></i>批量导入</button>
        </form>
        <a href="/admin/users/export"><i class="export"></i>导出 CSV</a>
        <button type="button" class="add" aria-expanded="false" aria-controls="addUserForm"
          onclick="this.setAttribute('aria-expanded', !document.getElementById('addUserForm').classList.toggle('is-hidden'))"><i></i>添加用户</button>
    </div>
</div>
<div class="account-filter">
    <input type="search" id="userSearch" aria-label="搜索用户名、角色" placeholder="搜索用户名、角色">
</div>
<div id="addUserForm" class="studio-config-panel is-hidden">
    <h3>添加用户</h3>
    <form onsubmit="return addUser(event)" class="studio-form-grid">
        <div class="studio-form-field"><label>用户名</label><input type="text" id="newUsername" placeholder="用户名" required></div>
        <div class="studio-form-field"><label>密码（至少 {{PASSWORD_MIN}} 位）</label><input type="password" id="newPassword" placeholder="密码" required minlength="{{PASSWORD_MIN}}"></div>
        <div class="studio-form-field"><label>角色</label>
            <select id="newRole"><option value="admin">管理员</option><option value="user">普通用户</option></select>
        </div>
        <div class="studio-form-field"><label>&nbsp;</label><button type="submit" class="pm-btn pm-btn--primary">添加</button></div>
        <div id="newUserModulesWrap" class="studio-form-field studio-form-field--full is-hidden">
            <label>模块权限</label>
            <label class="flex items-center gap-2 text-sm"><input type="checkbox" id="newUserAllModules" checked><span>除用户管理外全部</span></label>
            <div id="newUserModulesList" class="flex flex-wrap gap-3 text-sm mt-2"></div>
        </div>
        <div id="newUserScopesWrap" class="studio-form-field studio-form-field--full is-hidden">
            <label>高级操作权限（可选）</label>
            <p class="text-xs text-gray-500">控制构建、Jenkins、审批与系统安全等高风险操作。</p>
            <div id="newUserScopesList" class="flex flex-wrap gap-3 text-sm mt-2"></div>
        </div>
    </form>
</div>
<div class="account-card">
    <div class="account-scroll">
    <table aria-label="平台成员">
        <thead>
            <tr>
                <th>用户名</th><th>角色</th><th>模块权限</th><th>操作权限</th>
                <th>状态</th><th>最后登录</th><th>操作</th>
            </tr>
        </thead>
        <tbody id="usersTable"></tbody>
    </table>
    </div>
    <nav class="account-pager" aria-label="成员分页" hidden></nav>
</div>
</section>
<div id="editUserModal" class="pm-modal-root is-hidden" onclick="if(event.target===this) this.classList.add('is-hidden')">
    <div class="pm-modal-mask"></div>
    <div class="pm-modal pm-modal--720" onclick="event.stopPropagation()">
        <div class="pm-modal-head"><div><h2>编辑用户权限</h2><p>用户：<strong id="editUserName"></strong></p></div></div>
        <div class="pm-modal-body">
            <div class="studio-form-field">
                <label>角色</label>
                <select id="editRole">
                    <option value="user">普通用户（按模块授权）</option>
                    <option value="admin">管理员（全模块，不含用户管理敏感操作策略）</option>
                    <option value="super_admin">超级管理员（全部权限）</option>
                </select>
                <p class="studio-hint">超级管理员/管理员默认拥有全部模块；普通用户按下方模块与操作勾选。</p>
            </div>
            <div id="editPermPanels" class="studio-form-field mt-3">
                <label class="flex items-center gap-2"><input type="checkbox" id="editAllModules"><span>除用户管理外全部模块</span></label>
                <p class="studio-hint">按业务域勾选；取消任意模块时会自动取消「全部」。</p>
                <div id="editModulesList" class="perm-module-grid mt-2"></div>
                <label class="mt-3">高风险操作（按能力）</label>
                <p class="studio-hint">与模块独立：例如有「构建管理」模块后，仍需勾选「触发构建」才能点构建。</p>
                <div id="editScopesList" class="perm-scope-list"></div>
            </div>
            <div class="studio-form-field mt-3">
                <label class="flex items-center gap-2"><input type="checkbox" id="editDisabled"><span>禁用该账号</span></label>
            </div>
        </div>
        <div class="pm-modal-foot">
            <button type="button" class="pm-btn" onclick="document.getElementById('editUserModal').classList.add('is-hidden')">取消</button>
            <button type="button" class="pm-btn pm-btn--primary" onclick="saveEditUser()">保存</button>
        </div>
    </div>
</div>
<div id="resetPwdModal" class="pm-modal-root is-hidden" onclick="if(event.target===this) this.classList.add('is-hidden')">
    <div class="pm-modal-mask"></div>
    <div class="pm-modal pm-modal--480" onclick="event.stopPropagation()">
        <div class="pm-modal-head"><div><h2>重置密码</h2><p>用户：<strong id="resetPwdUserName"></strong></p></div></div>
        <div class="pm-modal-body">
            <div class="studio-form-field">
                <label>新密码</label>
                <input type="text" id="resetPwdNew" placeholder="输入新密码">
                <button type="button" class="pm-btn pm-btn--compact mt-2" onclick="genRandomPwd()">随机生成并复制</button>
            </div>
            <p id="resetPwdTip" class="studio-feedback is-error is-hidden mt-2">请复制上方新密码并告知用户，关闭后无法再查看。</p>
        </div>
        <div class="pm-modal-foot">
            <button type="button" class="pm-btn" onclick="document.getElementById('resetPwdModal').classList.add('is-hidden')">取消</button>
            <button type="button" class="pm-btn pm-btn--primary" onclick="submitResetPwd()">确定重置</button>
        </div>
    </div>
</div>
<script>
var MODULE_IDS = {{MODULE_IDS}};
var MODULE_NAMES = {{MODULE_NAMES}};
var CURRENT_USER = {{CURRENT_USER}};
var MODULE_GROUPS = [
  { title: "交付与构建", ids: ["projects","build","versions","jenkins"] },
  { title: "协作与治理", ids: ["notifications","approval","docs","audit_log","reports"] },
  { title: "运营与运维", ids: ["community","gm_ops","dashboard"] },
  { title: "系统", ids: ["system_settings"] }
];
var SCOPE_IDS = ["build.trigger","build.view","jenkins.manage","approval.manage","settings.manage"];
var SCOPE_NAMES = {
  "build.trigger": "触发/停止构建",
  "build.view": "查看构建历史与日志",
  "jenkins.manage": "管理 Jenkins 实例（启动/停止/删除、环境部署）",
  "approval.manage": "审批发布与敏感操作",
  "settings.manage": "修改系统与安全设置"
};
var SCOPE_HINTS = {
  "build.trigger": "对应模块：构建管理",
  "build.view": "对应模块：构建管理",
  "jenkins.manage": "对应模块：Jenkins 实例管理",
  "approval.manage": "对应模块：审批与发布管控",
  "settings.manage": "对应模块：系统与安全设置"
};
document.getElementById('newRole').onchange=function(){
    var wrap=document.getElementById('newUserModulesWrap');
    var scopeWrap=document.getElementById('newUserScopesWrap');
    wrap.classList.toggle('is-hidden', this.value!=='user');
    if(scopeWrap) scopeWrap.classList.toggle('is-hidden', this.value!=='user');
    if(this.value==='user'){
        var list=document.getElementById('newUserModulesList');
        list.innerHTML=MODULE_IDS.map(function(id){ return '<label class="flex items-center gap-1"><input type="checkbox" class="mod-cb" value="'+id+'"> '+MODULE_NAMES[id]+'</label>'; }).join('');
        var scopeList=document.getElementById('newUserScopesList');
        if(scopeList && scopeList.children.length===0){
            SCOPE_IDS.forEach(function(id){
                var lb=document.createElement('label');
                lb.className='flex items-center gap-1';
                lb.innerHTML='<input type="checkbox" class="new-scope-cb" value="'+id+'"> '+(SCOPE_NAMES[id]||id);
                scopeList.appendChild(lb);
            });
        }
    }
};
document.getElementById('importFile').onchange=function(){
    if(!this.files||!this.files[0]) return;
    var fd=new FormData();
    fd.append('file', this.files[0]);
    accountWrite('import', fd, d => '已导入 ' + d.created + ' 人，跳过 ' + d.skipped + ' 条',
        document.querySelector('#importUserForm button')).finally(() => {this.value = '';});
};
function collectNewUserModules(){
    if(document.getElementById('newUserAllModules').checked) return ['*'];
    return Array.from(document.querySelectorAll('#newUserModulesList .mod-cb:checked')).map(function(c){ return c.value; });
}
function collectNewUserScopes(){
    return Array.from(document.querySelectorAll('#newUserScopesList .new-scope-cb:checked')).map(function(c){ return c.value; });
}
var resetPwdUsername = null;
function openResetPwd(name){
    resetPwdUsername=name;
    document.getElementById('resetPwdUserName').textContent=name;
    document.getElementById('resetPwdNew').value='';
    document.getElementById('resetPwdTip').classList.add('is-hidden');
    document.getElementById('resetPwdModal').classList.remove('is-hidden');
}
async function genRandomPwd(){
    const alphabet = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_';
    const bytes = crypto.getRandomValues(new Uint8Array(Math.max(20, {{PASSWORD_MIN}})));
    const password = Array.from(bytes, n => alphabet[n & 63]).join('');
    document.getElementById('resetPwdNew').value = password;
    try {
        await navigator.clipboard.writeText(password);
        PortalUI.notify('新密码已复制，请确认重置。');
    } catch {
        PortalUI.notify('剪贴板不可用，请手动复制新密码。', 'error');
    }
    document.getElementById('resetPwdTip').classList.remove('is-hidden');
}
function submitResetPwd(){
    if(!resetPwdUsername) return;
    var pwd=document.getElementById('resetPwdNew').value.trim();
    if(!pwd){ PortalUI.notify('请输入新密码', 'error'); return; }
    const name = resetPwdUsername;
    accountWrite('reset-password', {username: name, new_password: pwd}, '密码已重置',
        document.querySelector('#resetPwdModal .pm-btn--primary')).then(ok => {
        if (ok && name === resetPwdUsername) {
            document.getElementById('resetPwdModal').classList.add('is-hidden');
            document.getElementById('resetPwdNew').value = '';
        }
    });
}
function addUser(e){ e.preventDefault();
    var role=document.getElementById('newRole').value;
    var payload={ username: document.getElementById('newUsername').value, password: document.getElementById('newPassword').value, role: role };
    if(role==='user'){
        payload.allowed_modules=collectNewUserModules();
        var scopes=collectNewUserScopes();
        if(scopes.length) payload.allowed_scopes=scopes;
    }
    accountWrite('create', payload, '添加成功', e.submitter).then(ok => {
        if (!ok) return;
        document.getElementById('addUserForm').classList.add('is-hidden');
        document.querySelector('.account-tools .add').setAttribute('aria-expanded','false');
        document.getElementById('newPassword').value = '';
    });
    return false;
}
var editingUsername = null;
function syncEditRolePanels(){
    var role = (document.getElementById('editRole')||{}).value || 'user';
    var panels = document.getElementById('editPermPanels');
    if (panels) panels.style.display = role === 'user' ? '' : 'none';
}
var editRequest = 0;
function editUser(name){
    var request = ++editRequest;
    PortalUI.request('/admin/users/get/'+encodeURIComponent(name)).then(d=>{
        if (request !== editRequest) return;
        var u = d && (d.user || (d.data && d.data.user));
        if (!u || u.username !== name) throw new Error('成员信息不匹配，请刷新后重试。');
        editingUsername = u.username;
        document.getElementById('editUserName').textContent=u.username;
        var roleEl = document.getElementById('editRole');
        if (roleEl) roleEl.value = u.role || 'user';
        document.getElementById('editAllModules').checked = u.allowed_modules&&u.allowed_modules.indexOf('*')>=0;
        MODULE_IDS.forEach(function(id){
            var cb=document.querySelector('#editModulesList input[value="'+id+'"]');
            if(cb) cb.checked = u.allowed_modules&&(u.allowed_modules.indexOf('*')>=0||u.allowed_modules.indexOf(id)>=0);
        });
        var scopes = u.allowed_scopes||[];
        document.querySelectorAll('#editScopesList .edit-scope-cb').forEach(function(cb){
            cb.checked = scopes.indexOf(cb.value) >= 0;
        });
        document.getElementById('editDisabled').checked=!!u.disabled;
        syncEditRolePanels();
        document.getElementById('editUserModal').classList.remove('is-hidden');
    }).catch(err => {
        if (request === editRequest) PortalUI.notify(err.message, 'error');
    });
}
document.getElementById('editRole').onchange = syncEditRolePanels;
document.getElementById('editAllModules').onchange=function(){
    document.querySelectorAll('#editModulesList input').forEach(function(cb){ cb.checked=this.checked; }.bind(this));
};
function saveEditUser(){
    if(!editingUsername) return;
    var role = (document.getElementById('editRole')||{}).value || 'user';
    var allCb = document.getElementById('editAllModules');
    var listCbs = document.querySelectorAll('#editModulesList input');
    var allowed = role === 'user'
      ? (allCb.checked ? ['*'] : Array.from(listCbs).filter(function(c){ return c.checked; }).map(function(c){ return c.value; }))
      : ['*'];
    var disabled = document.getElementById('editDisabled').checked;
    var scopes = role === 'user'
      ? Array.from(document.querySelectorAll('#editScopesList .edit-scope-cb:checked')).map(function(c){ return c.value; })
      : [];
    const name = editingUsername;
    accountWrite('update', {username: name, role, allowed_modules: allowed, allowed_scopes: scopes, disabled},
        '已保存', document.querySelector('#editUserModal .pm-btn--primary')).then(ok => {
        if (ok && editingUsername === name) document.getElementById('editUserModal').classList.add('is-hidden');
    });
}
function toggleUser(name, disable){
    return accountWrite('update', {username: name, disabled: disable}, disable ? '已停用' : '已启用');
}
async function deleteUser(name){
    if (!await PortalUI.confirmAction({title: '删除用户', message: '删除后无法恢复该账号。', action: '删除',
        details: {'用户名': name}})) return;
    return accountWrite('delete/' + encodeURIComponent(name), null, '已删除');
}
(function(){
    var list=document.getElementById('editModulesList');
    var html = '';
    MODULE_GROUPS.forEach(function(group){
      var ids = (group.ids || []).filter(function(id){ return MODULE_IDS.indexOf(id) >= 0; });
      if (!ids.length) return;
      html += '<div class="perm-module-group"><strong>'+group.title+'</strong><div class="perm-module-group-items">';
      ids.forEach(function(id){
        html += '<label class="perm-check"><input type="checkbox" value="'+id+'" class="edit-mod-cb"> <span>'+(MODULE_NAMES[id]||id)+'</span></label>';
      });
      html += '</div></div>';
    });
    var grouped = {};
    MODULE_GROUPS.forEach(function(g){ (g.ids||[]).forEach(function(id){ grouped[id]=1; }); });
    var orphan = MODULE_IDS.filter(function(id){ return !grouped[id]; });
    if (orphan.length) {
      html += '<div class="perm-module-group"><strong>其他</strong><div class="perm-module-group-items">';
      orphan.forEach(function(id){
        html += '<label class="perm-check"><input type="checkbox" value="'+id+'" class="edit-mod-cb"> <span>'+(MODULE_NAMES[id]||id)+'</span></label>';
      });
      html += '</div></div>';
    }
    list.innerHTML = html;
    document.querySelectorAll('#editModulesList input').forEach(function(cb){
        cb.addEventListener('change', function(){ if(!this.checked) document.getElementById('editAllModules').checked=false; });
    });
    var scopesWrap = document.getElementById('editScopesList');
    SCOPE_IDS.forEach(function(id){
        var label=document.createElement('label');
        label.className='perm-check perm-check--scope';
        label.innerHTML='<input type="checkbox" value="'+id+'" class="edit-scope-cb"> <span><b>'+(SCOPE_NAMES[id]||id)+'</b><em>'+(SCOPE_HINTS[id]||'')+'</em></span>';
        scopesWrap.appendChild(label);
    });
})();
</script>
<script src="/static/admin/accounts.js?v=20261230-2"></script>
<style>
.studio-hint{margin:.25rem 0 0;font-size:12px;color:#667085;line-height:1.45}
.perm-module-grid{display:flex;flex-direction:column;gap:12px}
.perm-module-group{border:1px solid #e5eaf3;border-radius:10px;padding:10px 12px;background:#fafbfc}
.perm-module-group>strong{display:block;margin-bottom:8px;font-size:12px;color:#475467}
.perm-module-group-items{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:6px 12px}
.perm-check{display:flex;align-items:flex-start;gap:8px;font-size:13px;color:#1f2a37;cursor:pointer}
.perm-check input{margin-top:2px}
.perm-scope-list{display:flex;flex-direction:column;gap:8px;margin-top:8px}
.perm-check--scope span{display:flex;flex-direction:column;gap:2px}
.perm-check--scope b{font-weight:600}
.perm-check--scope em{font-style:normal;font-size:12px;color:#667085}
@media(max-width:720px){.perm-module-group-items{grid-template-columns:1fr}}
</style>
'''


def render_users_page(password_min: int) -> str:
    import json

    from flask import session

    from services.authz import ADMIN_MODULES

    module_ids = json.dumps([m[0] for m in ADMIN_MODULES if m[0] != "user_management"])
    module_names = json.dumps(
        dict((m[0], m[1]) for m in ADMIN_MODULES if m[0] != "user_management")
    )
    current_user = json.dumps(str(session.get("user") or "")).replace("<", r"\u003c")
    return (
        USERS_PAGE.replace("{{PASSWORD_MIN}}", str(password_min))
        .replace("{{MODULE_IDS}}", module_ids)
        .replace("{{MODULE_NAMES}}", module_names)
        .replace("{{CURRENT_USER}}", current_user)
    )
