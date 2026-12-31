"""Pinned, read-only integration references. GitHub enforces repository access."""
from flask import Blueprint, Response, abort, redirect, render_template, request, session, url_for

from services.authz import can_access_module, get_visible_modules, login_required

bp = Blueprint("frameworks", __name__, url_prefix="/platform/frameworks")

REPOSITORY = "https://github.com/luoluo230/MAClient"
BRANCH = "codex/framework-phase1"
REVISION = "245daf62188c68648c3846a9cf65dd1256f2c2ce"
SDK_REVISION = "06a901c171d2793bb1cb100a21d1c26a745a6c1c"
PARTS = {
    "client": ("Unity 客户端", "Client", "Client protocols docs tools/framework tools/protocols",
               "Unity 6.3 LTS", "按项目裁剪模块，接入存档、排行榜和广告 SDK。"),
    "server": ("游戏服务端", "Server", "Server protocols docs Client/Packages/com.maclients.combatcore",
               ".NET Framework 4.8", "部署网关、业务服和运维节点，管理多人游戏。"),
}
SECTIONS = (
    ("start", "快速开始"),
    ("architecture", "整体架构与能力"),
    ("web-architecture", "Web 平台架构"),
    ("client-architecture", "Unity 客户端架构"),
    ("server-architecture", "游戏服务端架构"),
    ("sdk-architecture", "SDK 桥接架构"),
    ("workflows", "发布与运行全流程"),
    ("client", "客户端安装与导出"),
    ("baas", "轻量服务 BaaS"),
    ("server", "游戏服安装与启动"),
    ("connect", "网关与双端联调"),
    ("features", "登录、存档与排行榜"),
    ("sdk", "SDK 安装与广告接入"),
    ("parameters", "36 项 SDK 参数表"),
    ("versions", "版本升级与回滚"),
    ("release", "测试与发布检查"),
    ("faq", "常见问题"),
)


DIAGRAMS = {
    "overview": "三端协作与两种联网模式",
    "portal": "Web 管理、交付与运行服务",
    "unity": "客户端启动、业务与模块分层",
    "cluster": "游戏集群与消息路由",
    "bridge": "渠道适配与业务回调",
    "lifecycle": "三端全流程 · 从提交版本到玩家进入游戏",
    "delivery": "从工程构建到版本生效",
    "cloud": "托管模式下的登录与存档",
    "gateway": "独立游戏服的连接与消息往返",
}


@bp.get("/diagrams/<name>.svg")
@login_required
def diagram(name):
    if name not in DIAGRAMS:
        abort(404)
    body = render_template("frameworks/diagrams/chart.svg", name=name, title=DIAGRAMS[name])
    return Response(body, mimetype="image/svg+xml", headers={
        "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'",
        "X-Content-Type-Options": "nosniff",
        "Cache-Control": "private, no-cache",
    })


@bp.before_request
def guide_login():
    if request.endpoint == "frameworks.render_frameworks" and not session.get("user"):
        return redirect(url_for("auth.login", destination="frameworks"))


def checkout(part, system):
    if part not in PARTS or system not in ("ps1", "sh"):
        abort(404)
    folder = f"MA-{part}-{REVISION[:8]}"
    commands = [
        "git lfs version",
        f"git clone --filter=blob:none --no-checkout --single-branch --branch {BRANCH} {REPOSITORY}.git {folder}",
        f"git -C {folder} sparse-checkout set --cone {PARTS[part][2]}",
        f"git -C {folder} checkout --detach {REVISION}",
        f"git -C {folder} lfs pull",
    ]
    if system == "ps1":
        return "$ErrorActionPreference = 'Stop'\n" + "\n".join(
            line + "\nif ($LASTEXITCODE -ne 0) { throw 'Git command failed' }" for line in commands
        ) + "\n"
    return "#!/usr/bin/env sh\nset -eu\n" + "\n".join(commands) + "\n"


@bp.get("/download/<part>.<system>")
@login_required
def script_response(part, system):
    body = checkout(part, system)
    return Response(body, mimetype="text/plain", headers={
        "Content-Disposition": f'attachment; filename="get-ma-{part}-{REVISION[:8]}.{system}"',
        "X-Content-Type-Options": "nosniff",
        "Cache-Control": "private, no-store",
    })


@bp.get("")
@login_required
def render_frameworks():
    return render_template(
        "frameworks/index.html", parts=PARTS, chapters=SECTIONS,
        repo=REPOSITORY, branch=BRANCH, revision=REVISION, sdk_revision=SDK_REVISION,
        source=f"{REPOSITORY}/tree/{REVISION}", sdk=f"{REPOSITORY}/tree/{SDK_REVISION}",
        checkout=checkout, has_workspace=bool(get_visible_modules()),
        has_projects=can_access_module("projects"), diagrams=DIAGRAMS,
    )
