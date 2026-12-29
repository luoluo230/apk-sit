"""P7 CI checks for client layouts and evidence integrity."""
import json

import pytest

from scripts.closure_evidence import evidence_status
from scripts.protocol_paths import protocol_paths


@pytest.mark.parametrize("layout", ["legacy", "root", "client"])
def test_protocol_pair(tmp_path, layout):
    client = tmp_path if layout == "legacy" else tmp_path / "Client"
    server = tmp_path / ("game-server" if layout == "legacy" else "Server")
    (client / "Assets").mkdir(parents=True)
    server.mkdir()
    assert protocol_paths(client if layout == "client" else tmp_path) == (
        client / "Assets/Src/Protocols/protocols.json",
        server / "shared/Protocols/Generated/ProtocolDictionary.cs",
    )


def test_read_only_evidence_source(tmp_path, monkeypatch):
    monkeypatch.setenv("RELEASE_EVIDENCE_ROOT", str(tmp_path))
    gap = "test-gap"
    assert evidence_status(gap) == "MISSING"
    record = dict(gap_id=gap, status="DONE", command="fixture", exit_code=0, timestamp="2026-12-29T12:00:00Z")
    for day, changes, expected in (
        ("01", {}, "DONE"), ("02", {"exit_code": 1}, "FAIL"), ("03", {"gap_id": "other"}, "FAIL")
    ):
        folder = tmp_path / day
        folder.mkdir()
        (folder / "test-gap.json").write_text(json.dumps({**record, **changes}), encoding="utf8")
        assert evidence_status(gap) == expected


@pytest.mark.parametrize("changes", [
    {"exit_code": False}, {"exit_code": 0.0}, {"command": " "},
    {"timestamp": "invalid"}, {"timestamp": "2026-12-29T12:00:00"},
])
def test_invalid_release_record_cannot_pass(tmp_path, monkeypatch, changes):
    monkeypatch.setenv("RELEASE_EVIDENCE_ROOT", str(tmp_path))
    record = dict(gap_id="test-gap", status="DONE", command="fixture",
                  exit_code=0, timestamp="2026-12-29T12:00:00Z")
    day = tmp_path / "2026-12-29"
    day.mkdir()
    (day / "test-gap.json").write_text(json.dumps({**record, **changes}), encoding="utf8")
    assert evidence_status("test-gap") == "FAIL"
