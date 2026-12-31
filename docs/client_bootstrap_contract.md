# Client Bootstrap Contract v2

Contract version: **v2** (P2-02). Shared fixture:

- Web: `portals/common/core/tests/fixtures/runtime_bootstrap_contract_v2.sample.json`
- maclient: `Assets/Editor/Tests/Fixtures/runtime_bootstrap_contract_v2.sample.json`

Validation module: `services/release/bootstrap_contract.py`  
Tests: `tests/e2e/test_bootstrap_contract.py`, `Assets/Editor/Tests/BootstrapContractTests.cs`

## Entry point

- **Primary (production):** `GET /api/public/runtime-bootstrap`
- **Removed:** `GET /api/runtime/version-resolve` — returns **410 Gone** with `Link: </api/public/runtime-bootstrap>`

Production maclient builds (`DEVELOPMENT` not defined) **must not** silently fall back to OSS `version_metadata.json`.

## Required query parameters (runtime-bootstrap)

| Parameter | Required | Notes |
|-----------|----------|-------|
| `game_id` | yes | Project credential |
| `game_key` | yes | Project credential |
| `env_key` | yes | e.g. `development`, `testing`, `production` |
| `channel` | yes | Channel id or apk subdir |
| `platform` | yes | `android` or `ios` |
| `version_name` | optional | Client-reported version for rollout checks |

## Response shape

```json
{
  "ok": true,
  "project_id": "...",
  "scope_id": "slug:development:channel:android",
  "active_bundle_id": "...",
  "network_profile": { "gateway_ws": "ws://127.0.0.1:15050/ws" },
  "bootstrap": { }
}
```

## Required `bootstrap` fields (v2 gate)

| Field | Type | Gate rule |
|-------|------|-----------|
| `resource_relative_path` | string | Lowercase `android` segment, not `Android` |
| `catalog_file_name` | string | Non-empty when bundle published |
| `min_client_version` | string | Semver-like label |
| `max_client_version` | string | Semver-like label |
| `rollout_percentage` | int | 0–100 |
| `force_update` | bool | Required key |
| `is_revoked` | bool | Required key |

## Required `network_profile` fields (v2)

| Field | Type | Notes |
|-------|------|-------|
| `gateway_ws` | string | CI fixture must include `:15050` |
| `login_http` | string | Recommended |
| `game_ws` | string | Recommended |
| `ops_http` | string | Recommended |

## Config bake single entry (dev / CI)

**唯一写 HotUpdateConfig 的自动化路径：**

1. Jenkins / CI: `HotUpdateConfigSyncCli` (Unity batchmode)
2. 本机 DevStack: `scripts/Sync-DevStackClientConfig.ps1`

手工修改 `HotUpdateConfig.asset` / `ProtocolNetworkSettings.asset` 不应提交；开发请运行 Sync 脚本。

### Jenkins must inject credentials

Portal 从同一项目取完整凭据，拒绝半组、过期项目及不匹配的覆盖值。生成商业任务时保留 PROJECT_ID、CLIENT_SERVER_MODE、GAME_ID、GAME_KEY 和 PORTAL_BASE_URL。GAME_KEY 是无默认值的密码参数，由构建进程环境传给 Unity。禁止在日志中回显。已有实例保留原配置，部署新版任务前应核对参数定义。

`commercial_android_pipeline.sh` Step4-pre calls:

```text
HotUpdateConfigSyncCli … -projectId $PROJECT_ID -gameId $GAME_ID -portalBaseUrl $PORTAL_BASE_URL
```

SyncCli forces `PreferUnifiedBootstrap=true`, `PreferWebVersionResolve=false`, and `AllowOssMetadataFallback=false`.

### Editor local upload = test bypass only

maclient `CommercialBundleReleaseWindow` may upload OSS for **local testing**. Formal go-live is always:

```text
Portal → Jenkins → Publish (activate Bundle) → client runtime-bootstrap
```

`ProtocolNetworkSettings` 开发预设默认 ws://127.0.0.1:15050/ws。拓扑模式使用 ServerMode 1，只同步顶层和 dev 网关。BaaS 模式使用 2，不更改网络预设。发布环境从 bootstrap 的 network_profile 获取网关。运行时按渠道校验资源，RuntimeChannel 与规范化后的 Channel 一致。生产拒绝本机 Portal，重新启用补丁签名和制品校验。

## 本机复验

在开发栈使用 scripts/Sync-DevStackClientConfig.ps1 -MaclientRoot E:\maclient -ProjectId <所选项目>。优先检查 Client 下的真实资产。项目参数默认 GomeKu，找不到时请重新选择，不取列表第一项。只允许开发环境，生产配置经正式构建。切换前先核对本地数据来源，禁止将凭据及生成资产提交到仓库。

在 portals/common/core 下执行 py -3 scripts/unity_config_gate.py --repo E:/maclient --unity <Unity.exe>。该命令只创建临时项目和测试凭据。使用实际 CLI 从开发切到生产，回读 12 个清单字段、预设和严格校验开关，再拒绝回环地址并比对两份资产未改变。此检查不进行签名打包、发布或设备安装。

## Client startup order (maclient Main.cs)

1. A bundled offline client enters the project directly. A BaaS project resolves its service and realm first. It can use bundled code or a signed release.
2. A topology project requests the active published bundle from `/api/public/runtime-bootstrap`. Omit version filters during normal startup. The installed player version is distinct from the patch version.
3. The portal returns `bootstrap.release_index_url` beside `bootstrap.catalog_url`. Publish the content-addressed objects before replacing release.json. The signed version must match the selected bundle, platform and installed client.
4. Validate the scope and snapshot, stage the release, then apply its gateway before entering the project. A failed pinned update must not launch an older cached client against this gateway. Roll the bundle back on the portal. Direct releases without a pinned server may use their last confirmed version.

## Verification chain（C-P1-1 本仓 gate）

**本仓可闭环（apk-site）**

| Gate | 命令 | 说明 |
|------|------|------|
| Contract pytest | `py -3 -m pytest portals/common/core/tests/e2e/test_bootstrap_contract.py -q` | v2 fixture 字段漂移 fail |
| Live bootstrap | `py -3 portals/common/core/scripts/bootstrap_gate_e2e.py` | 运行中 Portal bootstrap + scope |

**跨仓 Out（maclient — C-P1-1 不得单方 DONE）**

- 仓库：`E:\maclient`（或 CI 子模块路径）
- Gate：`Assets/Editor/Tests/BootstrapContractTests.cs`、`Main.cs` 生产路径移除 resolve/OSS（P2-02 Step 2–4）
- 本仓证据仅记 **PARTIAL**；全关需 maclient PR + 双端 CI 绿

1. `tests/e2e/test_bootstrap_contract.py` — fixture contract
2. `bootstrap_gate_e2e.py` — live bootstrap + catalog HEAD + scope API
3. `Assets/Editor/Tests/BootstrapContractTests.cs` — maclient JSON parse gate（跨仓）

## Related APIs

- `GET /api/public/release-config` — scope preview + `prefer_runtime_bootstrap`
- `GET /api/release/scopes/<scope_id>?platform=android` — scope + active bundle metadata
