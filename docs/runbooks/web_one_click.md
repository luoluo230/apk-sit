# Web 一键部署与验收

用于 Windows 单机开发和验收。请使用完整的 apk-site 源码目录。首次运行在当前用户目录下安装一个新的独立站点，不接管源码目录里现有的服务或数据库。

## 启动

双击仓库根目录的 `Deploy-WebOneClick.bat`，或在 PowerShell 中执行以下命令之一。

| 目标 | 命令 | 本机入口 |
|---|---|---|
| 开发者平台 | `.\Deploy-WebOneClick.bat` | http://127.0.0.1:5003/login |
| 玩家站 | `.\Deploy-WebOneClick.bat -Mode player` | http://127.0.0.1:5004/ |
| 论坛 | `.\Deploy-WebOneClick.bat -Mode forum` | http://127.0.0.1:5005/forum |
| 三站共用数据 | `.\Deploy-WebOneClick.bat -Mode all` | 以上三个入口 |

1. 启动器优先选择 Python 3.11，也接受 3.12 至 3.14。没有可用解释器时，联网部署会通过 WinGet 在当前用户下安装 Python 3.11。没有 WinGet 时，请先安装 Windows 应用安装程序或包含 pip、venv 的 Python 3.11。
2. 校验源码入口、目录写权限、磁盘余量和端口。在私有 venv 中按 requirements.txt 和 requirements-prod.txt 安装依赖，运行 pip check 和导入检查。使用已构建的前端静态资源。普通 Web 启动无需 Node、Java、Docker 或 Redis。
3. 复制程序文件到独立目录，生成 SQLite 数据、会话密钥和随机的 admin 初始密码。只在首次初始化时写入 `initial-admin.txt`。首次登录后到个人资料修改密码并删除初始文件。已有用户不会被重置。
4. 各站通过自己的 WSGI 入口运行 Waitress。启动器检查每个实例的 /health 返回值以及实际页面。仅在请求的站点均可用时返回 0。失败时返回非零并停止本次新启的实例。无需保留窗口，关机后重新双击启动。

## 日常操作

默认目录为 `%LOCALAPPDATA%\ApkSite\Web-<源码路径标识>`，运行时打印实际路径。不同检出目录默认独立。也可以指定源码目录之外的空目录。以下示例使用相同的目录和端口配置。

```powershell
.\Deploy-WebOneClick.bat -Mode all -InstallDir D:\PortalLocal -AdminPort 8503 -PlayerPort 8504 -ForumPort 8505
.\Deploy-WebOneClick.bat -Action Status -Mode all -InstallDir D:\PortalLocal
.\Deploy-WebOneClick.bat -Action Restart -Mode all -InstallDir D:\PortalLocal -AdminPort 8503 -PlayerPort 8504 -ForumPort 8505
.\Deploy-WebOneClick.bat -Action Stop -Mode all -InstallDir D:\PortalLocal
```

- `Check` 只检查，不安装、不启动。未安装时会以非零码提示。自定义端口时传入原端口参数。
- `Deploy` 复用健康的同一实例。重复运行不会重复启动或更新正在运行的代码。更新源码或改端口时执行 `Restart`。多个门户运行时应选择 `-Mode all`，避免在其他门户使用时替换共享代码。
- `Status` 检查正在运行的端口。未启动或页面不可用返回非零。若提示端口占用，请更换端口或自行处理占用程序。独立 BaaS 也可能使用 5004。
- `Stop` 使用实例锁与本次启动标识请求退出，不按端口杀进程。停止后可备份整个安装目录。恢复时先停止实例，保留 `data` 下的数据库、文件和密钥。不要在自动更新的 `portals` 下保存手工数据。
- 查看安装目录下的 `admin.log`、`player.log`、`forum.log` 和 `logs`。依赖安装失败请检查网络、包源和磁盘空间后重试。更新失败时可切回原代码版本，再对同一安装目录执行部署。脚本不自动回退数据。

## 离线安装

在相同 Windows 架构及 Python 小版本的联网机器上，从仓库根目录准备 wheel 文件。离线目标机需预先装好同版本 Python。示例使用 3.11。

```powershell
py -3.11 -m pip wheel -r portals/common/core/requirements.txt -r portals/common/core/requirements-prod.txt -w D:\WebWheels
.\Deploy-WebOneClick.bat -Mode all -Wheelhouse D:\WebWheels
```

## 验收与范围

`py -3 -X utf8 scripts/smoke_web_deploy.py` 在一次性目录中验证安装、端口冲突、登录、扩展至三站、重启、数据保留和停止。可追加 `--wheelhouse D:\WebWheels`。该脚本使用随机端口，不会操作默认实例。

本入口固定监听 127.0.0.1，采用本机 SQLite。不会导入检出目录里的 .env、settings.json、Jenkins 实例或生产凭据。不会安装 Jenkins、Unity、独立 BaaS 或游戏服务器，也不注册开机任务。公网生产部署需另行配置 PostgreSQL、密钥、域名、TLS 和托管方式，遵循现有发布与备份流程。
