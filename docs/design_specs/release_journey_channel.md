# 发版管线 — 环境×渠道（详情页）

> **主轨**见 [`entrypoint_map.md`](../architecture/entrypoint_map.md) 与 [`version_group_pipeline.md`](version_group_pipeline.md)。  
> 本页为发版步骤**详情 / 诊断**；默认 URL 会 302 到版本与管线 `action=edit_release`。

| 项 | 值 |
|---|---|
| 入口粒度 | 环境 × 渠道（平台在第 1 步选择） |
| 运行 URL | `/admin/projects/{project_id}/environments/{env_key}/channels/{channel_id}/release`（详情） |
| BFF API | `GET /api/projects/{pid}/environments/{env}/channels/{channel_id}/release-journey` |
| 模板 | `project_channel_release_journey.html` |

## 七步模型

| 步 | 名称 | 行为 |
|----|------|------|
| 1 | 选择平台 | Tab Android / iOS |
| 2 | 选择目标版本 | Tab：产物就绪 VC / 历史 Bundle / 当前线上 |
| 3 | 发版计划 | full 环境必填；minimal 可跳过 |
| 4 | 预检 | POST precheck |
| 5 | 发布操作 | 全量 / 灰度 / 指定 Bundle |
| 6 | 验证 | POST verify |
| 7 | 运维 | 回滚到 Bundle / 撤回下线 / 取消发布单 |

## 发布指定 / 撤回 / 回滚

| 操作 | API | 语义 |
|------|-----|------|
| 发布指定 Bundle | `POST .../scopes/{scope_id}/publish-bundle` | 激活历史 Bundle 为线上 |
| 回滚 | `POST .../scopes/{scope_id}/rollback` | 切换到指定历史 Bundle |
| 撤回下线 | `POST .../scopes/{scope_id}/unpublish` | 下线当前线上版本（非回滚） |

## 环境详情入口

实际路由 routes/delivery/pages.py 固定重定向至版本与管线。下线操作在 project_versions_workspace.html 当前所选版本的上线信息旁展示，沿用 version_group_pipeline.md 的布局、按钮及危险色。只在可编辑、非归档、发布单已验证或验证失败且绑定包仍生效时显示。共用二次确认框，展示项目、环境、渠道、平台、版本和实际包，原因必填。拒绝旧请求。已撤下显示「已下线」，有新包显示「已被替换」。旧详情脚本同步接口契约，不新增独立发布入口。

2026-12-29 增量交互约束。沿用当前详情页壳、间距、字族字重行高、字号、对齐换行、颜色边框阴影、图标和现有文案，沿用六档响应式与焦点、悬停、禁用和空错反馈。无新增指标。下线操作只接受本次查询取得的生效包，不取选中的历史包或旧发布单。取消不发送请求，提交携带 expected_active_bundle_id 与原因，无生效包时禁用。失败提示核对，成功重查。回滚同样带前序指针。普通发布仍按发布单审批。原图与真实入口对照未验时保持 PARTIAL。

渠道相关 CTA 深链到 **版本与管线**（打包 / 上线），不再宣传并列「进入构建/发版流程」双主入口。
