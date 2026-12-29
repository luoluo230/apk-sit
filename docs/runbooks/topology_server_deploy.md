# 中重度拓扑服务器 — 独立部署 Runbook

## 概述

拓扑服务器框架（`topology_server`）用于 Agent / Runtime / 拓扑绑定 / runtime-bootstrap，配合 `packages/client_network/topology` 客户端模块。

## 一键启动（开发）

```powershell
powershell -ExecutionPolicy Bypass -File scripts\Start-DevStack.ps1 -SkipGameServer
```

## 环境变量

开发栈通过 `GAME_SERVER_REPO` 定位 `E:\maclient\Server`。运维下发需要项目、环境和启用的 Ops 地址一致。优先选择绑定该拓扑的地址，未绑定时仅允许同一项目环境下唯一的通用地址。保存前检查图结构，下发前读取现网配置，失败时保留画布并提示未同步。处理告警时检查绑定、读写权限、监听地址和集群状态，修正后重新保存并核对回执。

### Windows 隔离验证

在仓库根目录运行。准备 .NET Framework 4.8 构建产物、MongoDB、Memurai、Chrome、Playwright 与 requirements-dev.txt。示例使用本机的 Unity 版本。执行时会创建临时数据库、临时密钥和仅监听回环的集群。省略 `--unity` 可跳过 Editor 检查，省略 `--canvas` 可跳过 Chrome。禁止使用生产集群或生产密钥作为测试目标。

```powershell
py -3 portals/common/core/scripts/isolated_gameserver_gate.py --repo E:\maclient\Server --server-bin E:\maclient\Server\game-server\bin\Debug --canvas --unity "C:\Program Files\Unity\Hub\Editor\6000.3.29f1\Editor\Unity.exe"
```

在已有本地集群上只读检查可设置 `GAMESERVER_CLUSTER_GATE_STRICT=1` 后运行 `scripts/gameserver_cluster_gate.py --cluster <cluster.json>`（相对 portals/common/core）。检查 Gateway WebSocket、Ops 健康与就绪、Auth 和 Game 的中继监听。中继端口可达仅说明监听存在。

| 变量 | 说明 |
|------|------|
| `PORTAL_SERVER_FRAMEWORKS=topology` | 仅加载拓扑服务端框架 |
| `PORTAL_SERVER_FRAMEWORKS=all` | 拓扑 + BaaS 全量 |

## 客户端

```powershell
powershell -ExecutionPolicy Bypass -File scripts\Sync-DevStackClientConfig.ps1 -Mode topology
```

Bootstrap：`GET /api/public/runtime-bootstrap`

## 本机验收清单（P5-01 Wave1）

| 项 | 状态 | 证据 / 说明 |
|----|------|-------------|
| Portal `:5003` 可启动 | PASS | `scripts/Start-Portal5003.ps1 -Background` |
| `bootstrap_gate_e2e.py` | PASS | `docs/evidence/2026-11-10/OPEN-2026-11-10-08.json` |
| DevStack 全栈（含 GameServer） | PASS | `server_release_devstack_e2e` deployed；证据 `OPEN-2026-11-10-09.json` |
| `runtime-bootstrap` 200 | PARTIAL | 缺完整 topology scope 时 400；有 scope 的 bootstrap_gate 已 PASS |
| 生产拓扑独立栈 | BLOCKED | 目标机 env + TLS（OPS） |

## Portal 管理

- 服务器管理 → **中重度服务器** Tab
- 拓扑画布、绑定、运行态均在卡片深链中操作

## 部署包

在 Portal「服务器管理 → 中重度服务器」页下载 **架构部署压缩包**，解压合并到 apk-site 仓库根目录后按本 Runbook 启动。
