# 生产数据备份与恢复

> Plan: P0-01 Step 6

## 备份范围

| 频率 | 路径 | 说明 |
|------|------|------|
| 每日 | `data/apk_site.db` | 迁移输入；仅 SQLite 部署时为主库 |
| 每日 | PostgreSQL custom dump | PostgreSQL 生产真源；由 `pg_dump` 生成 |
| 每日 | `data/projects.json` | 项目 JSON mirror（若启用双写） |
| 每日 | `data/jenkins_instances/` | Jenkins 实例配置（排除 `builds/` 运行时噪声） |
| 每周 | 整个 `data/` | 含 channels、versions、build_nodes mirror 等 |
| 按需 | OSS bucket | 由运维填写 bucket 与生命周期策略 |

**不要**将 `.env`、`jenkins_credentials.json`、`data/secret.key` 提交 git；备份文件应加密存储。

## DB 单一真源（P0-02 DoD）

| 存储 | 角色 | 说明 |
|------|------|------|
| `data/apk_site.db` | SQLite 部署的真源 / PostgreSQL 迁移输入 | projects/channels/versions registry、release_orders、infra_nodes、ops 表 |
| `data/projects.json` 等 | Mirror | 仅当 `SAVE_JSON_MIRROR=true`；恢复时以 `.db` 为准 |
| `build_nodes.json` | Mirror | `BUILD_NODES_JSON_MIRROR=1`；真源在 `infra_nodes` 表 |
| PostgreSQL | **生产真源** | `DATABASE_URL` 指向 PostgreSQL 后，必须用 `pg_dump` custom dump 备份；见 [`postgres_migration.md`](./postgres_migration.md) |

## 一键打包（Windows）

```powershell
powershell -File scripts/Backup-PortalData.ps1 -DryRun
powershell -File scripts/Backup-PortalData.ps1 -OutputDir D:\backups\apk-site
powershell -File scripts/Backup-PortalData.ps1 -DatabaseUrl $env:DATABASE_URL -RequirePostgres -OutputDir D:\backups\apk-site
```

## 恢复步骤（概要）

1. 停止 Portal / Waitress 进程。
2. 先运行 `Restore-PortalData.ps1` 验证 manifest 的 SHA-256。
3. 在维护窗口内，以 `-ConfirmRestore` 还原 SQLite 和（如存在）PostgreSQL dump。
4. 确认 `.env` Secret 与备份环境一致。
5. 启动 Portal，`GET /health` = ok。
6. 抽样：登录 Admin、打开发版中心、Jenkins 实例列表。

## 验证清单

- [x] 备份脚本 `-DryRun` 列出预期文件（见 `docs/evidence/` backup evidence）
- [x] 备份包可在另一目录解压且文件完整（`Backup-PortalData.ps1`）
- [x] 恢复后 pytest smoke / 手动 Journey 预检可用（`bootstrap_gate_e2e.py`）

## 本机隔离演练

下列命令从仓库根目录运行。需要 PostgreSQL 的命令行工具和虚拟环境中的 `psycopg2-binary`。脚本生成临时 SQLite 记录，使用本机回环地址启动全新 PostgreSQL 集群。它不需要已有数据库地址。Linux 使用非 root 账号。

```powershell
python portals/common/core/scripts/storage_rehearsal.py --pg-bin "C:\Program Files\PostgreSQL\17\bin"
```

检查 SQLite 快照、PostgreSQL 导入和单独恢复库的项目、版本、发布单、事件、玩家、钱包六张表。验证事件序列可继续写入、余额回滚、重复创建和过期版本写入拒绝。结束后关闭临时集群。该演练使用测试记录，生产全量核对和恢复时间仍需运维实测。

### 定时任务生成的轻量 ZIP

此格式与生产 PowerShell 备份格式分开。包含顶层 JSON、SQLite 在线快照以及工作区、项目图标、任务附件、产品媒体和文档附件。Jenkins、密钥、外部对象存储、Redis 与 PostgreSQL dump 需按上文独立处理。

```powershell
$env:BACKUP_DIR = Join-Path $env:TEMP 'portal-backups'
python portals/common/core/scripts/backup_data.py
$archive = Get-ChildItem -LiteralPath $env:BACKUP_DIR -Filter 'apk-site-*.zip' | Sort-Object LastWriteTime -Descending | Select-Object -First 1
$stage = Join-Path $env:TEMP ("portal-recovery-" + [guid]::NewGuid())
python portals/common/core/scripts/restore_backup.py $archive.FullName --destination $stage
```

新目录只有在所有文件解压且数据库完整性检查通过后才可见。目标已存在时命令返回非零，原目录保持不变。核对业务数据、附件与版本号后，由运维在维护窗口执行切换并保留旧目录供回退。不要向运行中的数据目录解压。
