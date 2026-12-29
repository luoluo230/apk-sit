# 项目发版控制台

| 项 | 值 |
|---|---|
| 路由 | `/admin/projects/{project_id}/release` |
| BFF API | `GET /api/projects/{pid}/release-console` |
| Batch API | `/api/projects/{pid}/release-batches` |
| 模板 | `project_release_console.html` |
| 主脚本 | `project_release_console.js` |

## 布局 — 三区

| 区域 | ID | 职责 |
|------|-----|------|
| 左 ScopePanel | `#rcScopePanel` | 环境单选；渠道×平台矩阵多选；线上版本/就绪灯 |
| 中 ConfigWorkspace | `#rcConfigWorkspace` | 6 折叠配置区块 |
| 右 ExecutionRail | `#rcExecutionRail` | 就绪清单、唯一主 CTA、批量进度、失败线 |

## 配置区块

1. **发版元信息**（共享）：reason_type、owner、release_window、工单关联、对内说明
2. **发版公告**（共享）：title、body、effective_at、audience；发布时可选同步 GM
3. **客户端配置**（按线 Tab）：version_id 摘要 + 跳转 build-config
4. **服务端配置**（共享）：server_artifact、topology、deploy_server_with_client
5. **发布策略**（共享）：全量/灰度、validation_plan、rollback_plan
6. **执行预览**（只读）：子 ReleaseOrder 摘要、Jenkins 参数预览

## Batch 状态机

`draft` → `building` → `artifacts_ready` → `prechecking` → `ready` → `publishing` → `published` → `verifying` → `completed`

部分失败：`partial_failed`（子 order 明细标红，可重试失败线）

聚合规则：取所有子 order 的「最慢/最差」状态；任一失败且其余成功 → `partial_failed`。

## 权限（环境级 RBAC）

沿用 `release_policy_service` 的 `form_depth` / `require_approval`。生产发布需二次确认 + 变更摘要。

## 迁移

| 旧 URL | 新 URL |
|--------|--------|
| `.../environments/{env}/channels/{ch}/build` | `/release?env=&channel=&platform=&phase=build` |
| `.../environments/{env}/channels/{ch}/release` | `/release?env=&channel=&platform=&phase=publish` |
| `/release-orders/start` | `/release?intent=...` |

Journey 页保留 deprecated banner；侧栏新增「发版」置顶入口。

## UI checklist（11 维）

- [ ] 布局：左 280px / 中 flex / 右 320px；≥1280px 三列同屏
- [ ] 间距：panel padding 16px；区块 gap 12px
- [ ] 字体：继承 pm-shell；标题 18px/600；正文 14px/400
- [ ] 字号层级：h1 发版控制台；h2 区块标题；label 12px
- [ ] 对齐：左栏 label 左对齐；表单 field 纵向 stack
- [ ] 颜色：主 CTA `--pm-accent`；危险 `--pm-danger`；就绪绿/阻塞红
- [ ] 图标：侧栏 nav_release；折叠 chevron；状态灯 dot
- [ ] 响应式：<1024px 右栏折叠为底部 drawer
- [ ] 交互：hover 行高亮；选中线 checkbox；disabled 主 CTA tooltip
- [ ] 空/错/加载：未选环境「请先选择环境」；API 错误 toast；骨架屏
- [ ] 文案：区块标题与 plan 一致；prod 确认弹窗含版本/B bundle diff 摘要

## 验收

- 单项目 `/release` 完成：选 env → 勾选 ≥2 线 → 填配置 → 构建 → 预检 → 发布
- batch 与子 ReleaseOrder 审计可关联
- 旧 URL redirect 无 404
- `release_policy` 与控制台 policy 显示一致

## P7-03 批次风险与范围校验 · 基线 31bb37e7

本次增量仅修正现有控制台的批次选择、权限、确认、保存和错误恢复。沿用三区布局及上面的操作契约，确认对话框复用 P7 共享组件。此页面没有独立批准稿，不列入 15 屏设计签收。

- 左侧只显示已启用环境。进入的 env 与 env_key 一致，batch_id 必须属于当前项目和环境，切换前等待保存成功，失败保留原数据。无批次清空旧编号、预览与操作。交付线点标签只切换一次。
- 中区只读用户禁止编辑。批量创建失败时子单、批次、审计共同回退。失败的保存不能继续执行。关闭页面时提示未保存的变更。
- 右侧发布、回滚、取消显示项目、环境、渠道、平台、影响及恢复方式，勾选后才执行。存在失败线或没有可执行记录时显示具体结果，提交时阻止重复请求。切换焦点及 Esc 恢复，窄屏可滚动，危险与一般状态区分。
- 用隔离 SQLite 和 Chrome 验证跨环境拒绝、无权限、批次原子性、确认取消、失败恢复、刷新回读。严禁把测试记录视为实发证据。

### 本地验收记录 · 2026-12-29 · PARTIAL

- Chrome 隔离站点访问 `/admin/projects/batchqa/release`，实际读取 `release-console`、`release-batches/<id>`、`readiness` 和 `next-action`。375、390、768、1280、1440、1920 宽度无横向溢出。390 单列及 1440 三区截图已核对，危险操作红色，主操作蓝色。没有单独的设计图，无法签收逐像素一致。
- `scripts/workstation_browser_gate.py` 通过单线选择、创建、保存失败拦截、重试、Esc 焦点恢复、刷新回读、换环境清空、深链、二次确认和取消后子单与审计检查。仅注入一次 PATCH 失败，其余使用真实临时服务和数据库。
- `tests/test_p7_01b_project_routes.py` 覆盖只读和越权、环境冲突、子单写入回退、旧版本拒写、取消失败不误报。仍需多线真实构建、审批、发布、回滚和视觉验收。
