# 全栈改造落地计划索引

**P7 开发者平台续作**　按 [执行计划](https://chatgpt.com/space/page_623038ab0e4c81918842fa1def06f75d) 的 04C → 04D → 05A → 05B → 06A 顺序推进。01C、06B 单列外部证据，04E 暂缓。[阶段进度与证据](OPEN_ITEMS_MASTER.md#p7)。

> 由 [`full_stack_expert_review.md`](../full_stack_expert_review.md) 拆分而来。  
> 每个子文档均可 **单独开 Plan / 开 PR**；依赖关系见下表。

**用法**：在 Cursor Plan 或排期表中引用 `docs/architecture/plans/Px-xx_*.md` 作为任务真源。

> **未完成项可执行 Plan（必读）**：**[`P5-01_remaining_open_closure.md`](./P5-01_remaining_open_closure.md)** — 全部非 DONE 的 Step/命令/证据路径。  
> **进度表**：**[`OPEN_ITEMS_MASTER.md`](./OPEN_ITEMS_MASTER.md)** — DONE/BLOCKED/DEFERRED 状态；升 DONE 须证据门禁。  
> **禁止假完成**：`.cursor/rules/no-false-completion.mdc`（`alwaysApply`，每次任务必读）。  
> **Closure 辅源**：Plan 里的 `[x]` **不等于线上可用**。假绿对照见 **[`PLAN_CLOSURE_STATUS.md`](../PLAN_CLOSURE_STATUS.md)** — 与 MASTER/P5-01 冲突时以 **P5-01 + MASTER + 禁止假完成 rule** 为准。
---

## 1. 计划总览

| ID | 文档 | 优先级 | 预估 | 依赖 | 解决评审项 |
|----|------|--------|------|------|------------|
| REF | [REF_domain_model_and_ops.md](./REF_domain_model_and_ops.md) | — | — | — | 领域模型、决策表、大厂对照（只读参考） |
| P0-01 | [P0-01_production_security_hardening.md](./P0-01_production_security_hardening.md) | P0 | 1–2 周 | 无 | W-P0-1, W-P0-2, W-P0-5 |
| P0-02 | [P0-02_config_registry_migration.md](./P0-02_config_registry_migration.md) | P0 | 2–4 周 | 无 | W-P0-3, W-P0-4, 双/三存储 |
| P1-01 | [P1-01_ops_helpers_split.md](./P1-01_ops_helpers_split.md) | P1 | 2–3 周 | P0-02 可选 | W-P1-1 |
| P1-02 | [P1-02_project_onboarding_wizard.md](./P1-02_project_onboarding_wizard.md) | P1 | 2 周 | P0-02 建议 | 初始化 8–12 步 → 1 向导 |
| P1-03 | [P1-03_platform_capability_registry.md](./P1-03_platform_capability_registry.md) | P1 | 1–2 周 | 无 | W-P2-3, 18 vs 3 平台 |
| P1-04 | [P1-04_dev_delivery_simplification.md](./P1-04_dev_delivery_simplification.md) | P1 | 1–2 周 | P1-01 部分 | W-P1-4, Dev 发版 5–8 步 |
| P1-05 | [P1-05_node_registry_unification.md](./P1-05_node_registry_unification.md) | P1 | 2 周 | P0-02, build_grid | W-P1-3, W-P2-4 |
| P1-06 | [P1-06_release_flow_clarity.md](./P1-06_release_flow_clarity.md) | P1 | 4–6 周 | 现有 release hub | 发版主线清晰化 |
| P2-01 | [P2-01_server_release_plane.md](./P2-01_server_release_plane.md) | P2 | 4–8 周 | P1-01, P1-05 | 服务端发布 gap |
| P2-02 | [P2-02_client_bootstrap_consolidation.md](./P2-02_client_bootstrap_consolidation.md) | P2 | 3–4 周 | P0-01 | C-P1-1, C-P1-2 |
| P2-03 | [P2-03_observability_incident_loop.md](./P2-03_observability_incident_loop.md) | P2 | 2–4 周 | P2-01 可选 | Prod 事故、自动回滚 |
| P3-03 | [P3-03_commercial_release_hardening.md](./P3-03_commercial_release_hardening.md) | P3 | 3–5 周 | P0/P1-06/P2-03 | 商业发版缺口收口（排除 iOS/微信） |
| P4-01 | [P4-01_baas_ops_scale_realms.md](./P4-01_baas_ops_scale_realms.md) | P4 | 分期 Wave A→C | P3-03 可选 | BaaS 选型分流/一键部署/容量/逻辑区服 |
| P4-02 | [P4-02_baas_scale_qualify_gates.md](./P4-02_baas_scale_qualify_gates.md) | P4 | Wave A→D | P4-01 | 规模档 S/M/L（含 10 万 CCU）+ 一键联调/压测 + 部署合格门禁 |
| P5-01 | [P5-01_remaining_open_closure.md](./P5-01_remaining_open_closure.md) | P5 | 持续 | MASTER 非 DONE | 未完成项正式闭环（纠正空延期） |
| P6-01 | [P6-01_product_workbench_consolidation.md](./P6-01_product_workbench_consolidation.md) | P6 | 1–2 周 | P1-06 / PM 分析 | 产品工作台收敛（主轨/导航/CTA/端服/KPI） |
| P7 | [全站产品化、架构治理与上线验收](./OPEN_ITEMS_MASTER.md#p7) · [四入口台账](../../design_specs/p7_surface_inventory.md) | P7 | 按批验收 | P6-01、P4-02、P5-01 | 建项、角色环境、全站统一设计、存储和交付验证 |

---

## 2. 推荐执行顺序

```mermaid
flowchart LR
  P001[P0-01 安全加固]
  P002[P0-02 Config Registry]
  P101[P1-01 Ops 拆分]
  P102[P1-02 Onboarding Wizard]
  P103[P1-03 Platform Capability]
  P104[P1-04 Dev 发版简化]
  P105[P1-05 Node Registry]
  P201[P2-01 Server Release]
  P202[P2-02 Client Bootstrap]
  P203[P2-03 观测闭环]

  P001 --> P002
  P002 --> P101
  P002 --> P102
  P002 --> P105
  P103 --> P105
  P101 --> P104
  P101 --> P201
  P105 --> P201
  P001 --> P202
  P201 --> P203
```

**最小可上线路径（内网 Android Dev）**：P0-01 → P1-04 → P1-02  
**最小可上线路径（Prod 客户端发版）**：P0-01 → P0-02 → P1-03 → P1-04 → P2-03  
**完整三平面**：上述 + P1-01 → P1-05 → P2-01 → P2-02

**本轮上线前收敛**：[P3-01_workstation_convergence.md](./P3-01_workstation_convergence.md) 导航/环境；[P3-02_workstation_ui_commercial.md](./P3-02_workstation_ui_commercial.md) 按 [workstation_ui_system.md](../../design_specs/workstation_ui_system.md) 收商业 UI。不重开 P0–P2，也不把 iOS、微信真发、游戏服进程启动算进本轮。

---

## 3. 每个 Plan 文档结构（统一模板）

子文档均包含：

1. **目标与评审项映射**
2. **范围**（In / Out）
3. **前置条件**
4. **分步实施**（Step 1…N，含改哪些文件、验收标准）
5. **测试与门禁**
6. **回滚策略**
7. **完成定义（DoD）**

### 3.1 实现规范（Skill / Rule）

执行任一 Plan 时必须遵守：

| 类型 | 路径 | 用途 |
|------|------|------|
| **Skill** | `.cursor/skills/architecture-plan-implementation/SKILL.md` | 工作流：读 Plan → 单 Step 实现 → 验收 → DoD |
| **标准** | `.cursor/skills/architecture-plan-implementation/STANDARDS.md` | 可读性、分层、文件大小、注释、UTF-8 中文 |
| **清单** | `.cursor/skills/architecture-plan-implementation/CHECKLIST.md` | 每 Step 门禁勾选 |
| **Rule（全局）** | `.cursor/rules/architecture-plan-implementation.mdc` | 禁止巨石文件、单 Step 范围、乱码 |
| **Rule（Python）** | `.cursor/rules/architecture-plan-python-layers.mdc` | routes / services / repositories 分层 |
| **Rule（前端）** | `.cursor/rules/architecture-plan-frontend.mdc` | JS 拆分、中文 UI、node --check |

与安全改动流程叠加：`.cursor/rules/safe-change-workflow.md`（语法检查、最小补丁）。

---

## 4. 与现有文档关系

| 文档 | 关系 |
|------|------|
| `full_stack_expert_review.md` | 评审结论总览；细节以本目录 Plan 为准 |
| `full_stack_gap_analysis.md` | 2026-07-22 迭代 closure；与 Plan 互补 |
| `full_release_chain_architecture.md` | 主键与八段闭环真源 |
| `build_release_ownership.md` | 七层字段归属；P0-02 / P1-02 需对齐 |
| `distributed_build_grid_p1_p5.md` | P1-05 构建网格扩展参考 |

---

## 5. 变更记录

| 日期 | 说明 |
|------|------|
| 2026-07-24 | 由 expert review 拆分为 10 份可执行 Plan + 1 份 REF |
| 2026-07-24 | §3.1 增加 architecture-plan-implementation skill 与 rules |
| 2026-10-29 | 增加 P3-01 工作站收敛，作为上线前最后一轮 |
| 2026-10-29 | 增加 P3-02 管理端商业 UI 统一（规范 + 分波改造） |
