# Closure Gate — BLOCKED 豁免说明

| 字段 | 值 |
|------|-----|
| 更新 | 2026-11-24（成熟度提升：撤销 iOS/微信产品排除） |
| 适用范围 | `run_plan_closure_gate.py` / CI `plan closure gate` |

## 平台真发（已解 Capability）

下列项 **不再** 因「产品排除」永久 `--allow-blocked`：

| 平台 | MASTER ID | 本仓状态 |
|------|-----------|----------|
| iOS | `GAP-P2-02-E2E-01`, `C-P1-4`, `GAP-E2E-IOS-01`, `OPEN-2026-11-10-28` | **PARTIAL** — 等打包机 E2E |
| 微信小游戏 | `GAP-E2E-MG-01`, `GAP-P0-02-S5-01` | **PARTIAL** — 等 Agent E2E |

Capability：`can_build=true`。缺机时 UI/API 通过 `assert_build_ready` 明确失败，不假装已商业闭环。  
接入：[`packaging_agents_onboarding.md`](../../runbooks/packaging_agents_onboarding.md)。

## 仍允许 gate 跳过的类别

仅 **运维签字 / 无 Docker / 跨仓** 等不可抗项（Wave A OPS 队列等）可在 CI 使用有限 `--allow-blocked`；**不**覆盖上述平台假绿。

## 约束

1. 无 IPA / 微信发布证据前，MASTER 平台项保持 PARTIAL，禁止标 DONE。
2. 本说明 **不**免除 Wave A 生产库、Secret、多 worker 等 P0 运维签字。
3. 平台 E2E 绿后：MASTER → DONE，并去掉 CI 对该平台 ID 的任何 blocked skip。

## 复验命令

```bash
cd portals/common/core
py -3 -m pytest tests/test_platform_capability.py -q
py -3 scripts/run_plan_closure_gate.py
```
