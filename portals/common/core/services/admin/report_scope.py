"""Resolve analytics inputs against an exact, request-local project catalogue."""
import os

from flask import abort

from data.projects import can_view_project
from repositories.admin import projects_repo, users_repo


class ReportScope:
    def __init__(self, username, selected=""):
        self.projects = projects_repo.list_projects()
        self.admin = (users_repo.get_user(username) or {}).get("role") in ("admin", "super_admin")
        self.visible = {pid for pid in self.projects if self.admin or can_view_project(pid, username)}
        self.selected = str(selected or "").strip()
        if self.selected and self.selected not in self.projects:
            abort(404, "项目已失效，请重新选择")
        if self.selected and self.selected not in self.visible:
            abort(403, "无权查看该项目")
        self._tokens = {}
        self._resolved = {}
        for pid, project in self.projects.items():
            aliases = project.get("aliases") or project.get("alias") or []
            if isinstance(aliases, str):
                aliases = aliases.split(",")
            if not isinstance(aliases, (list, tuple, set)):
                aliases = []
            for token in (pid, project.get("name"), project.get("name_en"), *aliases):
                value = str(token or "").strip().casefold()
                if value:
                    self._tokens.setdefault(value, set()).add(pid)

    def allows(self, pid):
        if self.selected:
            return pid == self.selected
        return self.admin or pid in self.visible

    def project(self, filename):
        """Use the longest exact prefix. Fuzzy matching can mix unrelated APKs."""
        stem = os.path.splitext(os.path.basename(filename or ""))[0].casefold()
        if stem not in self._resolved:
            prefix = stem
            pid = ""
            while prefix:
                hits = self._tokens.get(prefix)
                if hits:
                    if len(hits) == 1:
                        pid = next(iter(hits))
                    break
                prefix = prefix.rpartition("_")[0]
            self._resolved[stem] = pid
        return self._resolved[stem]

    def stats(self, items):
        return {name: count for name, count in items if self.allows(self.project(name))}

    def events(self, rows):
        for row in rows:
            pid = self.project(row.get("filename"))
            if row.get("project_id") and row["project_id"] != pid:
                continue
            if self.allows(pid):
                yield row
