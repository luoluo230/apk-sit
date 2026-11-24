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

渠道相关 CTA 深链到 **版本与管线**（打包 / 上线），不再宣传并列「进入构建/发版流程」双主入口。
