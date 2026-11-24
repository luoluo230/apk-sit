# P4-02：BaaS 规模选型 + 部署合格门禁（联调 / 压测）

| 字段 | 值 |
|------|-----|
| In | 创建项目选规模档；按档给出 API/PG/Redis 推荐配置；一键接口联调；一键业务压测；部署合格判定面板；L 档（10 万 CCU）目标画像与可运行门禁 |
| Out | 本机伪造 10 万 CCU 真跑通并标生产 DONE；topology/GameServer 帧同步压测；购买云主机；跨仓 maclient UI |
| 依赖 | P4-01（区服/多 worker/Redis/PG 池骨架已存在） |
| 首交付 | Wave A（规模模型 + 创建 UI + 推荐配置） |
| 用户诉求映射 | ① 10 万同时在线要什么配置 → L 档画像；② 创建时选规模 → Wave A；③ 一键压测/联调验部署 → Wave B/C |

## 产品承诺（落地后必须满足）

| 用户需求 | Plan 交付物 | 验收口径（缺一不可） |
|----------|-------------|----------------------|
| 知道 10 万同时在线要什么配置 | L 档 `ScaleProfile` + 中文规格表 | 创建/服务器管理页可见；与 `docs/runbooks/baas_scale_profiles.md` 一致 |
| 创建项目时选规模并给配置 | `capacity_tier` 写入项目并锁定（可升档不可降档，或仅运维改） | UI 必选 S/M/L；创建后设置页只读展示推荐配置 |
| 一键接口联调 | Qualify「契约联调」 | 对目标 Base URL 跑 bootstrap→time→guest→mail/announce/remote-config 等；产出 JSON 报告 pass/fail |
| 一键压力测试 | Qualify「业务压测」 | 按档位目标 RPS/并发打真实业务路径（非仅 `/health`）；失败则 **不合格** |
| 检测部署是否合格 | `deployment_qualified` 汇总门禁 | 联调 PASS **且** 压测 PASS **且** 基础设施探针（PG/Redis/health）PASS 才算合格 |
| 架构是否撑得住 | 本 Plan + 档位画像诚实声明 | S/M 可在本仓 compose 证据升 DONE；L 档门禁可跑，**L 合格**须对达到画像规格的环境跑通（无环境则该项 BLOCKED，不得假绿） |

### 容量档位定义（强制语义）

| 档 | `capacity_tier` | 同时在线目标 (CCU) | 设计峰值 RPS（业务） | 典型部署 |
|----|-----------------|-------------------|----------------------|----------|
| S 试玩/内测 | `S` | ≤ 1,000 | ≥ 50 | 单节点 Portal-BaaS + PG（可无 Redis） |
| M 正式小中型 | `M` | ≤ 10,000 | ≥ 500 | ≥2 API 副本 + Redis + PG 池 |
| L 大型 | `L` | ≤ 100,000 | ≥ 5,000（常驻心跳另计） | ≥8 API 节点 + Redis 集群/主从 + PG 主从/池化 + LB |

> **澄清**：P4-01 的「10 万日活骨架」≠ 本 Plan「L=10 万 CCU」。本 Plan 以 **CCU** 为准；日活仅作说明字段。

### L 档推荐规格（写入产品，可随云厂商微调）

| 组件 | 推荐起步 | 门禁探针项 |
|------|----------|------------|
| API 节点 | 8～16 × (8～16 vCPU / 16～32GB)，前置 Nginx/LB | 副本数 ≥ 档位 `min_api_replicas`；`/health/ready` 全绿 |
| PostgreSQL | 主 16～32 vCPU / 64～128GB + 只读 1～2；PgBouncer | 探针可连；池未耗尽；迁移已应用 |
| Redis | ≥8GB 主从或集群 | `REDIS_URL` 可 ping；限流路径走 Redis |
| 网络 | 多 AZ / 滚动发布 | 可选；文档要求 |

**禁止**：仅凭本机 `p4_01_baas_load_smoke`（/health 小流量）将 L 或「部署合格」标 DONE。

---

## Wave 总览

```mermaid
flowchart TD
  A[Wave A 规模档 + 创建/配置建议] --> B[Wave B 一键契约联调]
  B --> C[Wave C 一键业务压测]
  C --> D[Wave D 部署合格面板 + 文档/MASTER]
```

| Wave | 目标 | 本仓可升 DONE 条件 |
|------|------|-------------------|
| A | 档位模型、创建必选、推荐配置 API/UI | pytest + 创建 UI 联通 |
| B | 一键联调 runner + 报告 | 对 local/scale 栈联调 PASS 证据 |
| C | 一键压测 runner + 按档阈值 | S/M 在 compose scale 上 PASS；L 阈值与 runner 就绪 |
| D | 服务器管理「部署合格」面板 + runbook | S/M 端到端合格演示；L 无大集群则 BLOCKED 并写清解除条件 |

---

## Wave A — 规模模型与创建选型

### A1 `ScaleProfile` 真源模块 — [x]

**文件**：`services/baas/scale_profiles.py`（新建，薄模块；不进 helpers 巨石）

- 常量：`TIERS = ("S","M","L")`
- `get_profile(tier) -> { ccu_target, peak_rps, avg_rps, min_api_replicas, recommend: { api, postgres, redis, env }, gates: { contract, load } }`
- `recommend_env(tier) ->` 建议环境变量：`BAAS_WORKERS`、`BAAS_PG_MAXCONN`、`REDIS_URL` 是否必填、compose 文件提示

**验收**：单测覆盖三档字段齐全；L 的 `ccu_target == 100000`。

### A2 项目字段 `capacity_tier` — [x]

- 创建 API/`/admin/projects/create` payload 增加 `capacity_tier`（casual_baas **必填**；topology 可忽略或存空）
- 持久化到 project 文档/表；创建后默认锁定；提供运维级 PATCH（需 `can_edit`）仅允许 **升档**（S→M→L）
- `ensure_service` / runtime-status 返回当前档与 `get_profile` 摘要

**验收**：缺档位创建 BaaS 项目 400；升档成功、降档 400。

### A3 创建项目 UI — [x]

- `project_list.js` 创建弹窗：选 `casual_baas` 后出现规模三选一 + 右侧/下方 **推荐配置摘要**（中文）
- Onboarding wizard 同步（若仍创建入口）
- 项目设置页只读展示当前档 +「查看完整规格」链到 runbook 锚点

**验收**：手工/ DOM 单测或 pytest+模板含 `capacity_tier`；中文无乱码。

### A4 Runbook — [x]

- 新建 `docs/runbooks/baas_scale_profiles.md`（三档表格 + L 规格 + 与 P4-01 DAU 声明的消歧）
- 更新 `casual_baas_services.md` / `deploy_architecture.md` 各加一节链接

**验收**：文档与 `scale_profiles.py` 数字一致（单测或脚本 diff 关键字段）。

---

## Wave B — 一键接口联调（契约）

### B1 `contract_qualify_service` — [x]

**文件**：`services/baas/qualify/contract_runner.py`

对目标 `base_url` + `service_id` + api key 顺序执行（可配置跳过）：

1. `GET /health` + `/health/ready`
2. `GET` bootstrap（public）含 `server_time_unix_ms` / `maintenance`
3. `GET .../time`
4. `POST .../auth/guest`（若维护中则断言 `BAAS_MAINTENANCE` 为预期分支）
5. 公告 / 邮件列表（feature on 时）
6. `GET .../remote-config?since_version=0`
7. `POST .../telemetry/events`（允许 noop）

每步记录：latency_ms、http_status、error_code、pass。

**验收**：pytest 用 Flask test_client 跑 runner → 全 PASS；故意错 key → FAIL 报告。

### B2 管理 API + 脚本 — [x]

- `POST /api/projects/<pid>/baas/services/<sid>/qualify/contract` body: `{ base_url? }`（默认本机/配置）
- CLI：`py -3 portals/common/core/scripts/p4_02_contract_qualify.py --project …`
- 报告写入本地 `docs/evidence/p4_02_contract_*.json`（gitignore）

**验收**：脚本 exit 0 当且仅当报告 `ok=true`。

### B3 GM/服务器管理入口 — [x]

- 服务器管理或 BaaS 运行时页：「一键联调」按钮 → 展示逐步结果
- 不合格时中文说明「哪一步失败、建议检查项」

**验收**：按钮真实调 B2 API，非装饰。

---

## Wave C — 一键业务压测

### C1 压测画像 — [x]

扩展 `scale_profiles.py` / `qualify/load_targets.py`：

| 档 | 并发虚拟用户 | 持续秒 | 目标成功业务 RPS | 成功比 | P99 上限 |
|----|--------------|--------|------------------|--------|----------|
| S | 50 | 30 | ≥ 40 | ≥ 0.95 | ≤ 500ms |
| M | 200 | 60 | ≥ 400 | ≥ 0.95 | ≤ 800ms |
| L | 1000 | 120 | ≥ 4000 | ≥ 0.95 | ≤ 1000ms |

业务混合权重（可调）：guest/login 10%、time 20%、remote-config 15%、mail list 15%、telemetry 20%、bootstrap 20%。**禁止**只用 `/health` 充当业务压测。

### C2 `load_qualify_service` — [x]

**文件**：`services/baas/qualify/load_runner.py` + `scripts/p4_02_load_qualify.py`

- 线程/协程池按档位打目标 Base URL
- 输出：RPS、error_ratio、p50/p95/p99、按路径分解
- 与档位阈值比较 → `pass` / `fail` / `blocked`（目标不可达）

**本仓升 DONE 证据**：

- S：本机或 `docker-compose.baas.yml` PASS
- M：`docker-compose.baas.scale.yml`（多副本+Redis+PG）PASS
- L：runner + 阈值 + 文档就绪；**对 L 环境实测**若无机器 → MASTER 记 `GAP-P4-02-L-LOAD` = BLOCKED（解除：指向达标集群再跑）

### C3 管理 API + UI — [x]

- `POST .../qualify/load` `{ tier?, duration_override? }`（默认用项目 `capacity_tier`）
- 面板展示进度/上次报告；与联调报告并排

**验收**：M 档在 scale compose 上有一条 PASS 证据 JSON；UI 可触发。

---

## Wave D — 部署合格汇总

### D1 `qualify_summary_service` — [x]

合并：infra 探针（health、PG pool、Redis ping、副本提示）+ 最近一次 contract + 最近一次 load。

```text
qualified = contract.ok AND load.ok AND infra.ok
```

- `GET .../qualify/status`
- 项目/服务卡片徽章：合格 / 不合格 / 未测 / L 待大集群

### D2 服务器管理 UI — [x]

- 「部署合格」页签或区块：当前档、推荐配置、一键联调、一键压测、汇总状态、历史报告列表（本地/DB 最近 N 条元数据）

### D3 MASTER / 消歧 — [x]

- `OPEN_ITEMS_MASTER.md` 增加本 Plan Gap 行
- `P4-01` 容量声明处交叉链接：DAU smoke ≠ CCU 合格
- README 计划索引加入 P4-02

### D4 回归门禁 — [x]

- `pytest`：`test_baas_scale_profiles.py`、`test_baas_qualify_contract.py`、`test_baas_qualify_load_s.py`（可用较短 duration 的 fixture 档）
- `py_compile` / `node --check` 变更文件
- 可选：`p4_02_full_qualify_e2e.py` 串起 A–D 对 M 档 scale 栈

---

## 实现分层（防巨石）

| 层 | 放置 |
|----|------|
| 档位真源 | `services/baas/scale_profiles.py` |
| 联调/压测 | `services/baas/qualify/*.py` |
| 路由 | `routes/baas/qualify_api.py`（新建）挂到 admin/baas |
| UI | `server_management_hub.js` / 小模板块；创建弹窗改 `project_list.js` |
| 脚本 | `scripts/p4_02_contract_qualify.py`、`p4_02_load_qualify.py` |
| 文档 | `docs/runbooks/baas_scale_profiles.md` |

---

## 成功标准（整单 DoD）

1. **创建**：BaaS 项目必须选 S/M/L，并看到对应推荐配置（含 L=10 万 CCU 规格）。
2. **联调**：一键跑完核心 Public API 契约，失败步骤可读。
3. **压测**：一键按档位打**业务**路径；S/M 在本仓可给出 PASS 证据；阈值写死在 profile。
4. **合格**：三者汇总后「部署合格」布尔清晰；不合格不能靠改文案变绿。
5. **诚实**：L 无达标集群时 **BLOCKED** 明写解除条件，禁止用 /health smoke 冒充 10 万 CCU。

---

## 测试与门禁

```powershell
cd portals/common/core
py -3 -m pytest tests/test_baas_scale_profiles.py tests/test_baas_qualify_contract.py tests/test_baas_qualify_load_s.py -q
py -3 -m py_compile services/baas/scale_profiles.py services/baas/qualify/*.py routes/baas/qualify_api.py
node --check static/project_list.js
# M 档（需 Docker scale 栈）：
py -3 portals/common/core/scripts/p4_02_load_qualify.py --tier M --base-url http://127.0.0.1:5004
```

---

## MASTER 预挂 ID（实现时写入 `OPEN_ITEMS_MASTER.md`）

| ID | 含义 | 升 DONE |
|----|------|---------|
| GAP-P4-02-A-PROFILES | 档位 + 创建 UI + runbook | Wave A 验收全过 |
| GAP-P4-02-B-CONTRACT | 一键联调 | Wave B + evidence |
| GAP-P4-02-C-LOAD-SM | S/M 业务压测 PASS | Wave C + scale 证据 |
| GAP-P4-02-D-QUALIFY-UI | 合格面板 | Wave D |
| GAP-P4-02-L-LOAD | L=10万 CCU 实测合格 | 对达标集群跑通 C1 L 阈值；否则保持 BLOCKED |

---

## Out / 非目标（再次强调）

- 不在本 Plan 内采购或开通云资源
- 不把 P4-01 `/health` smoke 重标为 CCU 合格
- 不做帧同步 10 万 CCU（属 GameServer/topology 平面）
- 不在无 L 集群时把 `GAP-P4-02-L-LOAD` 标 DONE
