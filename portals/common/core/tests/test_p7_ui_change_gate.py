"""Exercise the actual diff and tree lookup in a throwaway Git repository."""
import os
import subprocess

from scripts import ui_change_gate


def test_ui_change_gate(tmp_path, monkeypatch):
    # Never inherit the runner's repository, index, hooks or injected credentials.
    for key in list(os.environ):
        if key.startswith("GIT_"):
            monkeypatch.delenv(key)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setattr(ui_change_gate, "CORE", tmp_path)

    def git(*args):
        subprocess.run(["git", "-c", "user.email=local@example.invalid", "-c", "user.name=Test",
                        "-c", "commit.gpgsign=false", *args], cwd=tmp_path, check=True)

    git("init", "-q")
    git("commit", "--allow-empty", "-m", "base")
    static = tmp_path / "static"
    static.mkdir()
    script = static / "sample.js"
    script.write_text("window.confirm('x')", encoding="utf8")
    (static / "a.css").write_text(".xx {}", encoding="utf8")
    git("add", "static")
    git("commit", "-m", "bad")
    assert list(ui_change_gate.violations("HEAD^")) == [
        "static/sample.js: new native dialog",
        "static/a.css: no stylesheet reference",
    ]
    script.write_text("const ref='a.css';", encoding="utf8")
    git("commit", "-am", "ok")
    assert not list(ui_change_gate.violations("HEAD^^"))
