# -*- coding: utf-8 -*-
"""个人工作区：文件、图片、书签、账号密码（加密）"""

import os
import html
import base64
import hashlib
import uuid
from datetime import datetime
from functools import wraps

from flask import Blueprint, request, jsonify, session, send_file
from urllib.parse import quote, urlsplit

from services.ops.page_shell import _render_ops_page
from repositories.admin import personal_workspace as store

bp = Blueprint('workspace', __name__)


def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get('user'):
            return jsonify({'error': '请先登录'}), 401
        return f(*args, **kwargs)
    return decorated


def _current_username():
    return session.get('user') or ''


def _fernet_key():
    """从 SECRET_KEY 派生 Fernet 兼容的 32 字节 key"""
    from config import Config
    key = Config.get_secret_key() or 'default-secret-change-me'
    return base64.urlsafe_b64encode(hashlib.sha256(key.encode()).digest())


def _encrypt_password(plain):
    """加密密码，用于存储。需安装 cryptography: pip install cryptography"""
    try:
        from cryptography.fernet import Fernet
        f = Fernet(_fernet_key())
        return f.encrypt(plain.encode('utf-8')).decode('ascii')
    except ImportError:
        raise ValueError('请先安装 cryptography: pip install cryptography')
    except Exception as exc:
        raise ValueError('加密失败，未保存') from exc


def _decrypt_password(encrypted):
    """解密密码"""
    if not encrypted:
        return ''
    try:
        from cryptography.fernet import Fernet
        f = Fernet(_fernet_key())
        return f.decrypt(encrypted.encode('ascii')).decode('utf-8')
    except Exception as exc:
        raise ValueError("解密失败") from exc


def _delete_item(kind, item_id):
    status = store.remove(_current_username(), kind, item_id, request.headers.get("X-Note-Version"))
    if status == 409:
        return jsonify(error="笔记已更新，刷新后再操作"), status
    if status == 404:
        return jsonify(error="记录已不存在，请刷新"), status
    return jsonify(ok=True)


@bp.errorhandler(OSError)
def _storage_failure(_error):
    return jsonify(error="工作区读写失败，请稍后重试"), 503


# ---------- 页面 ----------
@bp.route('/workspace')
@login_required
def workspace_page():
    username = _current_username()
    content = f"""
    <section class="portal-stack personal-workspace">
        <header class="pm-page-head">
            <div>
                <h1>个人工作区</h1>
                <p>文件、笔记、书签、凭证 — 仅您可见</p>
            </div>
            <a href="/admin" class="pm-btn">返回首页</a>
        </header>
        <p id="wsFeedback" role="status"></p>
        {_workspace_content(username)}
    </section>"""
    return _render_ops_page(
        content, "个人工作区", active_page="workspace",
        extra_css='<link rel="stylesheet" href="/static/personal_workspace.css?v=20261230.3">',
        extra_js='<script src="/static/personal_workspace.js?v=20261230.3"></script>',
    )


def _workspace_content(username):
    tab = request.args.get('tab', 'notes')
    tabs = [
        ('notes', '工作笔记', _notes_section),
        ('files', '文件与图片', _files_section),
        ('bookmarks', '网站书签', _bookmarks_section),
        ('credentials', '账号密码', _credentials_section),
    ]
    if tab not in {item[0] for item in tabs}:
        tab = "notes"
    nav = ''.join(
        f'<a href="/workspace?tab={key}" class="ws-tab"'
        + (' aria-current="page"' if tab == key else '') + f'>{label}</a>'
        for key, label, section in tabs
    )
    body = next(section for key, _, section in tabs if key == tab)(username)
    return f'<nav class="portal-toolbar" aria-label="工作区分类">{nav}</nav><div class="ws-card portal-panel">{body}</div>'


def _files_section(username):
    d = store.directory(username)
    files = []
    if d and os.path.isdir(d):
        for fn in os.listdir(d):
            if not store.file_allowed(fn):
                continue
            fp = os.path.join(d, fn)
            if os.path.isfile(fp) and not os.path.islink(fp):
                size = os.path.getsize(fp)
                mtime = datetime.fromtimestamp(os.path.getmtime(fp)).strftime('%Y-%m-%d %H:%M')
                ext = os.path.splitext(fn)[1].lower()
                is_img = ext in ('.jpg', '.jpeg', '.png', '.gif', '.webp', '.bmp')
                files.append({'name': fn, 'size': size, 'mtime': mtime, 'is_image': is_img})
    files.sort(key=lambda x: x['mtime'], reverse=True)

    rows = ''.join(
        '<tr><td>'
        + ('<img src="/workspace/file/%s" alt="">' % quote(f['name']) if f.get('is_image') else '<span aria-label="文件">▤</span>')
        + '</td><td>' + html.escape(f['name']) + '</td>'
        '<td>' + _fmt_size(f['size']) + '</td>'
        '<td>' + html.escape(f['mtime']) + '</td>'
        '<td><a href="/workspace/file/' + quote(f['name']) + '?download=1">下载</a>'
        '<button type="button" class="ws-del-file" data-name="' + html.escape(f['name']) + '">删除</button></td></tr>'
        for f in files
    ) if files else '<tr><td colspan="5">暂无文件，可上传</td></tr>'

    return '''
    <h2>我的文件</h2>
    <form method="post" id="wsUploadForm">
        <input type="file" id="wsFileInput" name="file" multiple>
        <button type="submit" disabled class="pm-btn pm-btn--primary">上传</button>
    </form>
    <table class="pm-table">
        <thead><tr><th>预览</th><th>文件名</th><th>大小</th><th>修改时间</th><th>操作</th></tr></thead>
        <tbody>%s</tbody>
    </table>
    ''' % rows


def _fmt_size(n):
    if n < 1024:
        return str(n) + ' B'
    if n < 1024 * 1024:
        return '%.1f KB' % (n / 1024)
    return '%.1f MB' % (n / 1024 / 1024)


def _notes_section(username):
    """工作笔记：创建、编辑、删除"""
    items = store.read(username, "notes")
    items.sort(key=lambda x: x.get('updated_at', x.get('created_at', '')), reverse=True)
    cards = []
    for n in items:
        tid = html.escape(n.get('id', ''))
        title = html.escape((n.get('title') or '无标题')[:80])
        preview = html.escape((n.get('content') or '')[:120].replace('\n', ' '))
        updated = (n.get('updated_at') or n.get('created_at') or '')[:16]
        cards.append('''
        <div class="ws-note">
            <div class="ws-note-head">
                <h3>''' + title + '''</h3>
                <div class="portal-toolbar">
                    <a href="/workspace?tab=notes&edit=''' + tid + '''">编辑</a>
                    <button type="button" data-version="''' + html.escape(n.get("updated_at", "")) + '''" class="ws-del-note" data-id="''' + tid + '''">删除</button>
                </div>
            </div>
            <p>''' + preview + '''</p>
            <span>''' + html.escape(updated) + '''</span>
        </div>''')
    cards_html = '<div class="ws-notes">' + ''.join(cards) + '</div>' if cards else '<p>暂无工作笔记，请在上方创建</p>'
    edit_id = request.args.get('edit', '')
    edit_note = next((n for n in items if n.get('id') == edit_id), None) if edit_id else None
    if edit_id and not edit_note:
        return '<p role="alert">笔记已失效，请<a href="/workspace?tab=notes">重新选择</a></p>'
    form_title = html.escape(edit_note.get('title', '') if edit_note else '')
    form_content = html.escape(edit_note.get('content', '') if edit_note else '')
    form_html = '''
    <div class="ws-compose">
        <h3>''' + ('编辑笔记' if edit_note else '新建笔记') + '''</h3>
        <form method="post" data-version="''' + html.escape((edit_note or {}).get("updated_at", "")) + '''" id="wsNoteForm">
            <input type="hidden" name="id" value="''' + (html.escape(edit_id) if edit_id else '') + '''">
            <div><input type="text" name="title" maxlength="200" placeholder="标题" value="''' + form_title + '''" class="portal-field" required></div>
            <div><textarea maxlength="50000" name="content" placeholder="内容（支持多行）" rows="4" class="portal-field">''' + form_content + '''</textarea></div>
            <button type="submit" disabled class="pm-btn pm-btn--primary">''' + ('保存' if edit_note else '创建') + '''</button>
        </form>
    </div>
    '''
    return '''
    <div>
        <div>
            <h2>工作笔记</h2>
        </div>
        ''' + form_html + '''
        <h3>我的笔记</h3>
        ''' + cards_html + '''
    </div>
    '''


def _valid_link(url):
    try:
        parsed = urlsplit(url)
        return len(url) <= 500 and parsed.scheme in {"https", "http"} and bool(parsed.hostname)
    except ValueError:
        return False


def _bookmarks_section(username):
    items = store.read(username, "bookmarks")
    rows = ''.join(
        '<tr><td><a href="%s" target="_blank">%s</a></td>'
        '<td>%s</td>'
        '<td><button type="button" class="ws-del-bookmark" data-id="%s">删除</button></td></tr>' % (
            html.escape(item["url"]) if _valid_link(item.get("url", "")) else "#",
            html.escape((item.get('title') or item.get('url', ''))[:50]),
            html.escape((item.get('remark') or '')[:30]),
            html.escape(item.get('id', '')),
        )
        for item in items
    ) if items else '<tr><td colspan="3">暂无书签</td></tr>'

    return '''
    <h2>网站书签</h2>
    <form method="post" id="wsBookmarkForm">
        <div><label for="ws-title">标题</label><input id="ws-title" type="text" name="title" placeholder="网站名称" class="portal-field"></div>
        <div><label for="ws-url">网址</label><input id="ws-url" type="url" name="url" placeholder="https://..." class="portal-field" required></div>
        <div><label for="ws-remark">备注</label><input id="ws-remark" type="text" name="remark" placeholder="可选" class="portal-field"></div>
        <button type="submit" disabled class="pm-btn pm-btn--primary">添加</button>
    </form>
    <table class="pm-table">
        <thead><tr><th>标题/链接</th><th>备注</th><th>操作</th></tr></thead>
        <tbody>%s</tbody>
    </table>
    ''' % rows


def _credentials_section(username):
    items = store.read(username, "credentials")
    rows = ''.join(
        '<tr><td>%s</td><td>%s</td>'
        '<td><span>••••••••</span> <button type="button" class="ws-show-pwd" data-id="%s">显示</button></td>'
        '<td>%s</td>'
        '<td><button type="button" class="ws-del-cred" data-id="%s">删除</button></td></tr>' % (
            html.escape(item.get('title', '')[:30]),
            html.escape(item.get('username', '')[:20]),
            html.escape(item.get('id', '')),
            html.escape((item.get('remark') or '')[:20]),
            html.escape(item.get('id', '')),
        )
        for item in items
    ) if items else '<tr><td colspan="5">暂无记录</td></tr>'

    return '''
    <h2>账号密码</h2>
    <p>密码加密存储，仅您本人可查看。</p>
    <form method="post" id="wsCredForm">
        <div><label for="ws-title">名称</label><input id="ws-title" type="text" name="title" placeholder="如：公司邮箱" class="portal-field" required></div>
        <div><label for="ws-url">网址</label><input id="ws-url" type="url" name="url" placeholder="可选" class="portal-field"></div>
        <div><label for="ws-username">账号</label><input id="ws-username" type="text" name="username" placeholder="用户名" class="portal-field"></div>
        <div><label for="ws-password">密码</label><input id="ws-password" type="password" name="password" placeholder="密码" class="portal-field"></div>
        <div><label for="ws-remark">备注</label><input id="ws-remark" type="text" name="remark" placeholder="可选" class="portal-field"></div>
        <button type="submit" disabled class="pm-btn pm-btn--primary">添加</button>
    </form>
    <table class="pm-table">
        <thead><tr><th>名称</th><th>账号</th><th>密码</th><th>备注</th><th>操作</th></tr></thead>
        <tbody>%s</tbody>
    </table>
    ''' % rows


# ---------- API ----------
@bp.route('/workspace/upload', methods=['POST'])
@login_required
def workspace_upload():
    username = _current_username()
    d = store.directory(username)
    f = request.files.get("file")
    if not f or not store.file_allowed(f.filename):
        return jsonify(error="请选择有效文件，避免系统保留名称或特殊字符"), 400
    d.mkdir(parents=True, exist_ok=True)
    target = d / f.filename
    try:
        output = target.open("xb")
    except FileExistsError:
        return jsonify(error="同名文件已存在，请改名后上传"), 409
    try:
        with output:
            f.save(output)
    except Exception:
        target.unlink(missing_ok=True)
        raise
    return jsonify(ok=True, name=f.filename)


@bp.route('/workspace/file/<path:filename>', methods=['GET', 'HEAD', 'DELETE'])
@login_required
def workspace_file(filename):
    if not store.file_allowed(filename):
        return jsonify(error="文件不存在"), 404
    fp = store.directory(_current_username()) / filename
    if not fp.is_file() or fp.is_symlink() or fp.name not in os.listdir(fp.parent):
        return jsonify(error="文件不存在"), 404
    if request.method == "DELETE":
        fp.unlink()
        return jsonify(ok=True)
    fn = filename
    ext = os.path.splitext(fn)[1].lower()
    as_attach = request.args.get('download') == '1' or ext not in ('.jpg', '.jpeg', '.png', '.gif', '.webp', '.bmp')
    return send_file(fp, as_attachment=as_attach, download_name=fn)


# ---------- 书签 ----------
@bp.route('/workspace/bookmarks', methods=['POST'])
@login_required
def workspace_bookmarks_add():
    username = _current_username()
    data = request.get_json() or {}
    url = (data.get('url') or '').strip()
    if not _valid_link(url):
        return jsonify(error="请填写完整的 HTTP 或 HTTPS 网址"), 400
    bid = uuid.uuid4().hex[:12]
    store.append(username, "bookmarks", {
        'id': bid,
        'title': (data.get('title') or url)[:100],
        'url': url[:500],
        'remark': (data.get('remark') or '')[:200],
        'created_at': datetime.now().isoformat(),
    })
    return jsonify({'ok': True, 'id': bid})


@bp.route('/workspace/bookmarks/<bid>', methods=['DELETE'])
@login_required
def workspace_bookmarks_delete(bid):
    return _delete_item("bookmarks", bid)


# ---------- 账号密码 ----------
@bp.route('/workspace/credentials', methods=['POST'])
@login_required
def workspace_credentials_add():
    username = _current_username()
    data = request.get_json() or {}
    title = (data.get('title') or '').strip()
    if not title:
        return jsonify({'error': '请填写名称'}), 400
    cid = uuid.uuid4().hex[:12]
    pwd = data.get('password') or ''
    try:
        enc = _encrypt_password(pwd) if pwd else ''
    except ValueError as e:
        return jsonify({'error': str(e)}), 400
    store.append(username, "credentials", {
        'id': cid,
        'title': title[:80],
        'url': (data.get('url') or '')[:300],
        'username': (data.get('username') or '')[:100],
        'password_enc': enc,
        'remark': (data.get('remark') or '')[:200],
        'created_at': datetime.now().isoformat(),
    })
    return jsonify({'ok': True, 'id': cid})


@bp.route('/workspace/credentials/<cid>', methods=['DELETE'])
@login_required
def workspace_credentials_delete(cid):
    return _delete_item("credentials", cid)


# ---------- 工作笔记 ----------
@bp.route('/workspace/notes', methods=['POST'])
@login_required
def workspace_notes_add():
    username = _current_username()
    data = request.get_json() or {}
    title = (data.get('title') or '').strip()
    if not title:
        return jsonify({'error': '请输入标题'}), 400
    nid = uuid.uuid4().hex[:12]
    store.append(username, "notes", {
        'id': nid,
        'title': title[:200],
        'content': (data.get('content') or '')[:50000],
        'created_at': datetime.now().isoformat(),
        'updated_at': datetime.now().isoformat(),
    })
    return jsonify({'ok': True, 'id': nid})


@bp.route('/workspace/notes/<nid>', methods=['PUT'])
@login_required
def workspace_notes_update(nid):
    username = _current_username()
    data = request.get_json() or {}
    with store.edit(username, "notes") as (items,):
        note = next((n for n in items if n.get("id") == nid), None)
        if not note:
            return jsonify(error="笔记不存在"), 404
        if "version" in data and data["version"] != note.get("updated_at", ""):
            return jsonify(error="笔记已更新，请保留草稿并刷新后重试"), 409
        title = (data.get("title", note.get("title")) or "").strip()
        if not title:
            return jsonify(error="请输入标题"), 400
        note.update(title=title[:200], content=(data.get("content", note.get("content")) or "")[:50000],
                    updated_at=datetime.now().isoformat())
    return jsonify({'ok': True})


@bp.route('/workspace/notes/<nid>', methods=['DELETE'])
@login_required
def workspace_notes_delete(nid):
    return _delete_item("notes", nid)


@bp.route('/workspace/credentials/<cid>/reveal')
@login_required
def workspace_credentials_reveal(cid):
    username = _current_username()
    raw = store.read(username, "credentials")
    item = next((x for x in raw if x.get('id') == cid), None)
    if not item:
        return jsonify({'error': '记录不存在'}), 404
    enc = item.get('password_enc', '')
    if not enc:
        return jsonify({'password': ''})
    try:
        plain = _decrypt_password(enc)
        return jsonify({'password': plain})
    except Exception:
        return jsonify({'error': '解密失败'}), 500
