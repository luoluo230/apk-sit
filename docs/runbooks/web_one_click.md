# Web 一键部署与验收

用于在 Windows、macOS、Linux 上运行单机门户。首次默认只启动开发者平台，只允许本机访问。后续执行会沿用上次成功部署保存的门户和访问方式，包括你显式开启的私网访问。

## Mac 快速开始

1. 将完整源码放在长期保留的目录。双击根目录的 [Deploy-WebOneClick.command](../../Deploy-WebOneClick.command)，或在该目录用终端运行 `bash ./Deploy-WebOneClick.sh`。如果下载的压缩包丢失执行权限，可用终端执行 `chmod +x Deploy-WebOneClick.command Deploy-WebOneClick.sh`。
2. 等待输出含有 `[正常]` 的地址，打开 [开发者平台](http://127.0.0.1:5003/login)。账号为 `admin`，初始密码在输出指向的 `initial-admin.txt`。请先在个人资料中改密，再删除密码文件。首次部署玩家站或论坛也会初始化共享数据库，请保管好密码文件。
3. 如果要从同一局域网的设备访问，在源码目录运行下面的命令。使用输出中的地址，例如 `http://192.168.1.20:5003/login`。本机也使用这个地址。HTTP 为明文，涉及登录或管理操作建议先按下节配置 HTTPS。

```bash
./Deploy-WebOneClick.sh update --access lan
```

Linux 直接运行 `./Deploy-WebOneClick.sh`。Windows 双击 [Deploy-WebOneClick.bat](../../Deploy-WebOneClick.bat)。服务通过健康检查和实际页面检查后可关闭终端。

## 选择门户和网络

| 目标 | macOS / Linux | Windows PowerShell |
|---|---|---|
| 开发者平台 5003 /login | `./Deploy-WebOneClick.sh deploy --mode admin` | `.\Deploy-WebOneClick.bat -Mode admin` |
| 玩家站 5004 / | `./Deploy-WebOneClick.sh deploy --mode player` | `.\Deploy-WebOneClick.bat -Mode player` |
| 论坛 5005 /forum | `./Deploy-WebOneClick.sh deploy --mode forum` | `.\Deploy-WebOneClick.bat -Mode forum` |
| 三站共用数据 | `./Deploy-WebOneClick.sh deploy --mode all` | `.\Deploy-WebOneClick.bat -Mode all` |
| 自动选择局域网 IP | `./Deploy-WebOneClick.sh update --access lan` | `.\Deploy-WebOneClick.bat -Action Update -Access lan` |
| 指定本机 VPN 地址 | `./Deploy-WebOneClick.sh update --access remote --ip 100.80.12.34` | `.\Deploy-WebOneClick.bat -Action Update -Access remote -IP 100.80.12.34` |
| 恢复本机默认网络 | `./Deploy-WebOneClick.sh update --access local --http --clear-domain` | `.\Deploy-WebOneClick.bat -Action Update -Access local -Http -ClearDomain` |

- 将示例 IP 替换成这台主机已有的网卡 IPv4。局域网优先选择默认路由的私网地址，多网卡可以加 `--ip` 或 `-IP`。远程模式要求显式指定，支持 10/8、172.16/12、192.168/16、100.64/10。只监听所选地址，拒绝不在允许网段内的来源和不匹配的 Host。脚本无法判断选定的私网网卡是否隶属于 VPN。
- 异地访问时先将服务器和访问设备接入同一受控 VPN，限制为需要访问的设备，在系统防火墙中仅放行这些来源及所需端口。保持主机在线且未休眠。脚本不创建 VPN，不设置路由器端口映射、防火墙或公网入口。不要将管理端转发到公网。
- 一套安装目录使用同一访问策略。仅想开放玩家站时，使用独立的 `--install-dir` 并选 `--mode player`，避免把同目录的管理端一同开放。单个门户执行 `deploy` 只是增开该门户。需缩减门户范围时先 `stop --mode all`，再部署目标门户。
- 配置保存在安装目录的 `deployment.json`。端口及私网 IP 指定后会记住。自动选择的局域网 IP 在重新启动时重新识别，建议为主机保留固定地址。切换网络前确认域名和证书仍匹配。

## HTTPS 和域名

先让内部 DNS 将域名解析至本机选定的 IP，准备包含该域名的 PEM 证书链及匹配的无口令私钥。客户端需要信任签发证书的 CA。将证书和私钥放在安装目录的 `portals` 之外，限制私钥读取权限。以下例子假设 VPN 已连通。

```bash
./Deploy-WebOneClick.sh update --access remote --ip 100.80.12.34 \
  --domain portal.example.com --cert "$HOME/certs/fullchain.pem" --key "$HOME/certs/key.pem"
```

```powershell
.\Deploy-WebOneClick.bat -Action Update -Access remote -IP 100.80.12.34 -Domain portal.example.com -Cert D:\certs\fullchain.pem -Key D:\certs\key.pem
```

此时开发者平台入口为 `https://portal.example.com:5003/login`。三个门户共用域名，各自保留端口。省略域名时证书需包含访问 IP。更换证书后运行 `update`。脚本在停止服务前实测 TLS 握手，本机检查直连网卡，不验证外部 DNS、VPN 路由或终端信任链。请在另一台设备上用完整地址访问。脚本不会签发或续期证书。

## 启动、更新和管理

在 macOS / Linux 使用 `./Deploy-WebOneClick.sh 操作名`，在 Windows 使用 `.\Deploy-WebOneClick.bat -Action 操作名`。使用自定义目录时，每次都要提供同一个目录。

| 操作名 | 用途 |
|---|---|
| `check` | 只检查环境、入口、端口、磁盘空间和依赖。首次未安装时返回非零。 |
| `deploy` | 创建独立安装，复用同一配置的健康实例。 |
| `status` | 检查各门户的 `/health` 和真实 HTML 页面，输出实际访问地址。 |
| `logs` | 读取每个选中门户最近 50 行日志。完整日志为安装目录下各门户的 .log 文件。 |
| `update` / `restart` | 用当前检出的源码和依赖重新部署，保留独立数据。先自行获取所需版本。脚本不执行 Git 拉取，也不会覆盖本地源码修改。多个门户运行时省略模式或选 all。 |
| `stop` | 仅请求本安装启动的进程退出，不会按端口杀进程。 |
| `autostart` | 登记下次用户登录启动。加 `--at-boot` 或 `-AtBoot` 改为登记系统开机任务。 |
| `disable-autostart` | 取消登录启动。取消系统开机任务需加同样的开机参数。停止当前实例另用 stop。 |

```bash
./Deploy-WebOneClick.sh status
./Deploy-WebOneClick.sh autostart --at-boot
./Deploy-WebOneClick.sh disable-autostart --at-boot
```

登录和开机登记选一种即可。macOS 使用 launchd，Linux 使用 systemd，Windows 使用任务计划程序。请保留源码路径、安装路径和证书文件。使用普通用户部署，系统开机登记需要相应管理员权限，macOS 和 Linux 在登记时调用 sudo。开机前若用户目录仍被加密锁定、VPN 尚未就绪或系统限制文件访问，建议用登录启动。日志见 macOS 安装目录的 `startup.log`、Linux 系统日志或 Windows 任务计划程序。运行中单个工作进程异常退出后，监护进程按 1、2、4、8 秒间隔重试。连续失败后请查看日志，排除原因后启动。

## 安装环境和离线包

- 默认目录为 Windows 的 `%LOCALAPPDATA%\ApkSite\Web-<路径标识>` 或 macOS / Linux 的 `~/.local/share/ApkSite/Web-<路径标识>`。也可用源码目录之外的空目录。请预留至少 512 MB 可用空间。
- 检测带 venv、ensurepip 的 Python 3.11–3.14。缺少时 Windows 通过 WinGet 安装当前用户的 Python 3.11，macOS 和 Linux 的 x86_64 / arm64 通过 curl、tar 和 SHA-256 校验的固定版本 uv 安装用户专用 Python 3.12。依赖只装入独立虚拟环境。若缺少引导工具，请先安装合适的 Python。
- 离线部署要预装 Python，在相同系统、架构及 Python 小版本的联网机器上准备 wheel 包。下面两组是独立示例。

```bash
python3 -m pip wheel -r portals/common/core/requirements.txt -r portals/common/core/requirements-prod.txt -w "$HOME/WebWheels"
./Deploy-WebOneClick.sh deploy --mode all --install-dir "$HOME/PortalLocal" --admin-port 8503 --player-port 8504 --forum-port 8505 --wheelhouse "$HOME/WebWheels"
```

```powershell
py -3.11 -m pip wheel -r portals/common/core/requirements.txt -r portals/common/core/requirements-prod.txt -w D:\WebWheels
.\Deploy-WebOneClick.bat -Mode all -InstallDir D:\PortalLocal -AdminPort 8503 -PlayerPort 8504 -ForumPort 8505 -Wheelhouse D:\WebWheels
```

## 备份与验收

更新前先停止并备份安装目录，尤其保留 `data` 中的 SQLite 数据库、文件和密钥。不要在自动替换的 `portals` 下保存手工数据。更新中断可能导致服务停止。修复依赖或切回原源码后，向同一目录重新部署。脚本不回退数据。

从仓库根目录运行 `python3 -X utf8 scripts/smoke_web_deploy.py`，Windows 使用 `py -3 -X utf8 scripts/smoke_web_deploy.py`。可加 `--wheelhouse` 指定依赖目录。测试使用随机端口和临时目录，验证登录、重启、崩溃恢复、数据持久化、停止和自启动恢复命令，不注册常驻任务。

本入口使用 SQLite 单机配置，不导入仓库 .env、settings.json、Jenkins 实例或生产凭据，不安装 Jenkins、Unity、独立 BaaS 或游戏服务器。公网生产部署仍需走独立的环境、发布和备份验收。
