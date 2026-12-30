# 开发者平台 · 框架下载与接入

增量扩展，受 workstation_ui_system.md 和 p7_design_system.md 约束。无用户专用设计图，外壳参照 docs/design_assets/p7-platform-docs-reference.png。独立于可编辑团队文档和玩家端。基线 eb9b7e6。

## 实施与验收清单

- 章节目录包含独立的 SDK 参数表，按厂商名搜索。三列展示入口及能力、Android、iOS。未开放以文字明确区分，列出业务实测前置条件。

- 合并部署在开发者首页提供「平台支持 · 框架下载与接入」，独立部署在工作台单设「平台支持」。没有管理模块的开发者进入独立支持页，不展示受限入口。分享章节链接时登录后回到接入页。工作室和玩家端权限不变。

- 独立平台支持入口，/platform/frameworks 由 framework_routes 和 frameworks/index.html 提供。登录开发者可读，禁用账户拒绝。不继承工作室文档权限，无工作室、项目、环境选择或实时指标。独立 Dev Portal 顶栏、平台支持标识与工作台返回链接。静态资源独立版本。
- 首屏两列下载卡，客户端、服务端各自有获取源码、Git 目录和指南。下方白色阅读区为 220px 章节目录与正文。左右留白沿用外壳，卡间距 16px，内距 20–28px。
- 中文沿用系统字体，标题 24/20px 半粗，正文 14px、行高 1.75，辅助信息 12–13px。左对齐，长路径换行，代码等宽且只在块内滚动。
- 背景浅灰蓝，白底、浅蓝灰 1px 边、12px 圆角、轻阴影。主蓝 #2057d4，服务端图标青绿，选中浅蓝，成功绿色、警告琥珀、错误红色。自绘线性 SVG 覆盖显示器、服务器、下载、箭头、关闭、检索、复制。
- 960px 以下卡片自适应，窄屏折为单列。目录搜索、章节切换与哈希直达、前后章、复制提示、无匹配、键盘焦点、悬停及下载弹窗都需可操作。静态内容无异步加载；没有数据看板、分页或批量操作。
- 下载弹窗列出 Windows 和 macOS/Linux、固定提交、命令和整仓 ZIP。下载脚本由白名单路由生成，在本地 Git 身份下运行。共享仓库权限由 GitHub 执行，不在平台代取代码。核对接口、包版本、协议和配置的来源。
- 验收以隔离 Flask 实例、真实登录、Chrome 桌面和手机截图以及 Git 获取测试为准。页面文字为本次原创，不作独立设计稿像素比对声明。

## 架构与能力增量 · 实施前清单

- 基线 176dfe62。继承上方外壳、目录与 11 项视觉规范。参考 server_framework_modules.md、topology_binding_architecture.md、框架 a9573b80 的说明书与源码，SDK 06a901c1。无新增用户视觉稿。设计内容以当前代码为准。
- 快速开始提供总图与章节直达。新增整体能力、Web、Unity、游戏服、SDK 和端到端流程六章。每章有职责、输入输出、配置条件、代码入口、失败检查和关联步骤。区分默认配置、可选功能和厂商依赖。
- 5 张结构图和 4 张时序图。图宽 900，居中适配正文，节点标题 18px 半粗、说明 15px、系统中文字体、连线 2px，浅灰蓝框 10px 圆角。蓝色为平台、紫色为客户端、青色为服务、琥珀为外部依赖，文字和箭头同时表达含义。图注与标题左对齐。矢量图有标题和替代描述。
- 窄屏保持图比例，原图与下载入口可用。白名单 SVG 端点沿用开发者身份验证。章节支持检索、锚点、前后页和折叠到手机选择器。无实时监控、模拟数据或异步业务状态。检验 7 个宽度、两种部署、图像边界、文字遮盖、访问权限与下载。

## 2026-12-30 架构增量验收

- PASS。基线 176dfe62 已推送。GET /platform/frameworks 对应 framework_routes.render_frameworks，GET /platform/frameworks/diagrams/<name>.svg 对应 frameworks.diagram。目录与图片使用同一登录权限。非法图名 404，未登录跳登录，禁用账号 403。无管理模块账号可用。
- PASS。执行 `python portals/common/core/scripts/framework_browser_gate.py <截图目录> admin` 及 all 模式。两次通过全部 17 章、9 张 SVG、7 个宽度。可按关键词搜索、从快速开始跳转、查看原图、手机点图放大、下载 SVG，下载内容与接口返回一致。原下载脚本、代码复制与章节导航回归通过。
- PASS。Chrome 实际图像检查 9 张图与桌面、移动端截图，核对节点文字边界、连线、编号、语义配色、图注、选择状态、按钮换行与正文宽度。延续原 P7 规范，新增架构图为原创技术说明，无专属设计图片比对。截图由脚本生成，保留在本机 docs/evidence/2026-12-30/framework-architecture/。
- PASS。校验 27 处 Git 文件与目录引用，并从 Web 的 default_feature_flags() 校验 23 项能力的开关列。py_compile 检查路由和测试，node --check 检查 guide.js。本次范围为平台技术说明和图示，时序描述不替代生产构建、集群或厂商回调实测。

## 2026-12-30 首版验收

- PASS。基线 eb9b7e63 已推送。使用隔离实例 app_new、原生登录和 Chrome。执行 `python portals/common/core/scripts/framework_browser_gate.py <截图目录> admin` 及相同命令的 all 模式。两种部署均通过。脚本需安装 Playwright 和 Chrome。
- PASS。平台首页或平台支持分组进入，页面 GET /platform/frameworks，附件 GET /platform/frameworks/download/{client,server}.{ps1,sh}。无管理模块用户可访问且 /admin 仍为 403。未登录跳登录，登录后章节保留，禁用用户拒绝，非法下载项 404。
- PASS。桌面与移动截图检查布局、留白、字体层级、对齐和换行、图标、边框与色彩。Dev Portal 品牌、浅底、白卡沿用 P7，独立顶栏与双下载卡为新增。亮蓝表示操作和选中，琥珀提示风险，复制成功为绿色。无专属参考图，不做 1:1 声明。
- PASS。1440、1280、1024、820、768、390、360 宽度下逐章检查 11 章，无页面横向溢出。验证目录、检索、空结果、直达、翻页、后退、剪贴板、切换系统、下载内容和弹窗退出。截图在本机 docs/evidence/2026-12-30/framework-guide/，由验收脚本生成。
- PASS。git ls-remote 对照远端框架 a9573b80 与 SDK 06a901c1。PowerShell、Git Bash 用本机仓库替代远端各自独立运行两端脚本，校验提交、Main.unity、GameServer.sln、协议及另一端目录排除。未用他人身份获取 GitHub 私有 ZIP，未执行生产部署或厂商业务验收。
- PASS。py_compile 检查四个 Python 文件，node --check 检查 guide.js。
