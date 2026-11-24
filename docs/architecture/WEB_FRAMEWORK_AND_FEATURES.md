# Web 全站框架与功能清单

> **日期**：2026-11-10  
> **真源**：`portals/common/core/app_new.py`、`services/ops/shell_nav.py`、`routes/**`、`static/**`  
> **入口速查**：[`entrypoint_map.md`](./entrypoint_map.md)（发版五扇门）  
> **说明**：按「框架层 → 导航壳 → 大模块 → 页面 → 按钮/跳转/API」展开；`{id}` = 项目 ID，`{vc}` = VersionCode。

---

## 0. 总览架构

```mermaid
flowchart TB
  subgraph portals [APP_PORTAL_MODE]
    admin[admin 管理端]
    player[player 玩家站]
    forum[forum 论坛]
    allMode[all 合站]
  end
  subgraph adminStack [admin 栈]
    studio[工作室壳 studio]
    project[项目壳 project]
    release[发版子壳 release-only]
    ops[游戏服/拓扑 Ops]
    baas[BaaS 休闲]
  end
  subgraph clients [外部]
    unity[Unity 客户端]
    jenkins[Jenkins]
    agent[Ops Agent]
  end
  admin --> studio
  admin --> project
  project --> release
  project --> ops
  project --> baas
  unity -->|runtime-bootstrap| admin
  jenkins -->|build-complete webhook| admin
  agent -->|heartbeat / 启停| ops
```

### 0.1 技术分层

| 层 | 位置 | 职责 |
|----|------|------|
| 入口 | `app_new.py` `create_app()` | 按 `APP_PORTAL_MODE` 注册 Blueprint；`before_request` 门户隔离 |
| 路由 | `routes/**` | 薄：鉴权、参数、调 Service、渲染 |
| 业务 | `services/**` | 发版、构建、Ops、BaaS、权限 |
| 数据 | `models/**`、`repositories/**`、`data/**` | SQLite/PG、JSON 仓 |
| 壳 UI | `_admin_layout` / `_render_ops_page` + `shell_nav` | 侧栏、面包屑、收藏 |
| 页 JS | `static/project_*.js` 等 | 按钮 → API / 跳转 |
| 模板 | `templates/**` | HTML 骨架 + 内嵌弹窗 |

### 0.2 Portal 模式

| `APP_PORTAL_MODE` | 注册内容 |
|-------------------|----------|
| `admin` | 管理端全套 + 社区后台；无玩家首页 |
| `player` | 玩家公开站 + 社区 |
| `forum` | 论坛；`/` → `/forum` |
| `all` | 管理 + 玩家 + 论坛 |

错门户访问 `/admin` 等会 **302** 到 `ADMIN_PUBLIC_URL`。

### 0.3 服务端模式（项目级 `server_mode`）

| 模式 | 侧栏可见 | Hub |
|------|----------|-----|
| `topology`（默认） | 代理服务 / 动作执行 / 节点诊断 | 服务器管理 · 拓扑 Tab |
| `casual_baas` | 功能配置 / GM | 服务器管理 · BaaS Tab（监控为主） |

过滤真源：`services/baas/project_nav_policy.py`。

### 0.4 鉴权

| 装饰器 | 含义 |
|--------|------|
| `@login_required` | 需登录 |
| `@admin_required()` / `('module')` | RBAC 模块 |
| `can_view_project` / `can_edit_project` | 项目可见/可编 |
| Ops 执行 | 另需 `ops.platform.execute` 等 |

---

## 1. 导航壳（每个侧栏项 = 一个跳转）

真源：`services/ops/shell_nav.py`。

### 1.1 工作室「工作室」组（无项目上下文）

| 文案 | 跳转 |
|------|------|
| 工作台 | `/admin` |
| 消息 | `/admin/notifications` |
| 项目列表 | `/admin/projects` |
| 成员 | `/admin/users` |
| 打包机 | `/admin/jenkins` |
| 站点外壳 | `/admin/site-config` |

### 1.2 项目壳（P6-01 三分区）

| 组 | 文案 | 跳转 |
|----|------|------|
| 发版工作台 | 项目总览 | `…/overview` |
| 发版工作台 | **版本与管线（主轨）** | `…/versions?env_key=`（项目入口默认着陆） |
| 发版工作台 | 构建与产物 / 发版执行 / 发布历史 / 下载中心 | 对应路径 |
| 发版工作台 | 发版详情 | `…/release-hub`（详情，非主 CTA） |
| 运行与运维 | 服务器管理 + topology 或 BaaS 项 | server-mode 过滤 |
| 工作室与设置 | 设置/设备/渠道/任务/文档/审批/审计/社区 | 降权合并 |

### 1.3 发版子壳（进入版本/构建/发版/下载页时侧栏收窄）

| 文案 | 跳转 |
|------|------|
| 版本与管线 | `…/versions?env_key=` |
| 构建与产物 | `…/build-history?env_key=` |
| 发版中心 | `…/release-hub`（兼覆盖 release / release-orders） |
| 下载中心 | `…/download-center` |
| 打包机 | `/admin/jenkins` |
| 返回项目总览 | `…/overview` |

### 1.4 发版主轨顶栏（多页共用 `_release_steps.html`）

| 文案 | 跳转 |
|------|------|
| 版本与管线 | `…/versions?env_key=` |
| 构建与产物 | `…/build-history?scoped=1&env_key=` |
| 去发版 | `…/release?env_key=` |
| 发布历史 | `…/release-orders?env_key=` |
| 下载中心 | `…/download-center?env_key=` |

**产品主轨（四步）**：版本与管线 → 构建 → 发版执行 → 发布历史；发版中心七步为发布单详情面（见 P1-06 / COMM-P2-7）。

---

## 2. 大模块 A — 工作室全局

### 2.1 登录与账号

| 页面 | URL | 按钮/动作 |
|------|-----|-----------|
| 登录 | `/login` | 提交登录 → session → `/admin` |
| 登出 | `/logout` | 清会话 302 |
| 个人资料 | `/profile` | 改资料保存 |

### 2.2 工作台 `/admin`

| 动作 | 行为 |
|------|------|
| KPI / 快捷卡片 | 跳转项目列表、任务、审批等 |
| 进入项目 | `…/overview` |

### 2.3 项目列表 `/admin/projects`

**脚本**：`project_list.js`

| 按钮/链接 | 行为 |
|-----------|------|
| 向导创建 | → `/admin/projects/new/wizard` |
| 创建项目 | 弹窗 → `POST /admin/projects/create` |
| 系统生成凭据 | `POST /admin/projects/generate-credentials` |
| 验证并添加成员 | `GET …/validate-username` + 写入创建载荷 |
| 保存更改 | `POST /admin/projects/update` |
| 删除 / 归档 | `DELETE …/delete/{id}`；`POST …/{id}/archive` |
| 卡片进入 | → `…/overview` |
| 批量导入 CSV | `POST /admin/projects/import-csv` |
| 渠道管理保存/删除 | `POST /admin/channels/create|update`；`DELETE …/channels/delete/{id}` |
| 列表加载 | `GET /admin/projects/list?status=` |

### 2.4 新建项目向导 `/admin/projects/new/wizard`

向导分步：仓库/Unity/渠道/环境/Jenkins 绑定 → 提交 onboarding API → 落项目后进总览。

### 2.5 成员与 RBAC

| 页面 | URL | 动作 |
|------|-----|------|
| 成员 | `/admin/users` | 增删改用户、角色 |
| RBAC | `/admin/rbac` | 模块权限矩阵保存 |

### 2.6 消息 / 审批 / 报表 / 审计 / 设置

| 页面 | URL | 主要动作 |
|------|-----|----------|
| 消息 | `/admin/notifications` | 已读、跳转关联对象 |
| 审批 | `/admin/approval` | 通过/驳回 → `api_approval` |
| 报表 | `/admin/reports` | 筛选导出 |
| 审计 | `/admin/audit-log` | 关键字筛选 |
| 系统设置 | `/admin/settings` | 站点参数保存 |
| 站点外壳 | `/admin/site-config` | 外部门户配置；子页可视化编辑器 |
| 数据看板 | `/admin/dashboard`、`/dashboard` | 图表筛选 |
| 搜索 | `/admin/search` | 全局搜项目/文档 |
| 我的任务 | `/admin/my-tasks` | 任务列表跳转 |
| 产品管理 | `/admin/products`、`/new`、`/{id}/edit` | CRUD 产品 |
| 文档中心 | `/docs`、`/new`、`/{id}`、`/edit`、`/permissions` | 读写与权限 |
| 工作区 | `/workspace` | 个人文件区 |
| 全局下载 | `/download-center` | 下载产物 |
| API 文档 | `/admin/api-docs` | 只读 |

### 2.7 打包机 `/admin/jenkins`

**脚本**：`admin/jenkins_manage.js`

| 按钮 | API |
|------|-----|
| 启动实例 | `POST /api/jenkins-manage/start-instance` |
| 停止 | `POST …/stop` |
| 删除 | `POST …/delete` |
| 新实例向导 | `POST …/start`；端口 `GET …/check-port` |
| 部署环境 | `POST …/deploy-env`；日志 `GET …/deploy-log` |
| 编辑实例 | → `/admin/jenkins/edit` |
| 实例日志 | → `/admin/jenkins/instance-log` |
| Unity 目录锚点 | Legacy `/admin/unity-versions` → `#unity-catalog` |

### 2.8 基础设施节点 `/admin/infra-nodes`

**脚本**：`build_nodes.js`

| 按钮 | API |
|------|-----|
| 构建节点 / 运行节点 / 全部 | 前端筛选 |
| 刷新 | `GET /api/admin/infra-nodes/summary` + list |
| 移除 | `DELETE /api/admin/infra-nodes/{id}` |
| Legacy | `/admin/build-nodes` → 本页 |

---

## 3. 大模块 B — 项目总览与交付配置

### 3.1 项目入口

| URL | 行为 |
|-----|------|
| `/admin/projects/{id}` | **302** → `…/overview` |

### 3.2 项目总览 `…/overview`

**脚本**：`project_overview.js`、`project_delivery.js`

| 按钮/链接 | 行为 |
|-----------|------|
| 刷新 | `GET /api/projects/{id}/overview` |
| 活动 / 查看全部 | → `…/activities` |
| 快捷：发版中心 | → `…/release-hub` |
| 快捷：版本与管线 | → `…/versions` |
| 快捷：构建与产物 | → `…/build-history` |
| 快捷：服务器管理 | → `…/server-management` |
| 邀请成员 / 设置 | → `…/settings?tab=members` |
| 环境卡 · 环境详情 | → `…/environments/{env}` |
| 环境启用/禁用 | 环境 API |
| 矩阵 · 构建 | → channel build 或 versions |
| 矩阵 · 发版 | → channel release / versions |
| Tab 环境/渠道/平台 | `?tab=`；增删启用 + `bootstrap-scopes` |

### 3.3 环境详情 / 运行

| URL | 说明 |
|-----|------|
| `…/environments/{env}` | 环境详情页 |
| `…/environments/{env}/runtime` | 运行概览 |
| `…/overview/runtime` | **302** → 上者 |

### 3.4 项目设置 `…/settings`

| Tab / 按钮 | 行为 |
|------------|------|
| 成员与权限 | 邀请/移除/改角色 → `POST /admin/projects/update` |
| 服务器架构 | 只读/锁定提示；`GET …/server-mode` |
| 交付范围 | 链到 overview 三 Tab |
| 加载 | `GET /admin/projects/get/{id}` |

### 3.5 测试设备 / 下载中心 / 文档嵌入

| 页面 | 动作 |
|------|------|
| `…/test-devices` | 添加/保存/刷新 → `/api/admin/projects/{id}/test-devices` |
| `…/download-center` | 选产物下载 |
| `…/docs` | 嵌入项目文档 |

---

## 4. 大模块 C — 发版（核心）

### 4.1 版本与管线 `…/versions?env_key=`

**脚本**：`project_versions_workspace.js`、`project_version_release_editor.js`  
无 `env_key` → **302** 补 `development`。

#### 页头工具栏

| 按钮 | 行为 |
|------|------|
| 收藏 | 壳层收藏同步 |
| 导出 | 本地 CSV |
| 构建流程 | → `…/environments/{env}/channels/{ch}/build` |
| 构建与产物 | → `…/build-history` |
| 新建版本组 | 弹窗 → `POST …/version-groups/create` |
| 创建版本 | 弹窗 → `POST …/versions/create` |
| 环境筛选 | 整页 `?env_key=` |
| 重置 / 刷新 | 前端筛选 / 重拉列表 |
| 查看本环境全部 | 清交付线矩阵选择 |

#### 版本组管线卡片（VGP 四步：准备→打包→验收→上线）

| 按钮 | 行为 |
|------|------|
| 步骤条点击 | 切换步骤焦点 |
| 去修正配置 / 查看管线 | → `…/versions/{vc}/build-config` 或 `version-groups/build-config` |
| 添加 VersionCode | 创建 VC 弹窗 |
| 修正发版信息 / 填写上线信息 | 打开发版编辑弹窗 |
| 进入打包流程 / 查看打包进度 | → channel build |
| 产物验收 / 查看验收 | 弹窗 → `POST …/versions/{vc}/client-acceptance` |
| 触发构建 | `POST /api/projects/{id}/versions/{vc}/quick-build` |
| 编辑 / 删除版本组 | `POST …/version-groups/update|delete-group` |
| 下载产物 | 产物选择 → apk-download-info |

#### VersionCode 行

| 按钮 | 行为 |
|------|------|
| 发版编辑 / 发版 | 发版编辑弹窗 |
| 构建 | quick-build |
| 详情 | VC 抽屉 |
| 更多 · 发布到线上 | `POST …/release-orders/{oid}/publish` |
| 更多 · 发布公告 | `…/sync-announcement` |
| 更多 · 回滚 | `…/rollback` |
| 更多 · 服务器暂停 | `…/server-maintenance` |

#### 发版编辑弹窗

| 按钮 | API |
|------|-----|
| 保存 | `PATCH …/release-orders/{oid}` |
| 构建 | `POST …/build` |
| 预检 | `POST …/precheck` |
| 发布公告 | `POST …/sync-announcement` |
| 服务器暂停 | `POST …/server-maintenance` |
| 发布到线上 | `POST …/publish` |
| 回滚 | `POST …/rollback` |
| （隐式）确保订单 | `POST …/release-orders` |

#### 数据加载（无独立按钮）

`GET …/versions/list`、`version-groups`、`context-options`、`release-orders`、`delivery-actions`。

### 4.2 构建配置 `…/versions/{vc}/build-config`

| 按钮 | 行为 |
|------|------|
| 分区 Tab | 前端切换（Jenkins～客户端策略） |
| 浏览… | `POST /admin/fs/native-pick` |
| 热更预设 | 填表 |
| 校验 iOS 签名 | `POST …/ios-signing/validate` |
| 刷新预览 | `GET …/runtime-preview`；Jenkins `GET /api/jenkins-manage/list` |
| **保存配置** | `POST …/versions/update` / version-groups/update / platform-config |
| 构建历史链接 | → build-history |

版本组模板页：`…/version-groups/build-config`（有锚点可 302 到单 VC）。

### 4.3 渠道构建 Journey `…/environments/{env}/channels/{ch}/build`

无 `detail=1` → **302** 到 versions；有则渲染进度页。

| 按钮 | 行为 |
|------|------|
| 返回版本与管线 | → versions |
| 平台 Tab | 改 URL 重载 |
| 触发构建 / 重新构建 | quick-build 或 release-order build |
| 停止构建 | `POST /api/build/{num}/stop` |
| 刷新 / 刷新进度 | journey API；可选 SSE `build-events/stream` |
| 打开控制台 | Jenkins `console_url` |
| 管理版本 | → versions |

### 4.4 渠道发版 Journey `…/channels/{ch}/release`

默认 **302** → versions（主路径已收敛）；保留 API/详情能力时：

| 按钮 | API / 跳转 |
|------|------------|
| 创建发布单 | ensure_order |
| 填写发布计划 | → `…/release-orders/{oid}/edit` |
| 发布单详情 | → `…/release-orders/{oid}` |
| 执行预检 | `POST …/precheck` |
| 全量/灰度发布 | `POST …/publish` |
| 扩大至 100% | `POST …/expand-gray` |
| 验证通过/失败 | `POST …/verify` |
| 回滚 Bundle | `POST …/scopes/{scope}/rollback` |
| 撤回下线 | `POST …/scopes/{scope}/unpublish` |
| 取消发布单 | `POST …/cancel` |
| 自动启动 Runtime 并重试 | `POST /api/ops-platform/topology/node/start-remote` + precheck |

### 4.5 发版中心 `…/release-hub`

| 按钮 | 行为 |
|------|------|
| 刷新 | `GET /api/projects/{id}/release-hub` |
| 版本与管线 / 去发版 | → versions / release |
| 待处理单 · 详情 | → 发布单详情 |
| 客户端制品晋级 | `POST …/artifact-promotions`（或审批） |
| 服务端制品晋级 | `POST …/server-artifact-promotions` |
| 部署（服务端） | `POST …/server-releases/{sro}/deploy` |
| 进入生产发版 | → `…/release?env_key=production` |

### 4.6 发版执行 `…/release`（批次控制台）

| 按钮 | 行为 |
|------|------|
| 刷新 | `GET …/release-console` |
| 全选交付线 | 前端 |
| **创建发版批次** | `POST …/release-batches` |
| 展开配置 | 前端；字段变更 `PATCH …/release-batches/{batch}` |
| **执行（主按钮）** | `POST …/release-batches/{batch}/{api_action}` |
| 次要动作 | 同上 `runBatchAction` |
| 辅助 | readiness / next-action GET |

### 4.7 发布历史 `…/release-orders`

| 按钮 | 行为 |
|------|------|
| 去发版 | → release |
| 刷新 | `GET …/release-orders` |
| 详情 | → `…/release-orders/{oid}` |
| 编辑 | → `…/edit`（状态受限） |
| 筛选/搜索 | 重载 GET |
| `…/start` / `new` | 多分支 **302** 收敛到 versions 或编辑页 |

### 4.8 构建与产物 `…/build-history`

| 按钮 | 行为 |
|------|------|
| 返回版本与管线 | → versions |
| 构建流程 | → build journey |
| 刷新 / 重置筛选 | 前端 |
| 批量删除 | `POST /api/build/records/batch-delete` |
| 行 · 编号 / 详情 | `GET /api/build/{num}/detail` |
| 下载产物 | apk-download-info |
| 打开 Jenkins | console_url |
| 删除行 | `DELETE /api/build/{num}` |
| 安装该版本 / 下载日志 | 快捷；日志 `GET /api/build/log/{num}` |
| 产物 Tab | 最新/按构建/按类型 |
| 列表 | `history-by-project` / `history-by-version` |

---

## 5. 大模块 D — 游戏服 / 拓扑 Ops

页面：`routes/ops/pages.py`（需 `PORTAL_SERVER_FRAMEWORKS` 含 topology；RBAC `gm_ops`）。

### 5.1 页面一览

| URL | 中文 |
|-----|------|
| `…/ops` | 运维总览 |
| `…/actions` | 动作执行中心 |
| `…/topologies` | 拓扑列表 |
| `…/topologies/canvas` | 拓扑画布 |
| `…/diagnostics` | 节点诊断 |
| `…/agents` | Agent 控制面 |
| `…/agent-device-local` | 设备 Agent 组 |
| `…/agent-detail` | Agent 详情 |
| `…/change-governance` | 变更治理 |
| `…/topology-bindings` | **302** → 环境抽屉 |

### 5.2 拓扑画布关键按钮（`ops_topology_workbench.html`）

| 按钮 | 行为（概要） |
|------|----------------|
| 一键启动全流程 | 批量远端启动 |
| 一键停止全流程 | 批量停止 |
| 启动服务 | `start-remote` 类 API |
| 查看历史 | 部署版本历史 |
| Agent 与部署 Tab | 检视心跳/部署环境 |
| 部署日志 Tab | 读部署日志流 |
| 保存节点字段 | 端口/启停命令写拓扑 |

### 5.3 动作执行 / Agent

| 区域 | 典型动作 |
|------|----------|
| 动作中心 | 选节点 → 提交动作（需执行权）；审批创建 |
| Agent 列表 | 注册态、心跳、详情跳转 |
| Agent 详情 | 日志、仅当前启动筛选、指令下发 |
| 流程冒烟 | `POST /api/ops-platform/flow-smoke` |

### 5.4 服务器管理 Hub

| URL | 说明 |
|-----|------|
| `/admin/server-management` | 全局 |
| `…/server-management` | 项目内 |

**脚本**：`server_management_hub.js`

| 按钮 | 行为 |
|------|------|
| 游戏服 / 休闲服务 Tab | topologies vs baas-services |
| 刷新 | 列表 API |
| 新建 | 弹窗 POST/PATCH（topology 可 CRUD；baas 项目内多为监控） |
| 部署包下载 | `GET …/deploy-pack/topology`（及 BaaS 变体） |
| 打开 GM / 功能配置 | 导航 baas-gm / casual-services |
| 刷新状态 | `GET …/baas/runtime-status`；realms |
| 上传图标 | `POST /admin/projects/upload-icon` |

---

## 6. 大模块 E — BaaS 休闲

| 页面 | URL |
|------|-----|
| 功能配置 | `…/casual-services`、`…/{service_id}` |
| GM 台 | `…/baas-gm`、`…/{service_id}` |
| 独立门户 | `/admin/baas`（仅 `standalone_app`） |

### 6.1 GM 控制台侧栏区域 → 动作

API 前缀：`/api/projects/{id}/baas/services/{sid}/gm`

| 区域 | 典型按钮 |
|------|----------|
| 运营概览 | 只读 KPI / 公告 |
| 玩家 | 详情、发邮件 |
| 风控 | 解封玩家/IP、解除禁言 |
| 邮件/模板 | 广播、套用、删模板 |
| 房间 | 详情、解散、强制结束、踢人 |
| 排行榜/活动/AFK/留存 | 各类 POST（授予、结算等） |
| 顶栏 | → 休闲配置 / BaaS 首页 |
| 复制服务 ID | 剪贴板 |

公开客户端 BaaS：`routes/baas/public/*`（auth/realms/afk/battle/…）。

---

## 7. 大模块 F — 协作与社区

| 页面 | 动作 |
|------|------|
| `…/tasks`、`/stats` | 任务 CRUD、统计（注意与 studio 路由注册顺序） |
| `/admin/my-tasks` | 跨项目任务 |
| `…/docs`、`/docs*` | 文档读写权限 |
| `/admin/community` | 游戏圈内容管理 |
| `…/change-governance` | 变更单/治理流 |
| `/admin/approval` | 审批通过驳回；Webhook `POST /api/webhooks/approval/{provider}` |

---

## 8. 大模块 G — 公开站（玩家 / 论坛）

| URL | 说明 |
|-----|------|
| `/` | 玩家首页（player/all） |
| `/products` | **302** → `/` |
| `/product/{id}` | 产品详情 |
| `/about/company` | 关于 |
| `/news`、`/news/{id}` | 新闻 |
| `/welfare`、`/welfare/{id}` | 福利 |
| `/forum`、`/forum/{post_id}` | 论坛 |

---

## 9. 客户端与内部接口（非页面按钮）

### 9.1 客户端公开

| API | 用途 |
|-----|------|
| `GET /api/public/runtime-bootstrap` | 启动拉 active bundle / 灰度 / 热更契约 |
| `GET /api/public/release-config` | 发布上下文 + bootstrap 指引 |
| `GET /api/public/unity-contract-manifest` | Unity 契约 |
| `GET /api/public/startup-gate` | 启动门禁聚合 |

必填常见：`game_id`、`game_key`、`env_key`、`channel`、`platform`。

### 9.2 Jenkins / 构建内部

| API | 用途 |
|-----|------|
| `POST /api/internal/jenkins/build-complete` | HMAC 回写构建状态 |
| `GET /api/projects/{id}/build-events` | 轮询 + ETag |
| `GET …/build-events/stream` | SSE |
| `GET /api/internal/metrics/release`、`/metrics` | 监控抓取 |

### 9.3 Legacy 已收敛（不要当主入口）

| Legacy | 替代 |
|--------|------|
| channel build/release（无 detail） | versions |
| `/admin/build`、`…/build` | build-history |
| `/admin/versions` | projects |
| `/admin/build/commercial-release` | overview |
| `POST …/commercial-release/trigger` | quick-build（无 version → 410） |
| `/runtime/version-resolve` | runtime-bootstrap |
| `POST /api/gm-ops/release/*` | ReleaseOrder API |

---

## 10. Blueprint 注册顺序（admin）

`auth` → `home` → `download` → `api` → `workspace` → `docs` → **`admin_routes`**（含子页注册）→ `admin_products` → `build_routes` → `dashboard` → `versions_routes` → `jenkins_manage` → `commercial_release` → `gm_ops_release` → internal\* → **`project_delivery`** → **`register_server_frameworks`(ops/baas)** → `release` scopes → `telemetry`。

同路径先注册者优先（例：项目 tasks）。

---

## 11. 发版动作 → API 快查

| 用户文案 | API |
|----------|-----|
| 触发构建 | `POST /api/projects/{id}/versions/{vc}/quick-build` |
| 预检 | `POST …/release-orders/{oid}/precheck` |
| 发布到线上 | `POST …/publish` |
| 回滚（单） | `POST …/rollback` 或 scope rollback |
| 批次主按钮 | `POST …/release-batches/{batch}/{action}` |
| 制品晋级 | `POST …/artifact-promotions` / `server-artifact-promotions` |
| 客户端验收 | `POST …/versions/{vc}/client-acceptance` |

---

## 12. 关键文件索引

| 主题 | 路径 |
|------|------|
| App 组装 | `portals/common/core/app_new.py` |
| 侧栏 | `services/ops/shell_nav.py` |
| server_mode 滤导航 | `services/baas/project_nav_policy.py` |
| 工作室路由 | `routes/admin_routes.py` |
| 项目列表/向导 | `routes/admin/pages_projects_list.py` |
| 版本/构建历史页 | `routes/admin/pages_project_workspace.py` |
| 交付页 | `routes/delivery/pages.py` |
| 发版 API | `routes/delivery/release_*.py`、`release_orders_api.py` |
| Ops 页 | `routes/ops/pages.py` |
| BaaS | `routes/baas/**` |
| 服务器 Hub | `routes/server_management/**` |
| 版本 UI | `static/project_versions_workspace.js` |
| 发版中心 UI | `static/project_release_hub.js` |
| 发版控制台 UI | `static/project_release_console.js` |

---

## 13. 维护约定

1. **新页面**：先挂 `shell_nav` 或明确 Out；禁止侧栏幽灵入口。  
2. **新按钮**：须接真实 API；禁止装饰态可点无效果。  
3. **发版路径**：优先改 versions / release / release-hub；勿复活 Legacy 为唯一入口。  
4. **与本文冲突**：以代码路由与 `shell_nav` 为准，并回写本节。
