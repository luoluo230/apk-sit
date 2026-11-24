# 部署拓扑（P0-02）

开发推荐本机 PostgreSQL（与生产同形）。仅在没有 `DATABASE_URL` 时，才用单进程 SQLite 旁路。生产必须 PostgreSQL，可多 worker。

## 两种模式

| 模式 | 何时用 | 数据真源 | 进程 |
|------|--------|----------|------|
| 开发（推荐） | 本机 Portal `:5003` + `DATABASE_URL=postgresql://…` | PostgreSQL（表 + `json_documents`） | 一个或多个 Waitress |
| 开发（遗留旁路） | 无 `DATABASE_URL` 且 `USE_SQLITE=true` | `data/apk_site.db` | **仅**单进程 |
| 生产 | `APP_ENV=production` | `DATABASE_URL` 指向 PostgreSQL | 可以多个 worker |

**文档层 SSOT**：只要设置了 Postgres `DATABASE_URL`，`load_json` / `save_json` 走 PG `json_documents`，**即使** `.env` 仍写着 `USE_SQLITE=true`（避免登录用户与项目表分属两库）。

生产启动时 [`require_production_secrets()`](../../portals/common/core/config.py) 缺密钥会退出，[`require_production_database()`](../../portals/common/core/config.py) 在 `DATABASE_URL` 不是 `postgres://` / `postgresql://` 时也会退出。SQLite 不能当生产真源。

## 运维签字预演（本仓可跑，≠ 生产 DONE）

命令真源：[`OPS_SIGN_OFF_QUEUE.md`](../architecture/plans/OPS_SIGN_OFF_QUEUE.md) 与 [`P5-01_WAVE5_PROD_RUNBOOK.md`](../architecture/plans/P5-01_WAVE5_PROD_RUNBOOK.md)。

本地可复现示例：

```powershell
# Secret 缺省应失败
powershell -ExecutionPolicy Bypass -File scripts/verify_production_secrets.ps1 -ExpectFail

# 要求 Postgres
cd portals/common/core
py -3 scripts/db_readiness_check.py --require-postgres

# Wave A 聚合预演（含 require_production_database）
py -3 scripts/p3_03_wave_a_prod_evidence.py
```

生产升 MASTER DONE 仍须运维在真实环境补证据，不得仅凭本机预演假绿。

## 不要这样做

- 不要用多个 worker 同时写 `data/apk_site.db`。
- 不要在已配置 `DATABASE_URL` 时仍指望 `apk_site.db` 里的 users/projects 文档生效。
- 不要把 `data/projects.json` 当主库。它只在 `SQLITE_MIRROR_JSON=true` / `SAVE_JSON_MIRROR` 时做镜像。
- 不要把 `build_nodes.json` 当节点名单。节点真源是 `infra_nodes` 表。

## 备份

见 [production_backup_restore.md](./production_backup_restore.md) 和 [postgres_migration.md](./postgres_migration.md)。

## 入口

人用的页面见 [entrypoint_map.md](../architecture/entrypoint_map.md)。渠道 Journey 的旧 URL 会跳转，不是主路径。

## 发版与 runtime（W-P1-4）

生产环境若交付线尚无 **active runtime / 活跃 Bundle**，创建 `production` 发布单会被硬拦截（必须提供 `rollback_baseline_bundle_id` 或先从低环境晋级）。这是有意行为，不是静默成功。  
运维例外须书面记录在当次发布说明；默认不得跳过基线门禁。证据见 `docs/evidence/2026-11-10/COMM-P1-4.json` 与 `W-P1-4.json`。
