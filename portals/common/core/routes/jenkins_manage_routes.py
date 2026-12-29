# -*- coding: utf-8 -*-
"""管理中心 - Jenkins 管理：环境检查、一键部署、多实例启动/停止/删除"""

import os
import html
from flask import Blueprint, request, jsonify, render_template_string
from services.authz import admin_required, admin_required_any, has_scope
from models.data import log_audit
from services import jenkins_manager as jm
from services.unity_version_service import detect_local_unity_installations
from routes.admin_routes import _admin_layout
from routes.jenkins_manage_views import _jenkins_manage_html, _jenkins_edit_html, _colorize_jenkins_log

try:
    from flask_wtf.csrf import generate_csrf
except ImportError:
    generate_csrf = lambda: ''

bp = Blueprint('jenkins_manage_routes', __name__, url_prefix='')

_JM_CSS = '<link rel="stylesheet" href="/static/admin/jenkins_manage.css?v=20261030-jm4">'


def _jm_layout(content: str, title: str):
    return _admin_layout(
        f'<div class="jm-page">{content}</div>',
        title,
        back_href='/admin/jenkins' if title != 'Jenkins 管理' else '/admin',
        extra_css=_JM_CSS,
    )


def _instance_error(title, message):
    return _jm_layout(
        f'<p role="alert" style="color:#cf1322">{html.escape(message)}</p>'
        '<a class="pm-btn" href="/admin/jenkins">返回 Jenkins 管理</a>', title)


@bp.route('/admin/jenkins')
@admin_required('jenkins')
def jenkins_manage_page():
    """Jenkins 管理页：环境检查、部署、实例列表、启动表单。"""
    env = jm.env_check()
    script_mac = jm.deploy_env_script('mac')
    script_win = jm.deploy_env_script('windows')
    content = _jenkins_manage_html(env, script_mac, script_win)
    return _jm_layout(content, 'Jenkins 管理')


@bp.route('/admin/unity-versions')
@admin_required('jenkins')
def unity_versions_manage_page():
    """兼容旧链接：跳转到 Jenkins 管理内的 Unity 版本库模块。"""
    from flask import redirect
    return redirect('/admin/jenkins#unity-catalog', code=302)



@bp.route('/api/jenkins-manage/check-port')
@admin_required('jenkins')
def api_check_port():
    port = request.args.get('port', '').strip()
    ok, msg = jm.check_port(port)
    return jsonify({'ok': ok, 'message': msg})



@bp.route('/api/jenkins-manage/validate-git', methods=['GET', 'POST'])
@admin_required_any('jenkins', 'projects')
def api_validate_git():
    """校验 Git 工作目录、仓库 URL、SSH 密钥路径，用于保存前检测。"""
    if request.method == 'POST':
        data = request.get_json() or {}
    else:
        data = request.args
    git_url = (data.get('git_url') or '').strip()
    git_workspace = (data.get('git_workspace') or '').strip()
    git_ssh_key_path = (data.get('git_ssh_key_path') or '').strip()
    ok, errors = jm.validate_git_config(git_url, git_workspace, git_ssh_key_path)
    return jsonify({'ok': ok, 'errors': errors})



@bp.route('/api/jenkins-manage/detect-unity')
@admin_required('jenkins')
def api_detect_unity():
    versions = detect_local_unity_installations()
    return jsonify({'success': True, 'versions': versions})


@bp.route('/api/jenkins-manage/unity-catalog')
@admin_required_any('jenkins', 'build', 'projects')
def api_unity_catalog_list():
    from services.unity_version_catalog_service import list_entries
    active_only = request.args.get('active_only', '').strip() in ('1', 'true', 'yes')
    category = (request.args.get('category') or '').strip() or None
    entries, categories = list_entries(active_only=active_only, category=category)
    return jsonify({'success': True, 'entries': entries, 'categories': categories})


@bp.route('/api/jenkins-manage/unity-catalog', methods=['POST'])
@admin_required('jenkins')
def api_unity_catalog_create():
    if not has_scope('jenkins.manage'):
        return jsonify({'success': False, 'error': '无权限管理 Unity 版本库'}), 403
    from services.unity_version_catalog_service import create_entry, STATUS_ACTIVE, STATUS_INACTIVE
    data = request.get_json() or {}
    status = (data.get('status') or STATUS_ACTIVE).strip()
    if status not in (STATUS_ACTIVE, STATUS_INACTIVE):
        status = STATUS_ACTIVE
    entry, err = create_entry(
        data.get('version'),
        path=data.get('path'),
        category=data.get('category'),
        status=status,
        note=data.get('note'),
    )
    if err:
        return jsonify({'success': False, 'error': err}), 400
    log_audit('unity_catalog_create', '新增 Unity 版本 %s' % entry.get('version'))
    return jsonify({'success': True, 'entry': entry})


@bp.route('/api/jenkins-manage/unity-catalog/<entry_id>', methods=['PUT'])
@admin_required('jenkins')
def api_unity_catalog_update(entry_id):
    if not has_scope('jenkins.manage'):
        return jsonify({'success': False, 'error': '无权限管理 Unity 版本库'}), 403
    from services.unity_version_catalog_service import update_entry
    data = request.get_json() or {}
    fields = {}
    for key in ('version', 'path', 'category', 'status', 'note'):
        if key in data:
            fields[key] = data.get(key)
    entry, err = update_entry(entry_id, fields)
    if err:
        return jsonify({'success': False, 'error': err}), 400
    log_audit('unity_catalog_update', '更新 Unity 版本 %s' % entry.get('version'))
    return jsonify({'success': True, 'entry': entry})


@bp.route('/api/jenkins-manage/unity-catalog/import-detected', methods=['POST'])
@admin_required('jenkins')
def api_unity_catalog_import_detected():
    if not has_scope('jenkins.manage'):
        return jsonify({'success': False, 'error': '无权限管理 Unity 版本库'}), 403
    from services.unity_version_catalog_service import import_detected_entries
    data = request.get_json() or {}
    as_active = str(data.get('as_active', True)).lower() not in ('0', 'false', 'no')
    added, detected = import_detected_entries(as_active=as_active)
    log_audit('unity_catalog_import', '从本机检测导入 Unity 版本 %d 条' % len(added))
    return jsonify({
        'success': True,
        'added_count': len(added),
        'detected_count': len(detected),
        'entries': added,
    })

@bp.route('/api/jenkins-manage/start', methods=['POST'])
@admin_required('jenkins')
def api_start_jenkins():
    data = request.get_json() or {}
    if not has_scope('jenkins.manage'):
        return jsonify({'success': False, 'error': '无权限启动 Jenkins 实例'}), 403
    port = data.get('port')
    if port is None:
        return jsonify({'success': False, 'error': '缺少 port'})
    from flask import session
    started_by = session.get('user') or request.remote_addr or ''
    task_name = (data.get('task_name') or '').strip()
    feishu_webhook = (data.get('feishu_webhook') or '').strip()
    dingtalk_webhook = (data.get('dingtalk_webhook') or '').strip()
    wecom_webhook = (data.get('wecom_webhook') or '').strip()
    instance_type = (data.get('instance_type') or 'general').strip()
    success, instance_id, err = jm.start_jenkins(
        int(port),
        started_by,
        task_name=task_name,
        feishu_webhook=feishu_webhook,
        dingtalk_webhook=dingtalk_webhook,
        wecom_webhook=wecom_webhook,
        instance_type=instance_type,
    )
    if success:
        log_audit('jenkins_start', '启动 Jenkins 实例 %s 端口 %s' % (instance_id, port))
        return jsonify({'success': True, 'instance_id': instance_id})
    return jsonify({'success': False, 'error': err or '启动失败'})


@bp.route('/api/jenkins-manage/start-instance', methods=['POST'])
@admin_required('jenkins')
def api_start_instance():
    """启动已存在且已停止的 Jenkins 实例。"""
    data = request.get_json() or {}
    if not has_scope('jenkins.manage'):
        return jsonify({'success': False, 'error': '无权限启动 Jenkins 实例'}), 403
    instance_id = (data.get('instance_id') or '').strip()
    if not instance_id:
        return jsonify({'success': False, 'error': '缺少 instance_id'})
    from flask import session
    started_by = session.get('user') or request.remote_addr or ''
    success, err = jm.start_existing_jenkins(instance_id, started_by=started_by)
    if success:
        log_audit('jenkins_start_instance', '启动已有 Jenkins 实例 %s' % instance_id)
        return jsonify({'success': True})
    return jsonify({'success': False, 'error': err or '启动失败'})


@bp.route('/api/jenkins-manage/stop', methods=['POST'])
@admin_required('jenkins')
def api_stop_jenkins():
    data = request.get_json() or {}
    if not has_scope('jenkins.manage'):
        return jsonify({'success': False, 'error': '无权限停止 Jenkins 实例'}), 403
    success, err = jm.stop_jenkins(instance_id=data.get('instance_id'), port=data.get('port'))
    if success:
        log_audit('jenkins_stop', '停止 Jenkins 实例 %s' % (data.get('instance_id') or data.get('port')))
        return jsonify({'success': True})
    return jsonify({'success': False, 'error': err})


@bp.route('/api/jenkins-manage/delete', methods=['POST'])
@admin_required('jenkins')
def api_delete_jenkins():
    from models.data import get_system_config, get_approved_approval
    data = request.get_json() or {}
    if not has_scope('jenkins.manage'):
        return jsonify({'success': False, 'error': '无权限删除 Jenkins 实例'}), 403
    instance_id = (data.get('instance_id') or '').strip()
    port = data.get('port')
    target_id = instance_id if instance_id else ('port:%s' % (port or ''))
    if str(get_system_config('REQUIRE_APPROVAL_FOR_DELETE') or '').lower() in ('true', '1', 'yes'):
        if not get_approved_approval('delete_jenkins', target_id):
            return jsonify({'success': False, 'error': '删除 Jenkins 实例需先提交审批并通过。请至 审批管理 发起「删除 Jenkins 实例」申请，目标 ID 填写：' + target_id}), 403
    success, err = jm.delete_jenkins_instance(instance_id=instance_id or None, port=port)
    if success:
        log_audit('jenkins_delete', '删除 Jenkins 实例 %s' % (data.get('instance_id') or data.get('port')))
        return jsonify({'success': True})
    return jsonify({'success': False, 'error': err})


@bp.route('/api/jenkins-manage/instance')
@admin_required_any('jenkins', 'build')
def api_get_instance():
    """获取单个实例详情，供编辑页与构建页选择实例后使用；仅开构建管理也可调用。"""
    instance_id = request.args.get('instance_id', '').strip()
    if not instance_id:
        return jsonify({'success': False, 'error': '缺少 instance_id'}), 400
    inst = jm.get_instance_by_id(instance_id)
    if not inst:
        return jsonify({'success': False, 'error': '未找到该实例'}), 404
    instances = jm.list_instances()
    for i in instances:
        if i.get('id') == instance_id:
            return jsonify({'success': True, 'instance': i})
    return jsonify({'success': False, 'error': '未找到该实例'}), 404


@bp.route('/api/jenkins-manage/update', methods=['POST'])
@admin_required('jenkins')
def api_update_instance():
    """更新实例的 task_name 与通知 Webhook。"""
    data = request.get_json() or {}
    instance_id = (data.get('instance_id') or '').strip()
    if not instance_id:
        return jsonify({'success': False, 'error': '缺少 instance_id'})
    success, err = jm.update_instance(
        instance_id,
        task_name=data.get('task_name'),
        feishu_webhook=data.get('feishu_webhook'),
        dingtalk_webhook=data.get('dingtalk_webhook'),
        wecom_webhook=data.get('wecom_webhook'),
    )
    if success:
        log_audit('jenkins_update', '更新 Jenkins 实例 %s' % instance_id)
        return jsonify({'success': True})
    return jsonify({'success': False, 'error': err or '更新失败'})


@bp.route('/api/jenkins-manage/sync-job', methods=['POST'])
@admin_required('jenkins')
def api_sync_job():
    """按项目 build_config（可选 project_id）同步 Jenkins 任务 config.xml。"""
    data = request.get_json() or {}
    instance_id = (data.get('instance_id') or '').strip()
    project_id = (data.get('project_id') or '').strip()
    if not instance_id:
        return jsonify({'success': False, 'error': '缺少 instance_id'})
    if jm.sync_instance_job_config(instance_id, project_id=project_id):
        jm.refresh_instance_env_and_scripts(instance_id)
        return jsonify({'success': True})
    return jsonify({'success': False, 'error': '同步失败（实例不存在或目录不可写）'})


@bp.route('/admin/jenkins/edit')
@admin_required('jenkins')
def jenkins_edit_page():
    """编辑实例：任务名与多渠道通知 Webhook。"""
    instance_id = request.args.get('instance_id', '').strip()
    if not instance_id:
        return _instance_error('编辑实例', '缺少实例编号，请重新选择。')
    inst = jm.get_instance_by_id(instance_id)
    if not inst:
        return _instance_error('编辑实例', '未找到该实例，请重新选择。')
    content = _jenkins_edit_html(instance_id, inst)
    return _jm_layout(content, '编辑 Jenkins 实例')



@bp.route('/admin/jenkins/instance-log')
@admin_required('jenkins')
def instance_log_page():
    """查看指定 Jenkins 实例的运行日志（stdout/stderr），便于出问题时定位。"""
    instance_id = request.args.get('instance_id', '').strip()
    if not instance_id:
        return _instance_error('Jenkins 运行日志', '缺少实例编号，请重新选择。')
    inst = jm.get_instance_by_id(instance_id)
    if not inst:
        return _instance_error('Jenkins 运行日志', '未找到该实例，请重新选择。')
    jenkins_home = jm.resolve_jenkins_home(inst)
    if not jenkins_home or not os.path.isdir(jenkins_home):
        return _jm_layout(
            '<p role="alert" style="color:#cf1322">实例目录不存在：%s</p>' % html.escape(jenkins_home or '(空)'),
            'Jenkins 运行日志',
        )
    jm.refresh_instance_env_and_scripts(instance_id)
    scripts_dir = os.path.join(jenkins_home, 'scripts')
    if os.path.isdir(scripts_dir):
        for name in ('jenkins_send_notify.sh',):
            p = os.path.join(scripts_dir, name)
            if os.path.isfile(p):
                try:
                    os.chmod(p, 0o755)
                except Exception:
                    pass
    log_path = os.path.join(jenkins_home, 'logs', 'jenkins.log')
    if not os.path.isfile(log_path):
        return _jm_layout(
            '<div class="jm-log-shell"><div class="jm-log-meta"><span>实例 %s · 端口 %s</span>'
            '<a href="/admin/jenkins">返回 Jenkins 管理</a></div>'
            '<pre class="jm-log-body">暂无运行日志（可能尚未启动或日志未生成）</pre></div>'
            % (html.escape(instance_id), html.escape(str(inst.get('port', '')))),
            'Jenkins 运行日志',
        )
    try:
        with open(log_path, 'r', encoding='utf-8', errors='replace') as f:
            content = f.read()
    except Exception as e:
        return _jm_layout(
            '<p role="alert" style="color:#cf1322">读取失败，%s</p>' % html.escape(str(e)),
            'Jenkins 运行日志',
        )
    max_chars = 512 * 1024
    truncated = False
    if len(content) > max_chars:
        content = content[-max_chars:]
        truncated = True
    colored = _colorize_jenkins_log(content)
    note = '（仅显示最后 %d 字节）' % max_chars if truncated else ''
    page = (
        '<header class="pm-page-head"><div class="pm-page-head-copy"><div>'
        '<h1>Jenkins 运行日志</h1>'
        '<p>实例 %s · 端口 %s %s</p></div></div>'
        '<div class="pm-page-head-actions">'
        '<a class="pm-btn" href="/admin/jenkins">返回列表</a>'
        '<a class="pm-btn" href="/admin/jenkins/edit?instance_id=%s">编辑实例</a>'
        '<a class="pm-btn pm-btn--primary" href="/admin/jenkins/instance-log?instance_id=%s">刷新</a>'
        '</div></header>'
        '<div class="jm-log-shell"><div class="jm-log-meta">'
        '<span>深色终端视图 · ERROR 红 / WARN 黄 / INFO 蓝</span>'
        '<a href="/admin/jenkins">返回 Jenkins 管理</a></div>'
        '<pre class="jm-log-body">%s</pre></div>'
    ) % (
        html.escape(instance_id),
        html.escape(str(inst.get('port', ''))),
        note,
        html.escape(instance_id),
        html.escape(instance_id),
        colored,
    )
    return _jm_layout(page, 'Jenkins 运行日志')


@bp.route('/api/jenkins-manage/list')
@admin_required_any('jenkins', 'build')
def api_list_instances():
    """实例列表：Jenkins 管理页与构建页共用；仅开构建管理权限也可拉取已启动的实例以选择打包。"""
    instances = jm.list_instances()
    return jsonify({'instances': instances})


@bp.route('/api/jenkins-manage/list-available')
@admin_required_any('jenkins', 'build')
def api_list_available_instances():
    """返回运行中的 Jenkins 实例；默认排除正在构建的实例，include_instance_id 可强制包含（用于构建中回页）。"""
    from services import jenkins as jenkins_svc
    include_ids = set()
    for raw in request.args.getlist('include_instance_id'):
        for part in str(raw or '').split(','):
            part = part.strip()
            if part:
                include_ids.add(part)
    instance_type_filter = (request.args.get('instance_type') or '').strip().lower()
    if instance_type_filter not in ('general', 'commercial'):
        instance_type_filter = ''
    instances = jm.list_instances()
    available = []
    seen = set()
    for inst in instances:
        iid = inst.get('id') or ''
        itype = (inst.get('instance_type') or 'general').strip().lower()
        if instance_type_filter and itype != instance_type_filter:
            continue
        url = jm.get_jenkins_url_for_instance(instance_id=iid)
        bdir = jm.get_builds_dir_for_instance(instance_id=iid)
        if not url or not bdir:
            continue
        status = (inst.get('status') or 'stopped').strip().lower()
        reachable = False
        health_message = ''
        building = False
        if status == 'running':
            try:
                st = jenkins_svc.fetch_jenkins_status(base_url=url, builds_dir=bdir, instance_id=iid)
                reachable = bool(st.get('ok'))
                health_message = st.get('message') or ''
                building = bool(st.get('building'))
                if reachable and building and iid not in include_ids:
                    continue
            except Exception as exc:
                health_message = str(exc)
        else:
            health_message = '实例已停止，选择后触发构建将尝试自动启动'
        row = dict(inst)
        row['reachable'] = reachable
        row['health_message'] = health_message
        available.append(row)
        seen.add(iid)
    for inst in instances:
        iid = inst.get('id') or ''
        if iid in include_ids and iid not in seen:
            itype = (inst.get('instance_type') or 'general').strip().lower()
            if instance_type_filter and itype != instance_type_filter:
                continue
            row = dict(inst)
            row['reachable'] = False
            row['health_message'] = '强制包含（健康检查未通过）'
            available.append(row)
            seen.add(iid)
    return jsonify({'instances': available})


@bp.route('/api/jenkins-manage/env-check')
@admin_required('jenkins')
def api_env_check():
    return jsonify(jm.env_check())


@bp.route('/api/jenkins-manage/deploy-env', methods=['POST'])
@admin_required('jenkins')
def api_deploy_env():
    if not has_scope('jenkins.manage'):
        return jsonify({'success': False, 'error': '无权限执行环境部署'}), 403
    from config import Config
    from datetime import datetime
    log_dir = Config.LOG_DIR
    os.makedirs(log_dir, exist_ok=True)
    log_path = os.path.join(log_dir, 'jenkins_deploy_%s.log' % datetime.now().strftime('%Y%m%d_%H%M%S'))
    jm.run_deploy_env(log_path)
    return jsonify({'log_path': os.path.basename(log_path)})


@bp.route('/api/jenkins-manage/deploy-log')
@admin_required('jenkins')
def api_deploy_log():
    from config import Config
    name = request.args.get('path', '').strip()
    if not name or '..' in name or not name.startswith('jenkins_deploy'):
        return '', 400
    log_dir = Config.LOG_DIR
    path = os.path.join(log_dir, os.path.basename(name))
    if not os.path.abspath(path).startswith(os.path.abspath(log_dir)):
        return '', 403
    if not os.path.isfile(path):
        return '日志文件尚未生成', 200
    with open(path, 'r', encoding='utf-8', errors='ignore') as f:
        return f.read()
