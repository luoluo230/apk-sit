"""P7-00：隔离导入四个 Flask 入口，登记路由及未实测的界面候选。"""
import importlib
import inspect
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
CORE = ROOT / "portals/common/core"
OUT = ROOT / "docs/evidence/2026-12-28/p7-inventory.json"
ENTRIES = dict(admin="admin_wsgi", player="player_wsgi", forum="forum_wsgi", baas="app_baas")
OWNERS = dict(A="工作台与接入", B="构建与交付", C="运营与运维", D="平台治理", E="玩家与公共页")


def sandbox(event, args):
    if event in {"socket.connect", "socket.bind", "socket.getaddrinfo", "subprocess.Popen", "os.system", "os.chdir"}:
        raise PermissionError(event)
    writing = event == "open" and args[2] & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC)
    if writing or event in {"os.mkdir", "os.remove", "os.rmdir", "sqlite3.connect", "os.rename"}:
        for name in args[:2 if event == "os.rename" else 1]:
            if not isinstance(name, int) and not Path(os.fsdecode(name)).resolve().is_relative_to(Path.cwd()):
                raise PermissionError(event)


def portal_guard(app, url):
    from services.portal import enforce_portal_access
    from werkzeug.exceptions import HTTPException

    with app.test_request_context(url):
        try:
            response = enforce_portal_access()
            return response.status_code if response is not None else "未拦截"
        except HTTPException as exc:
            return exc.code


def worker(mode):
    if not Path.cwd().name.startswith("p7-") or Path.cwd().is_relative_to(ROOT):
        raise RuntimeError("必须在仓库外的临时目录启动")
    sys.addaudithook(sandbox)
    core = Path.cwd() / "portals/common/core"
    sys.path.insert(0, str(core))
    app = importlib.import_module(ENTRIES[mode]).app
    from config import DATA_DIR
    if Path(DATA_DIR).resolve() != Path.cwd() / "data":
        raise RuntimeError("数据目录未隔离")
    rows = []
    for rule in sorted(app.url_map.iter_rules(), key=lambda r: (r.rule, r.endpoint)):
        view = inspect.unwrap(app.view_functions[rule.endpoint])
        path = Path(inspect.getfile(view))
        lines, line = inspect.getsourcelines(view)
        source = path.relative_to(core).as_posix() if path.is_relative_to(core) else "Flask"
        inline = {"/login": "LOGIN_TEMPLATE", "/profile": "PROFILE_TEMPLATE", "/download-center": "HTML_TEMPLATE"}.get(rule.rule)
        rows.append(dict(mode=mode, url=rule.rule, endpoint=rule.endpoint, source=f"{source}:{line}",
                         methods=sorted(rule.methods - {"OPTIONS", "HEAD"}), arguments=sorted(rule.arguments),
                         portal_guard=portal_guard(app, rule.rule) if mode != "baas" else "独立入口",
                         code="".join(lines) + view.__globals__.get(inline, "") if source != "Flask" else ""))
    Path("rules.json").write_text(json.dumps(rows), encoding="utf-8")


def isolated(mode):
    with tempfile.TemporaryDirectory(prefix="p7-") as directory:
        root = Path(directory)
        for source in CORE.rglob("*.py"):
            if set(source.relative_to(CORE).parts) & {"tests", "scripts", "jenkins-clone", ".venv", "venv"}:
                continue
            target = root / source.relative_to(ROOT)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
        env = {k: os.environ[k] for k in ("SYSTEMROOT", "WINDIR", "PATH") if k in os.environ}
        env.update(TEMP=directory, TMP=directory, TMPDIR=directory, APP_ENV="development", USE_SQLITE="1",
                   ENABLE_BACKGROUND_SCHEDULER="0", ENABLE_DOWNLOAD_FILE_SERVICE="0",
                   APP_PORTAL_MODE="admin" if mode == "baas" else mode)
        if mode == "baas":
            env.update(BAAS_STANDALONE="1", PORTAL_SERVER_FRAMEWORKS="baas")
        run = "import runpy,sys; runpy.run_path(sys.argv[1])['worker'](sys.argv[2])"
        subprocess.run([sys.executable, "-B", "-X", "utf8", "-c", run, str(Path(__file__).resolve()), mode],
                       cwd=root, env=env, check=True, timeout=120)
        return json.loads((root / "rules.json").read_text(encoding="utf-8"))


def assignment(name):
    for key, pattern in [
        ("E", r"^/$|^/(login|logout|profile|download|product|news|welfare|forum|about)|public|player_home|forum_|app_new.py|routes/(home|auth|player_community)"),
        ("D", r"build.nodes|jenkins|settings|approval|audit|test.devices|admin.product|site.visual"),
        ("C", r"ops|baas|casual.services|topology|agent|server.management|activities|/gm"),
        ("B", r"version|release|delivery|build|artifact|overview|environment|project.download"),
        ("A", r"^/admin(?:/projects(?:/new/wizard|/<project_id>)?)?/?$|dashboard|project.list|onboard"),
    ]:
        if re.search(pattern, name):
            break
    else:
        key = "D"
    return dict(batch="P7-04" + key, owner=OWNERS[key] + "组（建议，待认领）",
                rollback="4ccbc15b", screenshot="待验")


def signals(text):
    text = re.sub(r"(?m)^[ \t]*@[\w.]+\.route\(.*", "", text)
    def matches(pattern):
        return sorted(set(re.findall(pattern, text)))
    labels = re.findall(r"<(?:button|a)\b[^>]*>([^<>]{1,90})</(?:button|a)>", text, re.I)
    controls = matches(r"""(?:data-(?:action|cmd|tab|op)|onclick|aria-label|action)=["']([^"'\n]{1,100})""")
    controls += matches(r"""\bdata-[\w-]*(?:action|menu|edit|save|del|submit|open|toggle|close|remove)\b""")
    controls += matches(r'_item\(\s*"[^"]+",\s*"([^"]+)"')
    return dict(templates=matches(r"""['"]([\w/-]+\.html)['"]"""),
                resources=matches(r"""(?:['"`](?:/static/)?|/static/)([\w./-]+\.(?:js|css))\b"""),
                links=matches(r"""['"`]((?:\{base\}/|/(?:admin|workspace|forum|news|welfare|product|login|logout|download|docs|about))[^'"`\s<>]*)"""),
                actions=sorted(set(controls + [" ".join(s.split()) for s in labels if s.strip()])),
                states=matches(r"""(?:data-(?:view|panel|modal|tab|state)|role)=["']([\w.-]+)"""),
                api_candidates=matches(r"""['"`](/(?:api|internal)/[^'"`\s<>?#]*)"""),
                requests=matches(r"""\b(?:fetch|apiFetch|request|postJSON|getJSON|api)\(\s*([^,\n;]{1,120})"""))


def static_sources():
    result = {}
    for folder, glob in [("templates", "*.html"), ("static", "*.js"), ("routes", "*.py"),
                         ("services", "*.py"), (".", "app_new.py")]:
        for path in sorted((CORE / folder).rglob(glob)):
            name = path.relative_to(CORE).as_posix()
            text = path.read_text(encoding="utf-8-sig")
            if glob.endswith(".py") and not re.search(r"<(?:html|div|a |button|form|script)|/static/|shell_nav|\.html['\"]", text):
                continue
            kind = {"js": "JS", "html": "模板", "py": "内联或布局"}[path.suffix[1:]]
            result[name] = dict(kind=kind, **assignment(name), **signals(text))
            if path.suffix == ".py":
                result[name]["renderers"] = re.findall(r"\bdef (_?render_\w+)\(", text)
                result[name]["inline_pages"] = re.findall(r"(?m)^(\w*(?:HTML|TEMPLATE)\w*)\s*=", text)
    return result


def annotate(row, sources):
    code, url = row.pop("code"), row["url"]
    row["role_hints"] = sorted(set(re.findall(r"@[\w.]*required[^\n]*|\b(?:can_\w+|is_admin|has_scope|_allow_\w+)\b", code)))
    row["context"] = sorted(set(re.findall(r"\b(?:project_id|env_key|service_id|server_mode|topology_id)\b", code)))
    if url.startswith(("/api/", "/internal/")):
        row["kind"] = "接口路径"
    elif "GET" not in row["methods"] or url.startswith(("/static/", "/health", "/metrics", "/favicon")):
        row["kind"] = "其他"
    else:
        row["kind"] = "页面或跳转候选"
        row.update(assignment(url), **signals(code))
        row["roles_to_test"] = (["访客", "登录用户"] if row["batch"] == "P7-04E"
                                else ["管理员", "项目成员", "纯 GM", "无权限用户"])
        calls = set(re.findall(r"\b(_?render_\w+)\(", code))
        refs = {k for k, s in sources.items() if calls.intersection(s.get("renderers", []))}
        if "routes/baas/" in row["source"]:
            refs.add("routes/baas/layout.py")
            shell = "baas_shell.html" if row["mode"] == "baas" else "ops_shell.html"
        elif "routes/delivery/" in row["source"] and "_page(" in code:
            shell, row["layout_source"] = "ops_shell.html", "routes/delivery/helpers.py"
            refs.update("static/" + t.replace(".html", ".js") for t in row["templates"])
        elif re.search(r"_render_ops_page|_admin_layout|_render_standalone_page", code):
            shell = "ops_shell.html"
        else:
            shell = "门户布局" if "_portal_layout" in code else ("内联页面" if "<html" in code else "独立或待定位")
        row["shell_hint"] = shell
        refs.update(["services/ops/shell_nav.py"] if shell == "ops_shell.html" else [])
        refs.update("templates/" + t for t in row["templates"] + [shell])
        refs.update("static/" + s for s in row["resources"])
        seen = set()
        while refs:
            name = refs.pop()
            if name not in sources or name in seen:
                continue
            seen.add(name)
            refs.update("templates/" + t for t in sources[name]["templates"] if not t.endswith("_shell.html"))
            refs.update("static/" + s for s in sources[name]["resources"])
        for key in ("actions", "states", "resources", "api_candidates"):
            row[key] = sorted(set(row[key]).union(*(sources[s][key] for s in seen)))
        row["source_candidates"] = sorted(seen | ({row["source"].split(":")[0]} & sources.keys()))


def main():
    routes = [row for mode in ENTRIES for row in isolated(mode)]
    sources = static_sources()
    for row in routes:
        annotate(row, sources)
    apis = {api for data in sources.values() for api in data["api_candidates"]}
    exact = {api: sorted({r["mode"] for r in routes if r["url"] == api}) for api in sorted(apis)}
    counts = {mode: sum(r["mode"] == mode for r in routes) for mode in ENTRIES}
    summary = dict(rules=counts, pages=sum(r["kind"] == "页面或跳转候选" for r in routes),
                   sources={k: sum(s["kind"] == k for s in sources.values()) for k in ("模板", "JS", "内联或布局")},
                   actions=sum(len(s["actions"]) for s in sources.values()), api_strings=len(apis),
                   exact_paths=sum(bool(v) for v in exact.values()))
    report = dict(task="P7-00", baseline="4ccbc15b", entries=ENTRIES, summary=summary, routes=routes,
                  static_candidates=sources, exact_registered_modes=exact, verification="未请求业务接口，角色、操作和截图待验")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
