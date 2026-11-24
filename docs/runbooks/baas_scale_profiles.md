# BaaS 规模档位与部署合格

真源代码：`portals/common/core/services/baas/scale_profiles.py`  
可执行 Plan：`docs/architecture/plans/P4-02_baas_scale_qualify_gates.md`

## 与 P4-01「10 万日活」消歧

| 声明 | 含义 |
|------|------|
| P4-01 `GAP-P4-01-PROD-SCALE` | **日活**骨架 + 本机 `/health` smoke，**不是** CCU 合格 |
| 本 runbook / P4-02 | 以 **同时在线 CCU** 与 **业务路径压测** 判定部署是否合格 |

## 档位一览

| 档 | CCU | 峰值业务 RPS | 最低 API 副本 | Redis |
|----|-----|--------------|---------------|-------|
| S | ≤ 1,000 | ≥ 50 | 1 | 可选 |
| M | ≤ 10,000 | ≥ 500 | 2 | 必填 |
| L | ≤ 100,000 | ≥ 5,000 | 8 | 必填（集群/主从） |

## L 档推荐规格 {#l}

- **API**：8～16 × (8～16 vCPU / 16～32GB)，前置 Nginx/LB  
- **PostgreSQL**：主 16～32 vCPU / 64～128GB + 只读 1～2；PgBouncer  
- **Redis**：≥8GB 主从或集群  

无达标集群时，`GAP-P4-02-L-LOAD` 保持 **BLOCKED**；禁止用本机 health smoke 冒充。

## 一键门禁

```powershell
# 契约联调
py -3 portals/common/core/scripts/p4_02_contract_qualify.py --help

# 业务压测（默认 smoke；生产合格用 --full）
py -3 portals/common/core/scripts/p4_02_load_qualify.py --tier M --smoke
```

合格规则：`联调 PASS ∧ 压测 PASS ∧ 基建探针 PASS`。  
服务器管理 → BaaS 监听 →「部署合格」面板可触发。
