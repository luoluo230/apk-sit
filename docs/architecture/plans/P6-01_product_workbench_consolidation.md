# P6-01：产品工作台收敛

| 字段 | 值 |
|------|-----|
| 状态 | **DONE（Wave 0–4 本机落地）** |
| 创建 | 2026-11-10 |
| 依赖 | P1-06、P3-02、PM 分析（Canvas product-pm-analysis） |
| 真源进度 | [`OPEN_ITEMS_MASTER.md`](./OPEN_ITEMS_MASTER.md) `P6-01-*` |
| 规则 | `.cursor/rules/no-false-completion.mdc` |

## 产品裁决（已拍板）

1. **唯一主轨**：版本与管线四步 `/admin/projects/<id>/versions`
2. **发版中心七步**：发布单详情/进度，禁止并列主 CTA
3. **项目壳「发版」默认链**：`…/versions?env_key=`（非 release-hub）
4. **交付单元**：UI 强制暴露 Scope（环境×渠道×平台）
5. **Non-goal**：任务/文档/社区非主价值；不伪装客户端发布=服务端部署

定位：中小团队 **Unity 客户端热更发版编排控制台**；构建网格 / Ops / BaaS 为插件。

## In / Out

### In

- Wave 0 文档与 MASTER
- Wave 1 导航三分区 + 角色着陆
- Wave 2 一页一主 CTA + 高风险确认 → COMM-P2-7 / OPEN-15 DONE
- Wave 3 Scope 显性化 + 端服对齐条
- Wave 4 发版经营四 KPI 最小面

### Out

- iOS/微信真发、OPS 生产签字、换栈、删除 Journey 路由文件、重做 RBAC 引擎

## Wave 对照

| Wave | MASTER ID | 证据 |
|------|-----------|------|
| 0 | P6-01-W0 | 本文件 + MASTER 索引 |
| 1 | P6-01-W1 | shell_nav + 着陆 |
| 2 | P6-01-W2 / COMM-P2-7 / OPEN-15 | CTA + 确认 |
| 3 | P6-01-W3 | alignment banner |
| 4 | P6-01-W4 | KPI 卡 |

## 侧栏三分区定稿

| 组 id | 标签 | 项 |
|-------|------|-----|
| release_wb | 发版工作台 | overview、versions（主）、builds、release（执行）、release-orders、download-center、release-hub（详情） |
| runtime_ops | 运行与运维 | server-management、agents/actions/diagnostics 或 casual/gm |
| studio_settings | 工作室与设置 | settings、test-devices、channels、tasks、docs、approval、audit、change-governance、community |

## 测试与门禁

- `py_compile` / `node --check`
- `pytest` shell_nav / release_hub / flow_storyline（相关）
- 禁止假完成：无证据不得 DONE

## 变更日志

| 日期 | 变更 |
|------|------|
| 2026-11-10 | 创建；执行 Wave 0–4 |
| 2026-11-10 | Wave0–4 落地：shell_nav 三分区、landing、CTA/确认、alignment banner、release_ops_kpi；`pytest test_shell_nav+landing` PASS |
