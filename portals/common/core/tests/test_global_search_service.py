# -*- coding: utf-8 -*-
"""Tests for admin global search service."""

from __future__ import annotations

from contextlib import contextmanager
import sqlite3
import unittest
from unittest.mock import patch


class TestGlobalSearchService(unittest.TestCase):
    def test_empty_query_returns_empty_buckets(self):
        from services.admin.global_search_service import flatten_search_hits, search_admin_content

        results = search_admin_content("", "admin")
        self.assertEqual(results["projects"], [])
        self.assertEqual(flatten_search_hits(results), [])

    def test_order_search_pages_with_equal_timestamps_and_isolates_projects(self):
        from repositories import release_orders
        from services.admin.global_search_service import _order_results

        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.row_factory = sqlite3.Row
        db.execute("""CREATE TABLE release_orders (
            release_order_id TEXT PRIMARY KEY, project_id TEXT, version_name TEXT, version_code TEXT,
            status TEXT, payload TEXT, updated_at TEXT)""")
        projects = [f"p{i:03}" for i in range(401)]
        for i in range(804):
            pid = projects[0] if i < 801 else projects[-1] if i == 801 else "outside"
            payload = '{"release_reason_type":"special"}' if i in (0, 803) else "{}"
            db.execute("INSERT INTO release_orders VALUES (?,?,?,?,?,?,?)",
                       (f"id-{i:04}", pid, "test", str(i), "draft", payload, "2026-12-29"))

        @contextmanager
        def cursor():
            yield db.cursor()

        with patch.object(release_orders, "init_db"), patch.object(release_orders, "get_cursor", cursor):
            self.assertEqual([r["id"] for r in _order_results("special", projects)], ["id-0000"])
            self.assertEqual([r["id"] for r in _order_results("draft", projects)],
                             [f"id-{i:04}" for i in range(801, 781, -1)])
            self.assertEqual(list(_order_results("draft", [])), [])

    def test_flatten_respects_limit(self):
        from services.admin.global_search_service import flatten_search_hits

        results = {
            "projects": [{"id": "p1", "title": "A", "link": "/a", "category": "project"}],
            "release_orders": [{"id": "r1", "title": "B", "link": "/b", "category": "release_order"}],
            "versions": [],
            "docs": [],
            "tasks": [],
            "users": [],
        }
        hits = flatten_search_hits(results, limit=1)
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0]["category"], "project")


if __name__ == "__main__":
    unittest.main()
