# P4-03 BaaS 功能可配置化改造

> 真源节奏：Wave0 → Wave1 → Wave2 → Wave3 → Wave4 → Wave5\
> 契约：[`docs/design_specs/baas_feature_config_contract.md`](../../design_specs/baas_feature_config_contract.md)\
> MASTER：见 `OPEN_ITEMS_MASTER.md` Wave H

## 目标

Catalog 主要功能从「JSON 装饰 / 运行时写死」改为「表单可配 + 服务端按配置执行」（深度 A，无通用 DSL）。

## Waves

| Wave | 内容 | 状态门槛 |
|------|------|----------|
| 0 | schema/validate、Admin 保存校验、forms 骨架、契约文档 | pytest validate + JS syntax |
| 1 | 排行榜 board 策略、period_key 迁移、API、表单 | `test_baas_feature_config_p4_03` |
| 2 | economy / achievement / gift | 限购/未知成就/礼包码尊重配置 |
| 3 | guild / battlepass / periodic_task | create_cost / levels / 任务定义 |
| 4 | pve / arena / gacha / idle / tower / hero / inventory | 表单 + 读配置 |
| 5 | remote_config / telemetry / compliance / iap + MASTER 证据 | max_batch / 商品校验 / 证据 JSON |

## 验收 DoD

1. 排行榜 asc+latest / desc+best / sum 与文档一致；旧分迁移可读
2. Catalog 所列 feature 均有专用表单（非默认仅 textarea）
3. 非法配置保存 → 400；Public 缺字段安全默认
4. `node --check` + 相关 pytest PASS；中文无乱码
5. MASTER Wave 行有证据；禁止「UI 有表单、运行时仍写死」标 DONE

## 证据

本地：`docs/evidence/2026-11-24/P4-03_wave_gates.json`（gitignore，本机复验）
