from __future__ import annotations
# -*- coding: utf-8 -*-
"""构建管理：历史、状态、日志、停止；支持多实例选择"""

import os
from flask import Blueprint, request, jsonify
from services.authz import admin_required_any, has_scope
from routes.build_access import build_denial, project_denial
from services.build_history_service import recorded_job
from models.data import log_audit, get_channel_by_id
from services import jenkins as jenkins_svc
from services import jenkins_manager as jm

# 阶段 ID -> 输出子目录（dev/test/release）
STAGE_OUTPUT_DIR = {'dev': 'dev', 'test': 'test', 'production': 'release'}


def _compute_stage_output_base(apk_root, channel_id, stage_id):
    """计算某渠道+阶段的 APK 输出目录：apk_root/渠道APK子目录/阶段目录"""
    channel = get_channel_by_id(channel_id) if channel_id else None
    apk_subdir = ((channel or {}).get('apk_subdir') or '').strip()
    stage_dir = STAGE_OUTPUT_DIR.get((stage_id or 'dev').strip(), 'dev')
    parts = [apk_root.rstrip('/')]
    if apk_subdir:
        parts.append(apk_subdir)
    parts.append(stage_dir)
    return os.path.join(*parts)


bp = Blueprint('build_routes', __name__, url_prefix='')


def _requested_instance_id():
    instance_id = None
    if request.is_json and request.get_json(silent=True):
        instance_id = (request.get_json() or {}).get('instance_id')
    if instance_id is None:
        instance_id = request.args.get('instance_id', '').strip() or None
    return str(instance_id or "").strip() or None


def _jenkins_context():
    """A live operation must never resolve an explicit stale ID to the default Jenkins."""
    instance_id = _requested_instance_id()
    if not instance_id:
        return (None, None, None)
    url = jm.get_jenkins_url_for_instance(instance_id=instance_id)
    bdir = jm.get_builds_dir_for_instance(instance_id=instance_id)
    if not url or not bdir:
        from flask import abort
        response = jsonify(ok=False, error="instance_not_found", message="构建实例已失效，请重新选择")
        response.status_code = 404
        abort(response)
    return (url, bdir, instance_id)


@bp.route('/api/build/history-by-version')
@admin_required_any('projects', 'build')
def build_history_by_version():
    """按 version_code 获取构建历史（含 Jenkins 实时状态）。"""
    version_id = (request.args.get('version_id') or '').strip()
    instance_id = (request.args.get('instance_id') or '').strip()
    project_id = (request.args.get('project_id') or '').strip()
    if not version_id:
        return jsonify({'ok': True, 'builds': []})
    from services.build_history_service import (
        builds_for_version_enriched, latest_build_for_version, version_project_candidates,
    )

    if not project_id:
        candidates = version_project_candidates(version_id, instance_id)
        if len(candidates) != 1:
            return jsonify({'ok': False, 'error': '请指定 project_id'}), 400
        project_id = candidates.pop()
    denial = project_denial(project_id)
    if denial:
        return denial
    builds = builds_for_version_enriched(version_id, instance_id=instance_id, project_id=project_id)
    latest = builds[0] if builds else latest_build_for_version(version_id, project_id, instance_id=instance_id)
    if latest and not builds:
        builds = [latest]
    return jsonify({'ok': True, 'builds': builds, 'recent': builds, 'latest': latest or {}})


@bp.route('/api/build/history-by-project')
@admin_required_any('projects', 'build')
def build_history_by_project():
    """按项目获取构建历史，按 version_name -> version_code 分组。"""
    project_id = (request.args.get('project_id') or '').strip()
    if not project_id:
        return jsonify({'ok': False, 'error': '缺少 project_id'}), 400
    from services.build_history_service import builds_grouped_by_project

    denial = project_denial(project_id)
    if denial:
        return denial
    return jsonify(builds_grouped_by_project(project_id))


@bp.route('/api/jenkins/status')
@admin_required_any('projects', 'build')
def jenkins_status():
    base_url, builds_dir, instance_id = _jenkins_context()
    if not (has_scope('build.view') or has_scope('build.trigger')):
        return jsonify({'error': '无权限查看构建状态'}), 403
    return jsonify(jenkins_svc.fetch_jenkins_status(base_url=base_url, builds_dir=builds_dir, instance_id=instance_id))


@bp.route('/api/build/<int:build_number>/finalize-apk', methods=['POST'])
@admin_required_any('projects', 'build')
def finalize_apk_after_build(build_number):
    """Jenkins SUCCESS 后补做 APK 本地落盘（防止流水线未执行 Step 4c）。"""
    if not has_scope('build.trigger'):
        return jsonify({'ok': False, 'error': '无权限'}), 403
    instance_id = _requested_instance_id()
    if not instance_id:
        return jsonify({'ok': False, 'error': '缺少 instance_id'}), 400
    denial = build_denial(instance_id, build_number, write=True)
    if denial:
        return denial
    _jenkins_context()
    try:
        from services.apk_artifact_service import finalize_apk_from_jenkins_build

        result = finalize_apk_from_jenkins_build(instance_id, build_number, job_name=recorded_job(instance_id, build_number))
        status = 200 if result.get('ok') else 400
        return jsonify(result), status
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 500


@bp.route('/api/build/<int:build_number>/status')
@admin_required_any('projects', 'build')
def build_status(build_number):
    instance_id = _requested_instance_id()
    if not (has_scope('build.view') or has_scope('build.trigger')):
        return jsonify({'error': '无权限查看构建状态'}), 403
    denial = build_denial(instance_id, build_number)
    if denial:
        return denial
    job = recorded_job(instance_id, build_number)
    base_url = jm.get_jenkins_url_for_instance(instance_id=instance_id)
    builds_dir = jm.get_builds_dir_for_instance(instance_id=instance_id, job_name=job)
    if not builds_dir or not base_url:
        return jsonify(error="构建实例不可用"), 404
    return jsonify(jenkins_svc.get_build_status(build_number, base_url=base_url, builds_dir=builds_dir,
                                                instance_id=instance_id, job_name=job, strict=True))


@bp.route('/api/build/log/<int:build_number>')
@admin_required_any('projects', 'build')
def build_log(build_number):
    from flask import make_response
    instance_id = _requested_instance_id()
    if not (has_scope('build.view') or has_scope('build.trigger')):
        return make_response('无权限查看构建日志', 403)
    denial = build_denial(instance_id, build_number)
    if denial:
        return denial
    job = recorded_job(instance_id, build_number)
    base_url = jm.get_jenkins_url_for_instance(instance_id=instance_id)
    builds_dir = jm.get_builds_dir_for_instance(instance_id=instance_id, job_name=job)
    if not builds_dir or not base_url:
        return make_response("构建实例不可用", 404)
    content = jenkins_svc.get_build_log_content(
        build_number, job_name=job,
        base_url=base_url,
        builds_dir=builds_dir,
        instance_id=instance_id,
    )
    resp = make_response(content)
    resp.headers['Content-Type'] = 'text/plain; charset=utf-8'
    resp.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate'
    resp.headers['Pragma'] = 'no-cache'
    return resp


@bp.route('/api/build/<int:build_number>/detail')
@admin_required_any('projects', 'build')
def build_detail(build_number):
    instance_id = _requested_instance_id()
    if not (has_scope('build.view') or has_scope('build.trigger')):
        return jsonify({'error': '无权限查看构建详情'}), 403
    if not instance_id:
        return jsonify({'error': '缺少 instance_id'}), 400
    version_id = (request.args.get('version_id') or '').strip()
    project_id = (request.args.get('project_id') or '').strip()
    from services.build_history_service import build_detail_enriched

    denial = build_denial(instance_id, build_number, project_id)
    if denial:
        return denial
    if not jm.get_builds_dir_for_instance(instance_id=instance_id, job_name=recorded_job(instance_id, build_number)):
        return jsonify({'error': '构建目录不可用'}), 404
    info = build_detail_enriched(instance_id, build_number, version_id=version_id, project_id=project_id)
    if info is None:
        return jsonify({'error': '构建不存在'}), 404
    return jsonify({'ok': True, 'build': info})


@bp.route('/api/build/<int:build_number>', methods=['DELETE'])
@admin_required_any('projects', 'build')
def delete_build_record_route(build_number):
    instance_id = _requested_instance_id()
    if not has_scope('build.trigger'):
        return jsonify({'success': False, 'error': '无权限删除构建记录'}), 403
    if not instance_id:
        return jsonify({'success': False, 'error': '缺少 instance_id'}), 400
    version_id = (request.args.get('version_id') or '').strip()
    project_id = (request.args.get('project_id') or '').strip()
    from services.build_history_service import delete_build

    denial = build_denial(instance_id, build_number, project_id, write=True)
    if denial:
        return denial
    ok, err = delete_build(instance_id, build_number, version_id=version_id, project_id=project_id)
    if not ok:
        return jsonify({'success': False, 'error': err or '删除失败'}), 400
    return jsonify({'success': True})


@bp.route('/api/build/<int:build_number>/stop', methods=['POST'])
@admin_required_any('projects', 'build')
def stop_build(build_number):
    instance_id = _requested_instance_id()
    if not has_scope('build.trigger'):
        return jsonify({'success': False, 'error': '无权限停止构建'}), 403
    denial = build_denial(instance_id, build_number, write=True)
    if denial:
        return denial
    base_url, builds_dir, _ = _jenkins_context()
    if not base_url:
        return jsonify(error="构建实例不可用"), 404
    success, err = jenkins_svc.stop_build(build_number, base_url=base_url, builds_dir=builds_dir,
                                          instance_id=instance_id, job_name=recorded_job(instance_id, build_number))
    if success:
        try:
            from flask import session
            from services.build_history_service import mark_build_stopped

            mark_build_stopped(instance_id or '', build_number, session.get('user') or '')
        except Exception:
            pass
        log_audit('stop_build', f'已请求停止构建 #{build_number}')
        return jsonify({'success': True, 'message': '已请求停止构建'})
    return jsonify({'success': False, 'error': err or '停止失败'})


@bp.route('/api/build/records/batch-delete', methods=['POST'])
@admin_required_any('projects', 'build')
def batch_delete_build_records_api():
    if not has_scope('build.trigger'):
        return jsonify({'success': False, 'error': '无权限删除构建记录'}), 403
    data = request.get_json(silent=True) or {}
    project_id = (data.get('project_id') or '').strip()
    items = data.get('items') or []
    if not project_id:
        return jsonify({'success': False, 'error': '缺少 project_id'}), 400
    if not isinstance(items, list) or not items:
        return jsonify({'success': False, 'error': '请选择要删除的构建'}), 400
    from services.build_history_service import batch_delete_builds

    denial = project_denial(project_id, write=True)
    if denial:
        return denial
    deleted, err = batch_delete_builds(project_id, items)
    if err and deleted == 0:
        return jsonify({'success': False, 'error': err, 'deleted': deleted}), 400
    return jsonify({'success': True, 'deleted': deleted, 'error': err or ''})
