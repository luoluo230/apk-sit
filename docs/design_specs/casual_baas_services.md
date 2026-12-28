# 轻度休闲 BaaS（Passport 模式）

| 项 | 值 |
|---|---|
| Admin 路由 | `/admin/projects/{project_id}/casual-services/{service_id}` |
| Admin API | `/api/projects/{pid}/baas/services/{service_id}` |
| Public API | `/api/baas/v1/{service_id}/...` |
| Bootstrap | `GET /api/public/baas-bootstrap` |
| 模板 | `casual_services_console.html` |

## 四模块拆分

详见 [`server_framework_modules.md`](server_framework_modules.md)：

- `topology_server` + `topology_client`（拓扑 / runtime-bootstrap）
- `casual_baas_server` + `baas_client`（BaaS REST / baas-bootstrap）
- 统一客户端入口：`GET /api/public/client-bootstrap`

## server_mode 分流

| `server_mode` | 行为 |
|---------------|------|
| `topology`（默认） | 现有拓扑 / Agent / Runtime / Server Release |
| `casual_baas` | 休闲服务控制台 + Portal REST BaaS，隐藏拓扑发版项 |

项目字段：`server_mode`、`baas_service_id`（首个 service UUID）。

## 功能模块（Feature Catalog）

| key | 名称 | Phase |
|-----|------|-------|
| login | 登录/账号 | 1 |
| announce | 公告 | 1 |
| mail | 邮件 | 1 |
| cloudsave | 云存档 | 1 |
| remote_config | 远程配置（客户端可读） | 1 |
| telemetry | 打点统计 | 1 |
| leaderboard | 排行榜 | 2 |
| economy | 经济/商城 | 2 |
| achievement | 成就 | 2 |
| gift | 礼包 | 2 |
| guild | 公会 | 3 |
| battlepass | 战令/月卡 | 3 |
| periodic_task | 周期任务 | 3 |
| compliance | 防沉迷/实名 | 4 |
| pvp | PVP 战斗同步 | 4 |

## 功能可配置化（P4-03）

- 契约：[`baas_feature_config_contract.md`](./baas_feature_config_contract.md)
- Admin 保存走 `validate_feature_config`；控制台 `casual_services_config_forms.js` 按 feature 表单化
- 排行榜：`boards[]` 支持 `sort` / `update_policy`(`latest|best|sum`) / `period`；分数表含 `period_key`
- Public：`GET .../leaderboards` 发现 boards；`submit`/`top` 尊重 board 策略

## 运维基建（非独立 Feature 首页）

- **时钟**：bootstrap / `GET .../time` 下发 `server_time_unix_ms`
- **整服维护**：`ops_settings_json.maintenance`；写接口统一 `BAAS_MAINTENANCE`（与区服 open/close 正交）
- **Remote Config**：`baas_remote_configs`；与 `feature_configs` 分离（后者仍为服务端权威玩法配置）
- **Telemetry / 运营驾驶舱**：`POST .../telemetry/events`（客户端白名单）；服务端 `emit`；GM「运营驾驶舱」KPI/漏斗/热力/目标（P4-04）
- **规模档 / 部署合格**：创建选 S/M/L（CCU）；见 [`baas_scale_profiles.md`](../runbooks/baas_scale_profiles.md) 与 P4-02

## Public API 鉴权

- `X-Baas-Service-Id` + `X-Baas-Api-Key`（服务端密钥）
- `Authorization: Bearer <player_token>`（玩家操作）

## UI checklist（Passport 对标）

- [ ] 左窄图标栏 + 功能树侧栏
- [ ] 顶栏：功能名 + 配置 ID 复制
- [ ] 右侧配置卡片：开关、表单、保存
- [ ] 功能未启用时显示引导开启
- [ ] 项目卡「休闲服务」入口（仅 casual_baas）

## 验收（Phase 1）

不启拓扑：游客登录 → 读公告 → 收邮件 → 写云存档。
