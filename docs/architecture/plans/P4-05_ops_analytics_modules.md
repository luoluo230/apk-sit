# P4-05 运营分析台（多模块）

> 承接 P4-04 单页 MVP；MASTER Wave J。

## 判定

单页驾驶舱不够；大盘独立界面 + 本地 SVG 折线/柱状（禁止 Chart.js CDN）。

## Waves

| Wave | 内容 |
|------|------|
| 0 | D3/D7/`churn_d1` 日指标 + `series` / `modules/*` API + `baas_gm_ops_charts.js` |
| 1 | `ops-overview` 瘦总览 + NAV「运营分析」 |
| 2 | `ops-retention` |
| 3 | `ops-funnel` |
| 4 | `ops-features` |
| 5 | `ops-money` + pytest + evidence |

## Out

自助 BI、任意事件探索、金额级 ARPU、跨 env 合并、广告归因。

## 口径

- `churn_d1` = `1 - d1_retention`（D1 cohort>0 时；否则 0）
- 变现指数为事件次数，非法币 ARPU
