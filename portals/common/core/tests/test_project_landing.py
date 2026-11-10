# -*- coding: utf-8 -*-
from services.admin.project_landing import project_landing_path


def test_projects_user_lands_on_versions(monkeypatch):
    monkeypatch.setattr("services.admin.project_landing.can_access_module", lambda m: m == "projects")
    monkeypatch.setattr("services.admin.project_landing.current_user_info", lambda: {"role": "user", "allowed_modules": ["projects"]})
    monkeypatch.setattr("services.admin.project_landing.project_server_mode", lambda _p: "topology")
    path = project_landing_path("GomeKu", "staging")
    assert path.startswith("/admin/projects/GomeKu/versions?")
    assert "env_key=staging" in path


def test_gm_only_lands_on_server_management(monkeypatch):
    monkeypatch.setattr("services.admin.project_landing.can_access_module", lambda m: m == "gm_ops")
    monkeypatch.setattr("services.admin.project_landing.current_user_info", lambda: {"role": "user", "allowed_modules": ["gm_ops"]})
    monkeypatch.setattr("services.admin.project_landing.project_server_mode", lambda _p: "topology")
    path = project_landing_path("GomeKu")
    assert "/server-management?" in path
