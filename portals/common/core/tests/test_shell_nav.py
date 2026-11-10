# -*- coding: utf-8 -*-
"""Shell navigation groups stay stable when the sidebar is rebuilt (P6-01)."""

from services.ops.shell_nav import shell_breadcrumb, shell_groups


def _group(groups, group_id):
    return next(row for row in groups if row["id"] == group_id)


def test_studio_only_when_no_project_is_selected(monkeypatch):
    monkeypatch.setattr("services.authz.can_access_module", lambda mid: mid == "jenkins")
    groups = shell_groups("", "", "admin", "/admin")
    assert [row["id"] for row in groups] == ["studio", "studio_admin"]
    labels = [item["label"] for item in groups[0]["items"]]
    assert "发版" not in labels
    assert "服务器管理" not in labels
    assert groups[0]["items"][0]["active"] is True
    admin_labels = [item["label"] for item in _group(groups, "studio_admin")["items"]]
    assert "打包机" in admin_labels
    assert "站点外壳" in admin_labels


def test_project_release_pages_use_release_workbench_group():
    for page, path_tail in (
        ("release-hub", "release-hub"),
        ("release-console", "release"),
        ("versions", "versions"),
        ("builds", "build-history"),
        ("release-orders", "release-orders"),
    ):
        groups = shell_groups("GomeKu", "staging", page, f"/admin/projects/GomeKu/{path_tail}")
        assert [row["id"] for row in groups] == ["release_wb"]
        release = _group(groups, "release_wb")
        by_id = {item["id"]: item for item in release["items"]}
        assert by_id["versions"]["href"] == "/admin/projects/GomeKu/versions?env_key=staging"
        assert by_id["release-hub"]["label"] == "发版详情"
        assert by_id["release-hub"]["href"] == "/admin/projects/GomeKu/release-hub?env_key=staging"
    full = shell_groups("GomeKu", "staging", "release-hub")
    assert [row["id"] for row in full] == ["release_wb"]
    normal = shell_groups("GomeKu", "staging", "server-management")
    assert "release_wb" in [row["id"] for row in normal]
    assert "runtime_ops" in [row["id"] for row in normal]
    assert "studio_settings" in [row["id"] for row in normal]
    # 项目壳默认发版入口是 versions
    hrefs = {item["id"]: item["href"] for group in normal for item in group["items"]}
    assert hrefs["versions"].startswith("/admin/projects/GomeKu/versions?")


def test_studio_breadcrumb_names_the_current_page(monkeypatch):
    monkeypatch.setattr("services.authz.can_access_module", lambda mid: False)
    crumbs = shell_breadcrumb("", "", "message-center", "")
    assert [item["label"] for item in crumbs] == ["工作台", "消息"]
    assert crumbs[0]["href"] == "/admin"
    assert crumbs[-1]["href"] == ""


def test_project_links_keep_the_selected_env():
    groups = shell_groups("GomeKu", "staging", "server-management")
    hrefs = {
        item["id"]: item["href"]
        for group in groups
        for item in group["items"]
    }
    assert hrefs["server-management"] == "/admin/projects/GomeKu/server-management?env_key=staging"
    assert "baas-gm" not in hrefs
    assert "agent-control" in hrefs
    assert hrefs["project-tasks"] == "/admin/projects/GomeKu/tasks?env_key=staging"
    assert "env_key=staging" in hrefs["approval-center"]


def test_server_groups_and_hidden_pages():
    groups = shell_groups("GomeKu", "development", "server-management", "/admin/projects/GomeKu/server-management")
    assert _group(groups, "runtime_ops")["label"] == "运行与运维"
    runtime_ids = {item["id"] for item in _group(groups, "runtime_ops")["items"]}
    assert "baas-gm" not in runtime_ids
    assert "casual-services" not in runtime_ids
    assert "server-management" in runtime_ids
    settings = {item["id"]: item for item in _group(groups, "studio_settings")["items"]}
    assert settings["test-devices"]["href"].endswith("/test-devices?env_key=development")
    assert "community" in settings
    crumbs = shell_breadcrumb("GomeKu", "五子棋", "server-management", "development")
    assert [item["label"] for item in crumbs] == ["工作台", "五子棋", "运行与运维", "服务器管理"]
    assert crumbs[0]["href"] == "/admin"
    assert "env_key=development" in crumbs[1]["href"]
    assert crumbs[-1]["href"] == ""


def test_baas_lives_under_runtime_ops(monkeypatch):
    from services.baas import project_nav_policy as policy

    monkeypatch.setattr(policy, "project_server_mode", lambda _pid: "casual_baas")
    groups = shell_groups("GomeKu", "development", "casual-services")
    ops = _group(groups, "runtime_ops")
    assert ops["label"] == "运行与运维"
    by_id = {item["id"]: item for item in ops["items"]}
    assert by_id["casual-services"]["href"].endswith("/casual-services?env_key=development")
    assert by_id["casual-services"]["active"] is True
    assert by_id["baas-gm"]["href"].endswith("/baas-gm?env_key=development")
    hrefs = {item["id"] for group in groups for item in group["items"]}
    assert "agent-control" not in hrefs

    gm = shell_groups("GomeKu", "development", "baas-gm")
    gm_ops = {item["id"]: item for item in _group(gm, "runtime_ops")["items"]}
    assert gm_ops["baas-gm"]["active"] is True
    assert gm_ops["casual-services"]["active"] is False
