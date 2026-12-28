# BaaS 打点事件字典（P4-04 MVP）

权威代码：`services/baas/telemetry/event_names.py`。

## 规则

- 服务端能判定成功的事件 **只** 由服务端 `emit_safe` 写入（`source=server`）。
- 客户端仅可上报 `source=client` 且在白名单内的事件；未知名 → 4xx。
- 环境隔离：按 `baas_services.env_key` 对应的 `service_id` 分库查看，禁止跨 env 混算。

## 事件表

| 事件名 | source | 说明 |
|--------|--------|------|
| login_success | server | 登录成功 |
| session_start | server | 会话开始 |
| app_open | client | 进程启动 |
| tutorial_step | client | props.step |
| tutorial_complete | client/server | 教程结束 |
| stage_enter / stage_clear / stage_fail | server | PVE |
| idle_claim | server | 挂机领取 |
| gacha_pull | server | 抽卡 |
| arena_battle | server | 竞技场 |
| tower_clear | server | 爬塔 |
| task_claim / battlepass_claim | server | 任务/战令 |
| shop_purchase / iap_delivered / iap_fail / gift_redeem | server | 变现 |
| ui_open / load_fail | client | UI/加载 |
| feature_step | client/server | 功能内步骤；props.`feature_key` + `step` |
| ad_show / ad_impression | client/server | 广告展示（impression 归一为 show）；props.`ad_type` / `feature_key` |
| ad_complete / ad_skip / ad_click | client/server | 完播 / 中断 / 点击 |
| ad_revenue | client/server | 收益指数；props.`revenue` |

## 配置

`feature_configs.telemetry`：`max_batch`、`funnel_stage_id`、`goals[]`（metric_key/target/warn_ratio）。

## P4-06 功能目录

见 `services/baas/telemetry/feature_catalog.py`（pve/idle/gacha/arena/tower/task/battlepass）。
