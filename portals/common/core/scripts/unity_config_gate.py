"""Run the real Unity sync entrypoint on synthetic assets, never on a developer project."""
import argparse
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

from verify_hotupdate_config_checksum import compare


def prepare(repo, project, unity):
    assets = project / "Assets"
    editor = assets / "Editor"
    for path in (editor, project / "Packages", project / "ProjectSettings"):
        path.mkdir(parents=True)
    (project / "ProjectSettings/ProjectVersion.txt").write_text(
        f"m_EditorVersion: {unity.parents[1].name}\n", encoding="ascii")
    (project / "Packages/manifest.json").write_text('{"dependencies":{}}', encoding="ascii")
    source = repo / "Client/Assets"
    runtime = source / "Src/HotUpdate"
    reporter = (runtime / "Game/StartupFlow/HotUpdateProgressReporter.cs").read_text(encoding="utf-8-sig")
    enum = re.search(r"public enum HotUpdateProgressDetailLevel\s*\{[^}]+\}", reporter)[0]
    (assets / "Detail.cs").write_text("namespace GameState { " + enum + " }", encoding="utf8")
    shutil.copy(source / "Editor/ReleaseTools/Editor/HotUpdateConfigSyncCli.cs", editor)
    for name in ("Bootstrap/HotUpdateConfig", "Network/ProtocolNetworkSettings"):
        for suffix in (".cs", ".cs.meta"):
            shutil.copy(runtime / "Framework" / (name + suffix), assets)
    hot = assets / "Content/Resources/HotUpdateConfig.asset"
    net = assets / "Resources/Protocol/ProtocolNetworkSettings.asset"
    for path in (hot, net):
        path.parent.mkdir(parents=True)
        meta = (assets / (path.stem + ".cs.meta")).read_text(encoding="utf-8-sig")
        guid = re.search(r"guid: (\w+)", meta)[1]
        text = ("%YAML 1.1\n%TAG !u! tag:unity3d.com,2011:\n--- !u!114 &11400000\nMonoBehaviour:\n"
                "  m_ObjectHideFlags: 0\n  m_Script: {fileID: 11500000, guid: " + guid + ", type: 3}\n"
                "  m_Name: " + path.stem + "\n")
        if path == net:
            text += ("  EndpointUrl: ws://old.invalid/\n  ActiveEnvironmentId: test\n  EnvironmentPresets:\n"
                     "  - EnvironmentId: dev\n    DisplayName: dev\n    EndpointUrl: ws://old.invalid/\n"
                     "  - EnvironmentId: prod\n    DisplayName: prod\n    EndpointUrl: wss://prod.invalid/ws\n")
        else:
            text += ("  CurrentClientVersion: 1.2.3\n  AllowOssMetadataFallback: 1\n"
                     "  ResourceServerUrl: https://cdn.invalid/local\n")
        path.write_text(text, encoding="utf8")
    return hot, net


def verify(repo, unity, work):
    project = work / "Unity Config"
    hot, net = prepare(repo, project, unity)
    game_key = "temporary-gate-fixture"
    env = {**os.environ, "UNITY_PATH": str(unity), "GAME_KEY": game_key}
    sync = Path(__file__).resolve().parents[4] / "scripts/Sync-DevStackClientConfig.ps1"
    # Run a copy with no access to data/projects.json, just like an exported dev kit.
    script = work / "scripts" / sync.name
    script.parent.mkdir()
    shutil.copy(sync, script)
    subprocess.run(["powershell.exe", "-NoProfile", "-File", script, "-MaclientRoot", project,
                    "-ProjectId", "local", "-GameId", "test-game", "-GameKey", game_key,
                    "-Channel", "1001", "-GatewayWs", "ws://127.0.0.1:25050/ws", "-UseUnity"],
                   timeout=150, check=True, env=env)
    dev = dict(profile="dev", project_id="local", channel="wechat", version_name="1.2.3",
               portal_base_url="http://127.0.0.1:5003", resource_server_url="https://cdn.invalid/local")
    ok, errors, actual, expected = compare(hot, dev)
    assert ok and actual == expected, errors
    network = net.read_text(encoding="utf8")
    assert network.count("ws://127.0.0.1:25050/ws") == 2 and "wss://prod.invalid/ws" in network
    assert "  ServerMode: 1" in hot.read_text(encoding="utf8")
    print("PowerShell -> Unity Development -> manifest, identity, scoped gateway PASS", flush=True)
    log = work / "production.log"
    args = [unity, "-batchmode", "-nographics", "-quit", "-noUpm", "-projectPath", project, "-logFile", log,
            "-executeMethod", "HotUpdateConfigSyncCli.ExecuteFromCommandLine", "-releaseVersion", "2.0.1",
            "-releaseEnvironment", "prod", "-releaseChannel=1002", "-projectId", "formal", "-gameId", "formal-id",
            "-serverMode", "topology", "-portalBaseUrl", "https://portal.invalid",
            "-resourceServerUrl", "https://cdn.invalid/formal", "-gatewayWs", "ws://127.0.0.1:33333/ws"]
    subprocess.run(args, env=env, timeout=100, check=True)
    assert game_key not in log.read_text(encoding="utf8", errors="replace")
    prod = dict(profile="prod", project_id="formal", channel="douyin", version_name="2.0.1",
                portal_base_url="https://portal.invalid", resource_server_url="https://cdn.invalid/formal")
    ok, errors, actual, expected = compare(hot, prod)
    assert ok and actual == expected, errors
    network = net.read_text(encoding="utf8")
    assert "33333" not in network and "wss://prod.invalid/ws" in network and "  GameId: formal-id" in network
    for flag in ("BlockStartupOnConfigSyncFailure", "RequireConfigPatchManifestSignature",
                 "RequireCodePatchManifestSignature", "ArtifactGateStrictMode"):
        assert "  " + flag + ": 1" in hot.read_text(encoding="utf8"), flag
    print("Unity production config, strict checks restored, manifest, preset retention PASS", flush=True)
    before = hot.read_bytes(), net.read_bytes()
    args[args.index("https://portal.invalid")] = "http://127.0.0.1:5003"
    assert subprocess.run(args, env=env, timeout=100).returncode != 0
    assert "Invalid Portal URL" in log.read_text(encoding="utf8", errors="replace")
    assert before == (hot.read_bytes(), net.read_bytes())
    print("Production loopback Portal rejected without changing either asset PASS", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--unity", type=Path, required=True)
    options = parser.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        verify(options.repo.resolve(), options.unity.resolve(), Path(temp))
