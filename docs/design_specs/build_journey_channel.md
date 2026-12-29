# 构建管线 — 环境×渠道（详情页）

## 05B.2 构建历史与轮询

- 2026-12-29 增量修改，保留原页面与视觉。发布单触发成功后由 `order_build_sync.request_build` 写入实例、任务、构建号、项目、发布单、VersionCode、版本名、渠道、平台、环境和操作者。不向构建关联表复制完整参数。旧记录缺失的标识可用关联版本补齐，旧时点未记录的配置无法追溯。
- 指定版本时只展示其自身记录。无版本的渠道查询须同时匹配渠道、平台和环境。历史读取不补写安装包，归档仍由发布单构建状态同步或显式补归档处理。按提交时间排序，跨 Jenkins 任务时不比较任务编号大小来判定新旧。
- 渠道构建详情通过 `build-events` 和 `build-events/stream` 发送当前选择，轮询时间不计入 ETag。离页与重选时撤销请求、关闭事件流、清除定时器。流断开后 3 秒再请求。
- Chrome 隔离归档见 04C/workstationM.log。#8419、#8421、#8422 按创建顺序归档，#8421 失败日志可读，成功重试后详情展示 #8422。已验轮询、304、SSE 结束、五类选择不符时不借用构建和读取前后关联表一致。04C/suite45.log 共 227 项通过。未触发真实打包。

> **主轨**见 [`entrypoint_map.md`](../architecture/entrypoint_map.md)。  
> 无 `?detail=1` 时 302 → `/versions?...&action=focus_build`；本页仅打包步骤进度详情。

| 项 | 值 |
|---|---|
| 入口粒度 | 环境 × 渠道（平台在第 1 步选择） |
| 运行 URL | `.../channels/{channel_id}/build?detail=1`（详情） |
| BFF API | `GET /api/projects/{pid}/environments/{env}/channels/{channel_id}/build-journey` |
| 模板 | `project_channel_build_journey.html` |

## 六步模型

| 步 | 名称 | 完成条件 |
|----|------|----------|
| 1 | 选择平台 | `platform` query 已选 |
| 2 | 检查管线 | `pipeline_ready=true` |
| 3 | 选择 VersionCode | `version_id` 已选 |
| 4 | 触发构建 | 调用 quick-build / request_build |
| 5 | 监控构建 | `building` → 轮询 build status + **打包步骤检测** |
| 6 | 产物验收 | `artifacts_ready` 或 apk_status=found |

## 打包步骤检测（监控面板）

按本次构建实际启用的 Jenkins 商业流水线拆分（Android / 后续 iOS 自动打包共用检测面板）：

| 检测步 | 平台 | 条件 | 标记 |
|--------|------|------|------|
| 环境准备 | Android/iOS | 始终 | `[阶段 0]` |
| 配置导出 | Android/iOS | `CONFIG_EXPORT_ENABLED` | `[阶段 1]` |
| 资源打包 | Android/iOS | `RESOURCE_BUILD_ENABLED` | `[阶段 2]` |
| 热更发布 | Android/iOS | `HOT_RELEASE_ENABLED` | `[阶段 3]` |
| APK 打包 | Android | `APK_BUILD_ENABLED` | `[阶段 4]` |
| iOS Xcode 导出 | iOS | `IOS_BUILD_ENABLED` | `[阶段 5]` |
| IPA 归档导出 | iOS | `IOS_BUILD_ENABLED` | `[阶段 6]` |
| IPA 落盘/OSS | iOS | `IOS_BUILD_ENABLED` | `[阶段 7]` |
| TestFlight 上传 | iOS | `EXTERNAL_UPLOAD_TESTFLIGHT` | `[阶段 8]` |

**进度来源（优先推送）**  
1. Jenkins 脚本 `_pipeline_push_build_step` → `POST /api/internal/jenkins/build-step`（近实时）  
2. 回退：解析控制台 `[阶段 N]` / `Step N`  

### 进度 UI（流水线时间轴）

- 头部：平台 chip + 来源 chip（步骤推送 / 日志解析）+ 当前步骤 + **整体进度条**
- 主体：左侧状态节点 + 竖向连线；右侧步骤名 / 阶段号 / 状态文案 /「日志」链接
- 状态语义：绿勾=完成 · 蓝脉冲点=进行中 · 红叉=失败 · 灰方块=停止 · 空心=等待 · 虚线=跳过
- 不做「每步彩虹进度条」；进行中仅节点脉冲 + 行浅底强调
- 每步「日志」→ 构建与产物（`build-history?build_number=&open_log=1&step=`）

API：`build-events` / journey BFF 的 `latest_build.detection_steps`（`jenkins_step_detection.py` + `jenkins_step_push_store.py`）。

## 产品入口（后续可回看）

| 入口 | 位置 |
|------|------|
| 版本与管线顶栏 | 「构建流程」→ `/environments/{env}/channels/{channel}/build` |
| VersionCode 抽屉 | 「构建流程」带 `platform` + `version_id` |
| 构建与产物顶栏 | 「构建流程 / 步骤检测」 |
| 直达 URL | `/admin/projects/{pid}/environments/{env}/channels/{cid}/build?platform=&version_id=` |

## 跳转关系

- 未配置管线 → build-config（`?from=build-journey`）
- 监控日志 → build-history scoped（步骤检测可带 `step` + `open_log=1`）
- 验收完成 → 「进入发版流程」链到 release journey

## 禁止

- 不在构建流程页内执行 precheck / publish
- 不以发布单详情作为主构建界面
