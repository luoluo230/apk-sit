# P4-04 运营打点驾驶舱（MVP）

> 事件字典：[`baas_telemetry_event_dictionary.md`](../../design_specs/baas_telemetry_event_dictionary.md)\
> MASTER：Wave I

## Waves

| Wave | 内容 |
|------|------|
| 0 | 字典 / emit / source 列 / telemetry goals 配置 |
| 1 | 服务端权威埋点 |
| 2 | 日聚合 + cockpit API |
| 3 | 目标与建议引擎 |
| 4 | GM 驾驶舱 UI |
| 5 | 客户端契约 + pytest + MASTER 证据 |

## DoD

见实施 Plan：环境隔离、emit no-op、KPI/漏斗/热力/目标色、client 白名单、门禁 PASS。
