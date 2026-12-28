# BaaS Feature Config 契约（P4-03 深度 A）

| 项 | 值 |
|---|---|
| 存储 | `baas_feature_configs(service_id, feature_key, config_json)` |
| 校验 | `services/baas/config/validate.py`（Admin 保存 strict） |
| 管理台 | 休闲服务控制台表单（`casual_services_config_forms.js`） |

## 通用枚举

| 字段 | 取值 |
|------|------|
| `sort` | `asc` / `desc` |
| `update_policy` | `latest`（当前值）/ `best`（历史最优）/ `sum`（累加） |
| `period` | `none` / `daily` / `weekly` / `season`（需 `season_id`） |
| `metric` | 自由字符串；建议 `score` / `gold` / `level` / `power` / `custom` |

## 排行榜 `leaderboard`

```json
{
  "boards": [
    {
      "id": "power",
      "name": "战力榜",
      "metric": "power",
      "sort": "desc",
      "update_policy": "best",
      "period": "none",
      "season_id": "",
      "limit": 100,
      "scope": "service"
    }
  ]
}
```

运行时：`submit_score` / `top_scores` **必须**读上述字段；未知 `board_id` 拒绝。

## 其它 Feature

见 Plan P4-03 Wave2–5：economy / achievement / gift / guild / battlepass / periodic_task / pve / arena / gacha / idle / tower / hero / inventory / iap / remote_config / telemetry / compliance / login。

Out：通用条件 DSL、任意 Schema 引擎。
