# 入口地图（主路径）

> **全站框架与按钮级功能清单**见 [`WEB_FRAMEWORK_AND_FEATURES.md`](./WEB_FRAMEWORK_AND_FEATURES.md)。  
> **产品主轨（P6-01）**：唯一主轨 = 版本与管线四步；项目壳「发版」默认进 `versions`；发版中心 = 详情。

构建定位与发布单编辑直接打开项目的版本工作台。打包进度独立显示，使用下列项目入口。

| 用户意图 | 唯一 URL | API | Service 模块 |
|----------|----------|-----|--------------|
| **主轨：版本与管线** | `/admin/projects/{id}/versions?env_key=` | `GET /api/projects/{id}/version-delivery-matrix` | `version_delivery_matrix_service` |
| 看线上与发布单详情 | `/admin/projects/{id}/release-hub` | `GET /api/projects/{id}/release-hub` | `release_hub_bff` + `flow_storyline_service`（七步为发布单详情） |
| 执行发版 | `/admin/projects/{id}/release` | `GET /api/projects/{id}/release-console` | `release_console_bff` |
| 看构建与产物 | `/admin/projects/{id}/build-history?scoped=1&env_key={env}` | 构建历史 API | `build_history_service` |
| 看发布历史 | `/admin/projects/{id}/release-orders` | 发布单列表 | `order_crud` |
| 触发构建 | 版本行或发版台 | `POST .../versions/{vid}/quick-build` | `order_build_sync.request_build` |
| 客户端读包 | — | `GET /api/public/runtime-bootstrap` | `bundle_service` |
| 发布上下文 | — | `GET /api/public/release-config` | `release_context.resolve_release_context` |

无 `env_key` 打开版本页时，302 到 `env_key=development`。

## Internal / Webhook

| 路径 | 说明 |
|------|------|
| `POST /api/internal/jenkins/build-complete` | Jenkins HMAC webhook → sync build status |
| `POST /api/webhooks/approval/{provider}` | 外部审批回调 → approve_release_order |
| `GET /api/projects/{id}/build-events` | Build status poll + ETag |
| `GET /api/projects/{id}/build-events/stream` | Build status SSE |

## 开发者平台直达链接

| 操作 | 项目下的地址 |
|---|---|
| 定位打包 / 编辑发布单 | `versions?action=focus_build` / `versions?action=edit_release`，附带环境、渠道、平台、版本 ID |
| 打包进度 | `environments/{env}/channels/{ch}/build?detail=1`，附带平台、版本 ID |
| 创建或复用草稿 | `release-orders/start?version_id={vid}` |
| 查看渠道 / 成员 | `overview?tab=channels` / `settings?tab=members`，附带环境 |
| 环境运行详情 / 绑定抽屉 | `environments/{env}/runtime` / `environments/{env}?open_topology_drawer=1` |

旧书签与旧脚本需要更新。删除清单与 404 断言见 `test_removed_portal_routes_are_absent`。公共客户端入口不属于这次清理。

## Route 模块

| 模块 | 职责 |
|------|------|
| `routes/delivery/pages.py` | 发版中心、发版、发布历史 HTML |
| `routes/admin/pages_project_workspace.py` | 版本与管线页 |
| `routes/delivery/release_hub_api.py` | 发版中心 BFF |
| `routes/delivery/release_console_api.py` | 发版执行 BFF |
| `routes/admin/api_versions.py` | 版本与交付线矩阵 |
| `routes/delivery/release_orders_api.py` | 发布单 CRUD |
| `routes/delivery/journey_api.py` | 打包进度、快速构建、创建草稿和发版操作 |
| `routes/delivery/public_api.py` | runtime-bootstrap + release-config |

## Ops 模块（P1-01 拆分后）

| 模块 | 职责 |
|------|------|
| `services/ops/helpers.py` | 薄 facade |
| `services/ops/topology_registry.py` | 拓扑 CRUD |
| `services/ops/cluster_importer.py` | cluster.json 同步 |
| `services/ops/agent_registry.py` | Agent 注册、heartbeat |
| `services/ops/runtime_orchestrator.py` | runtime 启停 |
| `services/ops/topology_contracts.py` | node contract、端口 |
| `services/ops/diagnostics.py` | 诊断摘要 |
| `services/ops/server_deploy_dispatch.py` | 服务端制品部署入队 |

部署模式见 [docs/runbooks/deployment_topology.md](../runbooks/deployment_topology.md)。
