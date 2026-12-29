"""Exercise the shipped PowerShell against a disposable Unity workspace."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[4]
SYNC = ROOT / "scripts/Sync-DevStackClientConfig.ps1"
PS = shutil.which("powershell") or shutil.which("pwsh")


@unittest.skipUnless(PS and SYNC.is_file(), "PowerShell and DevStack scripts required")
class DevClientSyncTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="dev stack ")
        self.addCleanup(folder.cleanup)
        tmp = Path(folder.name)
        self.script = tmp / "scripts" / SYNC.name
        self.script.parent.mkdir()
        shutil.copyfile(SYNC, self.script)
        self.repo = tmp / "framework"
        self.hot = self.repo / "Client/Assets/Content/Resources/HotUpdateConfig.asset"
        self.net = self.repo / "Client/Assets/Resources/Protocol/ProtocolNetworkSettings.asset"
        self.hot.parent.mkdir(parents=True)
        self.net.parent.mkdir(parents=True)
        self.hot.write_text("MonoBehaviour:\n  Profile: Old\n  ProjectId: \n  GameId: old\n  GameKey: stale\n"
                            "  Channel: old\n  PreferUnifiedBootstrap: 0\n  CurrentClientVersion: 1.2.3\n"
                            "  RuntimeBootstrapUrl: old\n  ResourceServerUrl: https://cdn.invalid\n", encoding="utf8")
        self.net.write_text("MonoBehaviour:\n  EndpointUrl: ws://old\n  ActiveEnvironmentId: test\n"
                            "  EnvironmentPresets:\n  - EnvironmentId: dev\n    DisplayName: dev\n"
                            "    EndpointUrl: ws://old\n  - EnvironmentId: prod\n    DisplayName: prod\n"
                            "    EndpointUrl: wss://prod.invalid/ws\n", encoding="utf8")
        (tmp / "data").mkdir()
        (tmp / "data/projects.json").write_text(json.dumps({
            "Other": {"game_id": "other-game", "game_key": "foreign-secret"},
            "GomeKu": {"game_id": "game", "game_key": "local$1secret"},
            "Selected": {"game_id": "selected-game", "game_key": "other-key"}
        }), encoding="utf8")

    def sync(self, *args, success=True):
        result = subprocess.run([PS, "-NoProfile", "-NonInteractive", "-File", str(self.script),
                                 "-MaclientRoot", str(self.repo),
                                 *([] if "-GatewayWs" in args else ["-GatewayWs", "ws://127.0.0.1:29877/ws"]),
                                 *args], env={**os.environ, "MACLIENT_ROOT": str(self.repo)},
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=30)
        self.assertNotIn(b"local$1secret", result.stdout)
        self.assertEqual(result.returncode == 0, success, result.stdout[-500:])

    def test_scope_presets_and_idempotence(self):
        self.sync()
        initial = self.hot.read_bytes(), self.net.read_bytes()
        self.assertIn(b"    EndpointUrl: wss://prod.invalid/ws", initial[1])
        self.assertEqual(initial[1].count(b"ws://127.0.0.1:29877/ws"), 2)
        for field in (b"ProjectId: GomeKu", b"GameId: game", b"GameKey: local$1secret", b"ServerMode: 1",
                      b"PreferUnifiedBootstrap: 1", b"AllowOssMetadataFallback: 0", b"Channel: wechat"):
            self.assertIn(field, initial[0])
        self.sync()
        self.assertEqual(initial, (self.hot.read_bytes(), self.net.read_bytes()))

    def test_framework_root_with_unrelated_assets(self):
        (self.repo / "Assets").mkdir()
        self.sync("-ProjectId", "Selected")
        self.assertIn(b"  ProjectId: Selected", self.hot.read_bytes())
        self.assertIn(b"  GameId: selected-game", self.net.read_bytes())
        self.assertFalse((self.repo / "Assets/Content").exists())

    def test_reject_mixed_scope_without_writes(self):
        original = self.hot.read_bytes(), self.net.read_bytes()
        for args in (("-ProjectId", "Missing"), ("-GameId", "only-one"), ("-Profile", "Production"),
                     ("-GatewayWs", "https://invalid"), ("-GameId", "wrong", "-GameKey", "wrong")):
            with self.subTest(field=args[0]):
                self.sync(*args, success=False)
                self.assertEqual(original, (self.hot.read_bytes(), self.net.read_bytes()))

    def test_broken_network_does_not_partially_update_hot_config(self):
        self.net.write_bytes(self.net.read_bytes().replace(b"EnvironmentId: dev", b"EnvironmentId: old"))
        original = self.hot.read_bytes(), self.net.read_bytes()
        self.sync(success=False)
        self.assertEqual(original, (self.hot.read_bytes(), self.net.read_bytes()))

    def test_baas_never_touches_gateway(self):
        original = self.net.read_bytes()
        self.sync("-Mode", "baas", "-BaasApiKey", "fixture")
        self.assertIn(b"ServerMode: 2", self.hot.read_bytes())
        self.assertIn(b"RuntimeBootstrapUrl: http://127.0.0.1:5004", self.hot.read_bytes())
        self.assertEqual(original, self.net.read_bytes())


if __name__ == "__main__":
    unittest.main()
