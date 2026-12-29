# -*- coding: utf-8 -*-
"""Auth login flows through UserRepository."""

from __future__ import annotations

import uuid

import pytest

from app_new import app
from repositories.admin import users_repo


@pytest.fixture
def username(monkeypatch):
    monkeypatch.setitem(app.config, "WTF_CSRF_ENABLED", False)
    name = "test-login-" + uuid.uuid4().hex
    users_repo.upsert_user(name, {"role": "user"})
    try:
        users_repo.update_password(name, "admin123")
        yield name
    finally:
        users_repo.remove_user(name)


def test_login_uses_repository(username):
    with app.test_client() as client:
        resp = client.post("/login", data={"username": username, "password": "admin123"}, follow_redirects=False)
        assert resp.status_code in (302, 303)
        with client.session_transaction() as sess:
            assert sess.get("user") == username
    row = users_repo.get_user(username)
    assert row and row.get("last_login")


def test_change_password_via_repository(username):
    with app.test_client() as client:
        with client.session_transaction() as sess:
            sess["user"] = username
        resp = client.post(
            "/profile/change-password",
            json={"current": "admin123", "new_password": "changed-test-pass"},
        )
        assert resp.status_code == 200
        assert users_repo.verify_password(username, "changed-test-pass")
        assert not users_repo.verify_password(username, "admin123")
