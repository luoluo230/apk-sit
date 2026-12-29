"""Render the Jenkins management page and escaped log lines."""
import html
import json


def _unity_catalog_module_html():
    return '''
    <div id="unity-catalog" class="studio-config-panel scroll-mt-4">
        <div class="studio-section-head">
            <h3>Unity 版本库</h3>
            <div class="flex flex-wrap gap-2">
                <button type="button" id="uvBtnReload" class="pm-btn pm-btn--compact">刷新列表</button>
                <button type="button" id="uvBtnImportDetect" class="pm-btn pm-btn--compact">从本机检测导入</button>
                <button type="button" id="uvBtnAdd" class="pm-btn pm-btn--compact pm-btn--primary">新增版本</button>
            </div>
        </div>
        <p class="text-xs text-gray-500">维护全局 Unity 版本。构建参数与版本编辑下拉仅展示<strong>有效</strong>项。</p>
        <div class="flex flex-wrap gap-2 mb-3 text-sm">
            <label class="text-gray-600">状态</label>
            <select id="uvFilterStatus" class="border rounded px-2 py-1 text-xs">
                <option value="all">全部</option>
                <option value="active">仅有效</option>
                <option value="inactive">仅失效</option>
            </select>
            <label class="text-gray-600 ml-2">分类</label>
            <select id="uvFilterCategory" class="border rounded px-2 py-1 text-xs min-w-[120px]"><option value="">全部分类</option></select>
        </div>
        <div id="uvCatalogListStatus" class="text-sm text-gray-500">加载中…</div>
        <div class="pm-table-panel overflow-x-auto">
            <table class="pm-table">
                <thead>
                    <tr>
                        <th>版本号</th><th>分类</th><th>状态</th><th>备注</th><th>安装路径</th><th>操作</th>
                    </tr>
                </thead>
                <tbody id="uvCatalogTableBody"><tr><td colspan="6">加载中…</td></tr></tbody>
            </table>
        </div>
        <div id="uvFormPanel" class="is-hidden studio-config-panel">
            <h3 id="uvFormTitle">新增 Unity 版本</h3>
            <input type="hidden" id="uvFormEntryId">
            <div class="grid grid-cols-1 md:grid-cols-2 gap-3 text-sm">
                <div><label class="block text-gray-600 mb-1">版本号</label><input id="uvFormVersion" class="border rounded px-2 py-1.5 w-full font-mono text-xs" placeholder="6000.3.15f1"></div>
                <div><label class="block text-gray-600 mb-1">分类</label><input id="uvFormCategory" list="uvCategoryDatalist" class="border rounded px-2 py-1.5 w-full text-xs" placeholder="如 Unity6、Unity2022"><datalist id="uvCategoryDatalist"></datalist></div>
                <div><label class="block text-gray-600 mb-1">状态</label><select id="uvFormStatus" class="border rounded px-2 py-1.5 w-full text-xs"><option value="active">有效</option><option value="inactive">失效</option></select></div>
                <div class="md:col-span-2"><label class="block text-gray-600 mb-1">安装路径（可选）</label><input id="uvFormPath" class="border rounded px-2 py-1.5 w-full text-xs" placeholder="留空则构建时自动探测"></div>
                <div class="md:col-span-2"><label class="block text-gray-600 mb-1">备注说明</label><textarea id="uvFormNote" rows="2" class="border rounded px-2 py-1.5 w-full text-xs" placeholder="用途、项目、注意事项等"></textarea></div>
            </div>
            <div id="uvFormStatusMsg" class="text-sm mt-2 text-gray-500"></div>
            <div class="flex gap-2">
                <button type="button" id="uvFormSave" class="pm-btn pm-btn--primary">保存</button>
                <button type="button" id="uvFormCancel" class="pm-btn">取消</button>
            </div>
        </div>
    </div>
    <script src="/static/admin/jenkins_unity_catalog.js?v=20260609"></script>
    '''


def _jenkins_manage_html(env, script_mac, script_win):
    java_ok = bool(env.get('java', {}).get('ok'))
    git_ok = bool(env.get('git', {}).get('ok'))
    war_ok = bool(env.get('war', {}).get('ok'))
    java_line = (
        '<span class="jm-status-ok">已安装</span> ' + (env.get('java', {}).get('version') or '')
        if java_ok else '<span class="jm-status-off">未安装或不可用</span>'
    )
    git_line = (
        '<span class="jm-status-ok">已安装</span> ' + (env.get('git', {}).get('version') or '')
        if git_ok else '<span class="jm-status-off">可选</span>'
    )
    war_line = (
        '<span class="jm-status-ok">已配置</span> ' + (env.get('war', {}).get('path') or '')
        if war_ok else
        '<span class="jm-link--danger">未配置</span>。可在 .env 设置 JENKINS_WAR_PATH，或放入 data/jenkins_instances/jenkins.war / jenkins-clone/jenkins.war'
    )
    return f'''<!-- apk-site-page: jenkins-manage-v20261030 -->
<section class="jm-page" data-jm-page>
<header class="pm-page-head">
  <div class="pm-page-head-copy"><div>
    <h1>打包机</h1>
    <p>日常管理 Jenkins 实例；环境与 Unity 版本按需切换。</p>
  </div></div>
  <div class="pm-page-head-actions">
    <button type="button" class="pm-btn pm-btn--primary" data-jm-goto="start">启动新实例</button>
  </div>
</header>
<nav id="jmQuickNav" class="jm-tabs" role="tablist" aria-label="打包机分区">
  <button type="button" class="jm-tab is-active" role="tab" aria-selected="true" data-jm-tab="list">实例列表</button>
  <button type="button" class="jm-tab" role="tab" aria-selected="false" data-jm-tab="start">启动新实例</button>
  <button type="button" class="jm-tab" role="tab" aria-selected="false" data-jm-tab="unity">Unity 版本库</button>
  <button type="button" class="jm-tab" role="tab" aria-selected="false" data-jm-tab="env">环境检查</button>
</nav>
<div class="jm-panel is-active" data-jm-panel="list" id="jm-list">
  <div class="studio-config-panel">
    <div class="studio-section-head">
      <h3>Jenkins 实例</h3>
      <p class="jm-hint">构建时选择实例执行打包，支持多实例并行。</p>
    </div>
    <div id="listFilterTabs" class="jm-filter-tabs">
      <button type="button" data-filter="all" class="pm-btn pm-btn--compact pm-btn--primary is-active" onclick="filterList('all')">全部</button>
      <button type="button" data-filter="general" class="pm-btn pm-btn--compact" onclick="filterList('general')">通用</button>
      <button type="button" data-filter="commercial" class="pm-btn pm-btn--compact" onclick="filterList('commercial')">商业</button>
    </div>
    <div class="pm-table-panel">
      <table class="pm-table">
        <thead><tr><th>类型</th><th>端口</th><th>任务名</th><th>状态</th><th>添加时间</th><th>添加人</th><th>启动时间</th><th>启动人</th><th>操作</th></tr></thead>
        <tbody id="jenkinsInstanceList"></tbody>
      </table>
    </div>
    <p id="instanceListMsg" class="jm-hint">加载中…</p>
  </div>
</div>
<div class="jm-panel" data-jm-panel="start" id="jm-start" hidden>
  <div class="studio-config-panel">
    <h3>启动新实例</h3>
    <div class="jm-start-core">
      <label class="jm-label">实例用途</label>
      <div class="jm-type-toggle" role="group" aria-label="实例用途">
        <button type="button" id="instanceTypeGeneral" class="is-active">通用 APK 打包</button>
        <button type="button" id="instanceTypeCommercial">商业热更发布</button>
      </div>
      <input type="hidden" id="newInstanceType" value="general">
      <p class="jm-hint">通用侧重安装包；商业侧重热更 Bundle。版本页「版本模式」需与用途一致。</p>
      <div class="jm-field-row">
        <div class="jm-field" style="flex:0 0 120px;min-width:120px">
          <label class="jm-label" for="newPort">端口</label>
          <input type="number" id="newPort" value="8080" min="1" max="65535">
        </div>
        <div class="jm-field">
          <label class="jm-label" for="newTaskName">任务名（可选）</label>
          <input type="text" id="newTaskName" placeholder="如 GomeKu" title="区分实例，并作为产物子目录名">
        </div>
        <div class="jm-field" style="flex:0 0 auto;display:flex;gap:8px;align-items:flex-end">
          <button type="button" id="btnCheckPort" class="pm-btn">检测端口</button>
          <button type="button" id="btnStartJenkins" class="pm-btn pm-btn--primary">启动 Jenkins</button>
        </div>
      </div>
      <p id="portCheckResult" class="jm-hint"></p>
      <p id="startResult" class="jm-hint"></p>
    </div>
    <details class="jm-advanced">
      <summary>构建完成通知（可选）</summary>
      <div class="jm-notify-grid">
        <div class="jm-notify-card">
          <h4>飞书</h4>
          <label class="jm-label" for="newFeishuWebhook">Webhook URL</label>
          <input type="url" id="newFeishuWebhook" placeholder="https://open.feishu.cn/open-apis/bot/v2/hook/xxx">
        </div>
        <div class="jm-notify-card">
          <h4>钉钉</h4>
          <label class="jm-label" for="newDingtalkWebhook">Webhook URL</label>
          <input type="url" id="newDingtalkWebhook" placeholder="https://oapi.dingtalk.com/robot/send?access_token=xxx">
        </div>
        <div class="jm-notify-card">
          <h4>企业微信</h4>
          <label class="jm-label" for="newWecomWebhook">Webhook URL</label>
          <input type="url" id="newWecomWebhook" placeholder="https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=xxx">
        </div>
      </div>
    </details>
  </div>
</div>
<div class="jm-panel" data-jm-panel="unity" id="unity-catalog-wrap" hidden>
{_unity_catalog_module_html()}
</div>
<div class="jm-panel" data-jm-panel="env" id="jm-env" hidden>
  <div class="studio-config-panel">
    <h3>环境检查</h3>
    <ul class="jm-env-list">
      <li><strong>Java</strong>：{java_line}</li>
      <li><strong>Git</strong>：{git_line}</li>
      <li><strong>Jenkins war</strong>：{war_line}</li>
    </ul>
    <div class="jm-env-actions">
      <p class="jm-hint">一键部署（Mac 尝试 brew install openjdk@17；Windows 请按说明手动安装）。</p>
      <button type="button" id="btnDeployEnv" class="pm-btn pm-btn--primary">执行部署并查看日志</button>
      <pre id="deployLog" class="jm-deploy-log is-hidden"></pre>
    </div>
    <details class="jm-advanced">
      <summary>Mac / Windows 手动部署说明</summary>
      <pre class="jm-script-pre">{script_mac.replace('<', '&lt;').replace('>', '&gt;')}</pre>
      <pre class="jm-script-pre">{script_win.replace('<', '&lt;').replace('>', '&gt;')}</pre>
    </details>
  </div>
</div>
</section>
<script src="/static/admin/jenkins_manage.js?v=20261030-jm4"></script>
'''


def _jenkins_edit_html(instance_id, inst):
    def _esc(v):
        return html.escape(str(v or ''), quote=True)

    def webhook_field(field_id, name):
        configured = bool(inst.get(name))
        label = '已配置，留空保留' if configured else '未配置，输入新地址'
        checked = '' if configured else ' hidden'
        return (
            f'<input type="url" autocomplete="off" id="{field_id}" data-hook="{name}" placeholder="{label}">'
            f'<label{checked}><input type="checkbox" id="{field_id}Clear"> 清除已保存的地址</label>'
        )

    itype = (inst.get('instance_type') or 'general').strip().lower()
    type_label = '商业热更发布' if itype == 'commercial' else '通用 APK 打包'
    return '''
<header class="pm-page-head">
  <div class="pm-page-head-copy"><div>
    <h1>编辑打包机实例</h1>
    <p>实例 ID: ''' + _esc(instance_id) + ''' · 端口 ''' + _esc(inst.get('port', '')) + ''' · ''' + type_label + '''</p>
  </div></div>
  <div class="pm-page-head-actions">
    <a class="pm-btn" href="/admin/jenkins">返回列表</a>
    <a class="pm-btn" href="/admin/jenkins/instance-log?instance_id=''' + _esc(instance_id) + '''">查看日志</a>
  </div>
</header>
<section class="studio-config-panel">
  <h3>实例属性</h3>
  <div class="jm-field-row">
    <div class="jm-field">
      <label class="jm-label" for="editTaskName">任务名</label>
      <input type="text" id="editTaskName" value="''' + _esc(inst.get('task_name')) + '''" placeholder="如 Gomoku">
      <p class="jm-hint">用于区分实例，并作为构建产物输出子目录名。</p>
    </div>
  </div>
  <h3 style="margin-top:20px">构建通知（可选）</h3>
  <p class="jm-hint">配置后，构建成功会向对应群机器人推送版本与下载链接。可只填其中一个或多个。</p>
  <div class="jm-notify-grid">
    <div class="jm-notify-card">
      <h4>飞书机器人</h4>
      <label class="jm-label" for="editFeishuWebhook">Webhook URL</label>
      ''' + webhook_field('editFeishuWebhook', 'feishu_webhook') + '''
    </div>
    <div class="jm-notify-card">
      <h4>钉钉机器人</h4>
      <label class="jm-label" for="editDingtalkWebhook">Webhook URL</label>
      ''' + webhook_field('editDingtalkWebhook', 'dingtalk_webhook') + '''
    </div>
    <div class="jm-notify-card">
      <h4>企业微信机器人</h4>
      <label class="jm-label" for="editWecomWebhook">Webhook URL</label>
      ''' + webhook_field('editWecomWebhook', 'wecom_webhook') + '''
    </div>
  </div>
  <p class="jm-hint">Git、APP_NAME、Unity 运行时参数请在「项目管理」中配置，构建时自动注入。</p>
  <div style="margin-top:16px;display:flex;gap:8px;align-items:center">
    <button type="button" id="btnSaveEdit" class="pm-btn pm-btn--primary">保存</button>
    <span id="editResult" role="status">点击「保存」后结果将显示在此处。</span>
  </div>
</section>
<script>
(function(){
var instanceId = ''' + json.dumps(instance_id) + ''';
function _jmHeaders(isJson){
  var t=document.querySelector('meta[name="csrf-token"]');
  var h={}; if(isJson) h['Content-Type']='application/json';
  if(t&&t.content) h['X-CSRFToken']=t.content; return h;
}
function setEditResult(msg, isError){
  var el=document.getElementById('editResult');
  if(!el) return;
  el.textContent=msg;
  el.style.color=isError?'#cf1322':'#389e0d';
}
function doSave(){
  setEditResult('保存中…', false);
  var payload={
    instance_id: instanceId,
    task_name: (document.getElementById('editTaskName').value||'').trim()
  };
  var fields = document.querySelectorAll('[data-hook]');
  for (var field of fields) {
    var clear = document.getElementById(field.id+'Clear').checked;
    var value = field.value.trim();
    if (clear && value) return setEditResult('请在替换和清除之间选择一项',true);
    if (value && !field.checkValidity()) return setEditResult('请填写有效的通知地址',true);
    if (clear || value) payload[field.dataset.hook] = clear ? '' : value;
  }
  btn.disabled=true;
  fetch('/api/jenkins-manage/update',{method:'POST',headers:_jmHeaders(true),credentials:'same-origin',body:JSON.stringify(payload)})
  .then(function(r){return r.json();})
  .then(function(d){
    if(!d || !d.success) return setEditResult((d&&d.error)||'保存失败',true);
    fields.forEach(function(input){
      var key = input.dataset.hook;
      if (!(key in payload)) return;
      var clear = document.getElementById(input.id+'Clear');
      clear.checked = false;
      clear.parentElement.hidden = !payload[key];
      input.value = '';
      input.placeholder = payload[key] ? '已配置，留空保留' : '未配置，输入新地址';
    });
    setEditResult('已保存',false);
  })
  .catch(function(){ setEditResult('请求失败',true); })
  .finally(function(){btn.disabled=false;});
}
var btn=document.getElementById('btnSaveEdit');
if(btn) btn.onclick=doSave;
})();
</script>
'''


def _colorize_jenkins_log(raw: str) -> str:
    """按行着色：ERROR/Exception 红、WARNING 黄、INFO 蓝、成功绿。"""
    import re

    lines_out = []
    for line in (raw or '').splitlines():
        esc = html.escape(line)
        low = line.lower()
        cls = ''
        if re.search(r'\b(error|exception|fatal|severe)\b', low) or 'traceback' in low or 'caused by:' in low:
            cls = 'jm-log-line--error'
        elif re.search(r'\b(warn(ing)?)\b', low):
            cls = 'jm-log-line--warn'
        elif re.search(r'\b(info|informational)\b', low):
            cls = 'jm-log-line--info'
        elif re.search(r'\b(success|started successfully|listening)\b', low):
            cls = 'jm-log-line--ok'
        if cls:
            lines_out.append('<span class="%s">%s</span>' % (cls, esc))
        else:
            lines_out.append(esc)
    return '\n'.join(lines_out)
