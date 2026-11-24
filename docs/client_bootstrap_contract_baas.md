# Client Bootstrap Contract — Casual BaaS (v1)

Pairs with `packages/client_network/baas` and `casual_baas_server`.

## Entry points

| URL | When |
|-----|------|
| `GET /api/public/client-bootstrap` | **Recommended** — auto-routes by project `server_mode` |
| `GET /api/public/baas-bootstrap` | Direct BaaS bootstrap |

## Query parameters

| Parameter | Required |
|-----------|----------|
| `game_id` | yes |
| `game_key` | yes |
| `env` or `env_key` | yes |
| `service_id` | optional |

## Response (required keys)

```json
{
  "ok": true,
  "framework": "casual_baas",
  "client_module": "baas_client",
  "bootstrap_kind": "baas",
  "project_id": "...",
  "service_id": "uuid",
  "public_api_base": "/api/baas/v1/{service_id}",
  "feature_flags": {},
  "endpoints": { "login": "...", "mail": "...", "time": "...", "remote_config": "...", "telemetry": "..." },
  "auth_header_service": "X-Baas-Service-Id",
  "auth_header_key": "X-Baas-Api-Key",
  "server_time_unix_ms": 1730000000000,
  "server_time_iso": "2024-10-27T05:53:20+08:00",
  "timezone": "Asia/Shanghai",
  "maintenance": { "enabled": false, "message": "", "until_unix_ms": 0 },
  "remote_config_version": 1
}
```

Required clock field: `server_time_unix_ms`（与 `GET .../time` 同语义）。若 `maintenance.enabled=true`，客户端应停在维护页，勿继续登录写接口。

Fixture: `portals/common/core/tests/fixtures/baas_bootstrap_contract_v1.sample.json`

## Client startup

1. `BaasNetworkModule.BootstrapAsync(portal, gameId, gameKey, env, apiKey)` — 读时钟与维护块
2. 可选：`BaasClockClient.SyncAsync` / `GET {public_api_base}/time` 再校时
3. 若未维护：`POST {public_api_base}/auth/guest` with `X-Baas-Api-Key`
4. 按需：`GET .../remote-config?since_version=N`；可选 `POST .../telemetry/events`
5. Subsequent calls add player `Authorization` + `X-Baas-Player-Id`

No WebSocket gateway or `network_profile` in BaaS mode.
