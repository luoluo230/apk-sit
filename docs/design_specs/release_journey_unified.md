# 发布主路径（Release Journey Unified）

> **入口真源**：[`docs/architecture/entrypoint_map.md`](../architecture/entrypoint_map.md)。  
> **产品主轨（P6-01）**：唯一主操作台 = **版本与管线四步**（准备 → 打包 → 验收 → 上线）。  
> 渠道 Journey / 发布单详情 = **历史跳转或步骤详情**，不是并列主入口。

## 主轨 vs 详情页

| 角色 | URL | 说明 |
|------|-----|------|
| **主轨** | `/admin/projects/{id}/versions?env_key=` | 四步状态机；打包 / 上线主 CTA |
| 发版中心 | `/admin/projects/{id}/release-hub` | 线上 Bundle + 进行中发布单详情 |
| 发版执行 | `/admin/projects/{id}/release` | 勾选交付线执行 |
| 构建详情 Journey | `.../channels/{ch}/build?detail=1` | 打包步骤进度；无 `detail=1` 时 302 回主轨 |
| 发版详情 Journey | `.../channels/{ch}/release` | 302 → 主轨 `action=edit_release` |

构建与发版在**业务上可分开操作**（可重打、隔日再发），但**数据上**每次构建仍挂发布单，Jenkins 统一走 `request_build`。

## 三阶段模型

交付按 **准备 → 构建 → 发版** 理解；发布单是贯穿三阶段的审计容器（一次 Delivery Attempt）。

```mermaid
flowchart TD
  subgraph prep [准备]
    P1[选环境 env_key]
    P2[版本组配置管线]
    P3[创建 VersionCode]
  end
  subgraph build [构建_可重复]
    B1[创建或复用 draft 发布单]
    B2[填写计划_dev可极简]
    B3[触发 Jenkins]
    B4[building]
    B5[artifacts_ready]
  end
  subgraph release [发版_针对某次构建]
    R1[precheck]
    R2[审批_生产]
    R3[publish]
    R4[verify]
  end
  P1 --> P2 --> P3 --> B1 --> B2 --> B3 --> B4 --> B5
  B5 --> R1 --> R2 --> R3 --> R4
  B5 -.->|重新构建| B3
```

## 用户意图 → 入口

| 用户意图 | 入口 | 行为 |
|----------|------|------|
| 看清发到哪一步 | 版本组管线卡 | 四步状态机 |
| 编包 / 重编 | 轨上「打包」 | quick-build + 步骤检测（详情可用 Journey） |
| 产物就绪要上线 | 轨上「上线」 | 发版编辑 / 发布 |
| 看线上与下一步 | 发版中心 | Runtime + storyline |
| 发布指定历史版本 | 发版编辑 · 选 Bundle | publish-bundle API |
| 撤回下线 | 发版编辑 · 运维 | unpublish API |

旧入口 `/release-orders/start?intent=` 重定向到主轨或对应详情。

## 标准七步（含阶段标注）

| 步骤 | 阶段 | 做什么 | 主要页面 |
|------|------|--------|----------|
| 1 | 准备 | 选 VC（必须先有 env_key） | 版本与管线 |
| 2 | 准备 | 版本组管线就绪 | build-config |
| 3 | 构建前 | 填发布计划（dev=minimal / prod=full） | 发布单编辑 |
| 4 | 构建 | 触发 Jenkins | 四步「打包」/ 详情 Journey |
| 5 | 发版 | 预检 | 发布单详情 / 上线轨 |
| 6 | 发版 | 发布（生产需审批） | 同上 |
| 7 | 发版 | 可选验证 | 同上 |

## URL 参数契约

| 参数 | 用途 |
|------|------|
| `env_key` | 环境 canonical key |
| `channel_id` | 渠道 ID |
| `platform` | 平台小写 ID |
| `version_id` | **VersionCode 主键**（创建/构建/预检） |
| `release_order_id` | 发布单主键 |
| `intent` | `build` 触发构建；`release` 继续发版（默认） |
| `detail` | Journey：`1` 渲染详情，否则回主轨 |
| `version_name` / `version_code` | 只读展示，不作为创建依据 |

Helper：`static/delivery_scope.js` → `DeliveryScope.buildQuery()` / `parseQuery()`

## 页面职责

| 页面 | 角色 |
|------|------|
| 版本与管线 | **唯一主操作台**（四步轨） |
| 版本组管线配置 | 准备步骤（构建参数唯一可写源） |
| 发布单编辑 | 计划填写（full 环境或首次必填时） |
| 发布单详情 / Journey 详情 | 执行诊断：构建中 / 预检 / 发布 / 验证 |
| 发布历史 | 列表管理 |
| 构建与产物 | 只读查看 + 下载 |

## 删除/降级入口

- `/release-orders/new` 无 version_id → 重定向 `/versions?hint=pick_vc`
- `/versions/{id}/workflow` → 重定向主轨或 `release-orders/start?intent=build`
- 环境详情矩阵 → 深链版本与管线（不再用「开始发布」作并列主入口文案）
- 渠道 `build` / `release` 无 `detail=1` → 302 主轨

## Dev/Test vs Prod

| | Dev/Test | Prod |
|---|----------|------|
| form_depth | minimal | full |
| 审批 | 无 | 预检后 awaiting_approval |
| 表单字段 | 目标+原因+负责人 | +验证/回滚/灰度 |
| 构建入口 | 四步轨一键打包 | 须先填计划再构建 |

## 发布单详情阶段条

三阶段标签：**准备 | 构建 | 发版**（映射 `phase_index` 0/1/2）
