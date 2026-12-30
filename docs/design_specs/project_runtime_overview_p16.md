# P16 环境运行概览 — A0 建档与 MVP-A 验收

## 真源

| 项 | 值 |
|---|---|
| 设计图 | `docs/design_assets/project_management/P16_environment_runtime_overview.png` |
| 基准视口 | 1680 × 960 |
| Canonical URL | `/admin/projects/{project_id}/environments/{env_key}/runtime` |
| 运行详情入口 | 发布单与总览直达上述环境页，保留渠道、平台与高亮参数 |
| BFF API | `GET /api/projects/{id}/environments/{env_key}/runtime-overview` |
| 模板 | `project_environment_runtime.html` |
| 样式 | `project_environment_runtime.css` + `pm-filter-bar` + `pm-kpi` + `pm-table` + `pm-right-rail` |
| 脚本 | `project_environment_runtime.js` |

## 2026-12-30 入口回归清单

- 沿用项目外壳、侧栏与标题。桌面筛选条保持原顺序与间距，窄屏允许换行，375 和 390 宽度环图改为单列，表格在容器内滚动。
- 保留字体、字号层级、对齐、颜色、边框、图标、悬停与禁用样式、文案和空态。筛选框不丢失输入，刷新与搜索仍调用运行详情 API，沿用真实采样和原刷新频率。
- 检查 375、390、768、1280、1440、1920 宽度无整页横向溢出，桌面布局不变。本轮不重做桌面设计。

### 本次浏览器检查

| 检查 | 结果 |
|---|---|
| 375、390 宽度筛选条和环图 | PASS，筛选项换行，环图单列并显示图例 |
| 768、1280、1440、1920 宽度页面 | PASS，无整页横向溢出，桌面沿用原布局 |
| 搜索与刷新 | PASS，服务关键词送达运行详情 API，异步回读保留输入 |
| 对照范围 | 参考 P16 桌面图。项目外壳、真实空数据、卡片样式沿用当前版本。未进行整页像素复刻验收 |

证据见 `portal-cleanup/04D/matrix2/surface-7-375.png`、`surface-7-1440.png` 和 `current-extra/measurements.json`。

## MVP-A 范围

| 模块 | MVP-A | Phase 2 |
|---|---|---|
| 四维筛选 + 刷新 | PASS | — |
| KPI 五卡 | PASS | 较昨日趋势 |
| 服务实例表 | PASS | — |
| 右侧告警摘要 | PASS | — |
| 右侧当前阻断 | PASS | — |
| 右侧快速操作 | PASS | — |
| 环形图 / sparkline | — | Phase 2 |
| 值班 / 变更 / 风险 | — | Phase 2 |

## 与 P02 / 环境管理边界

- **P02** `/overview`：多环境交付摘要卡
- **P16** `/environments/{env}/runtime`：单环境 ops 运行态（必须锁定 env_key）
- **环境配置** `/overview?tab=environments`：环境 CRUD + 交付范围

## 数据质量

- 有 `gm_ops` 权限且 agent 在线：展示 live KPI
- 无 ops 权限或 probe 缺失：`data_quality.metrics_missing=true`，禁止伪造 live 曲线

## 验收清单（MVP-A）

| ID | 项 | 结果 |
|---|---|---|
| R01 | KPI 来自 ops 或显式 missing | PASS (BFF + unit test) |
| R02 | 服务表操作链到 agents/diagnostics | PASS |
| R03 | 阻断合并 delivery + runtime | PASS |
| R04 | 侧栏「运行概览」→ runtime 深态 | PASS |
| R05 | P02/P03「进入运行工作台」入口 | PASS |
