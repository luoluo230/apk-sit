# 游戏项目交付与运营平台

管理端负责接入、版本交付、构建和运维。玩家站提供产品和下载，论坛可独立部署。休闲游戏可以使用独立 BaaS，也可在管理端中启用。

## Windows 一键部署 Web

在仓库根目录双击 [Deploy-WebOneClick.bat](Deploy-WebOneClick.bat)，默认启动 [开发者平台](http://127.0.0.1:5003/login)。程序检查并安装 Python 和 Web 依赖，建立独立的 SQLite 数据目录，启动 Waitress 并验证健康接口和实际页面。账号为 `admin`，窗口会显示随机初始密码文件的位置。请在个人资料中改密后删除该文件。

以下命令分别用于启动三站、检查、更新重启和停止。首次部署前只做检查会报告缺少的依赖。

```powershell
.\Deploy-WebOneClick.bat -Mode all
.\Deploy-WebOneClick.bat -Action Check -Mode all
.\Deploy-WebOneClick.bat -Action Restart -Mode all
.\Deploy-WebOneClick.bat -Action Stop -Mode all
```

默认仅监听本机，不导入仓库现有数据，也不修改防火墙。自定义端口、离线安装、日志和故障处理见 [Web 一键部署手册](docs/runbooks/web_one_click.md)。

## Windows 开发环境

在仓库根目录使用 Python 3.11。首次启动会初始化本地数据，请使用独立的开发检出。不要从生产目录复制数据库、凭据或 Jenkins 实例。

```powershell
py -3.11 -m venv .venv
$python = (Resolve-Path .venv\Scripts\python.exe).Path
& $python -m pip install -r portals/common/core/requirements-dev.txt
$env:APK_HOST = '127.0.0.1'
$env:USE_SQLITE = 'true'
$env:DATABASE_URL = 'sqlite://'
& $python portals/intranet/wsgi.py --port 5003
```

其他入口可在独立终端使用同一虚拟环境启动。默认玩家站和独立 BaaS 都使用 5004。同时运行时先设置 `$env:BAAS_PORT='5006'`。

| 入口脚本 | 端口变量及默认值 | 外部地址 | 健康检查后访问 |
|---|---|---|---|
| `portals/intranet/wsgi.py` | ADMIN_PORT 5003 | ADMIN_PUBLIC_URL | /login |
| `portals/extranet/wsgi.py` | PLAYER_PORT 5004 | PLAYER_PUBLIC_URL | / |
| `portals/forum/wsgi.py` | FORUM_PORT 5005 | FORUM_PUBLIC_URL | /forum |
| `portals/common/core/app_baas.py` | BAAS_PORT 5004 | BAAS_HOST 控制监听地址 | /login |

各进程都提供 `GET /health`。三个门户支持 `--port`，优先于环境变量。部署时按域名填写对应的 ADMIN_DOMAIN、PLAYER_DOMAIN、FORUM_DOMAIN。项目专属地址优先于全局公开地址。开发用 SQLite，生产用 PostgreSQL，Redis 会话通过 SESSION_TYPE 和 REDIS_URL 配置。JSON 镜像不能替代主库。

## 检查改动

```powershell
& $python portals/common/core/scripts/project_regression.py
& $python portals/common/core/scripts/generate_openapi.py --check
```

完整测试会写入数据，仅在隔离检出运行 `python -m pytest portals/common/core/tests -q`。浏览器验收需安装 Playwright、Chrome 和 Node.js。将输出目录传给 `scripts/workstation_browser_gate.py`、`scripts/gm_browser_gate.py`、`scripts/mobile_browser_gate.py`，脚本位于 `portals/common/core`。独立 GM 追加 `--standalone`，合站下载追加 `all`。

## 发布与恢复

- [未完成项与验收门槛](docs/architecture/plans/OPEN_ITEMS_MASTER.md)记录实际状态。[样板设计](docs/design_specs/p7_design_system.md)约束 UI 变更。
- [发布工作流](.github/workflows/release-platform-gate.yml)在推送和合并请求时运行快速与 Web 检查。定时或手动运行还需 PostgreSQL、客户端、Unity 和外部验收证据。检查 `release-readiness` 的实际结果，跳过项不能用于上线签字。
- 外部检查使用带 `release-integration` 标签的 Windows runner，配置 MACLIENT_ROOT、RELEASE_GATE_BASE_URL、UNITY_PATH 和 RELEASE_EVIDENCE_ROOT。协议校验支持同级 Client/Server 布局，以及 Assets/game-server 布局。
- 参阅[数据备份与恢复](docs/runbooks/production_backup_restore.md)、[迁移手册](docs/runbooks/postgres_migration.md)、[打包节点](docs/runbooks/packaging_agents_onboarding.md)和[回滚流程](docs/runbooks/incident_release_rollback.md)。生产发布需要单独授权。

## 本地发布链路复验

在仓库根目录执行 `& $python -X utf8 portals/common/core/scripts/local_release_smoke.py`。脚本仅监听本机随机端口。它创建临时 SQLite、测试用户与资源目录，运行发版详情、发版控制台、启动配置、资源目录 HEAD 和作用域 HTTP 检查。退出后关闭实例，不写真实验收日志。独立运行这两项是因为普通 pytest 不启动站点。此检查不包含真实 Unity、网关连接、构建或生产签字。

直接对授权测试站运行时，设置 `RELEASE_GATE_BASE_URL`。发版页脚本使用 `RELEASE_GATE_USERNAME`、`RELEASE_GATE_PASSWORD` 和 `RELEASE_GATE_PROJECT_ID`。启动脚本使用 `RELEASE_GATE_GAME_ID`、`RELEASE_GATE_GAME_KEY`、`RELEASE_GATE_CHANNEL`、`RELEASE_GATE_SCOPE_ID`、`RELEASE_GATE_PLATFORM` 和 `RELEASE_GATE_VERSION_NAME`。通过凭据管理器或 CI Secret 注入密钥。外部集成和夜间检查需要仓库 Secret `RELEASE_GATE_GAME_KEY`。该环境使用测试凭据，避免在访问日志中记录带凭据的查询串。
