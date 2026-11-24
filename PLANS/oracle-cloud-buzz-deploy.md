# Oracle Cloud Free Tier Buzz 部署規格藍圖（已改採 GCP e2-micro 方案）

> **狀態**：`SUPERSEDED_BY_GCP_E2_MICRO`（請改參閱 [GCP e2-micro 部署規格藍圖](./gcp-e2-micro-buzz-deploy.md)）  
> **變更說明**：因 Oracle Cloud Free Tier 開戶失敗，主理人已決定改採用 GCP Free Tier (`e2-micro`, 1GB RAM / 30GB Disk)。所有雙棲腳本、9 特工省記憶體總管與全量記憶遷移包已依 `e2-micro` 規格完成製作。
> **原 MVP 目標**：在 Oracle Cloud Free Tier (ARM 4 vCPU / 24GB RAM) 上以生產級標準部署 Buzz Relay + Web + 資料庫全棧，支援自動 SSL、systemd 守護、零停機部署與備份還原。

---

## 1. 輸入規格 (INPUT_SPEC)

| 參數 | 型別 | 範例 / 來源 |
|------|------|-------------|
| `oracle_region` | string | `ap-tokyo-1` / `us-phoenix-1` |
| `domain` | FQDN | `buzz.example.com` |
| `acme_email` | email | `admin@example.com` |
| `nostr_privkey` | nsec1... / hex | 從 1Password / Vault 取得 |
| `postgres_password` | string | 高熵亂數，存於 `.env` |
| `redis_password` | string | 高熵亂數，存於 `.env` |

---

## 2. 輸出規格 (OUTPUT_SPEC)

| 產出物 | 路徑 / 形式 | 說明 |
|--------|-------------|------|
| Docker Compose 生產堆疊 | `/opt/buzz/docker-compose.yml` | relay, web, postgres, redis, caddy |
| systemd 服務單元 | `/etc/systemd/system/buzz.service` | `docker compose up -d` 守護 |
| Caddyfile 自動 SSL | `/opt/buzz/Caddyfile` | ACME 自動簽發/續期 |
| 環境變數模板 | `/opt/buzz/.env.example` | 部署時 `cp .env.example .env` |
| 備份腳本 | `/opt/buzz/scripts/backup.sh` | 每日 03:00 執行，保留 14 天 |
| 還原腳本 | `/opt/buzz/scripts/restore.sh` | 交互式選擇備份點還原 |
| 健康檢查端點 | `GET /healthz` | relay + db + redis 三合一 |

---

## 3. 架構拓撲

```
Internet (443)
     │
     ▼
┌──────────────────────────────────────┐
│  Caddy (Reverse Proxy + ACME)        │
│  :443 → :8080 (relay WS)             │
│  :443 → :3000 (web)                  │
└──────────────────────────────────────┘
     │                │
     ▼                ▼
┌─────────┐    ┌─────────────┐
│ Relay   │    │ Web (Vite)  │
│ :8080   │    │ :3000       │
└────┬────┘    └──────┬──────┘
     │                │
     ▼                ▼
┌──────────────────────────────────────┐
│  PostgreSQL 16 (buzz-db)             │
│  Redis 7 (buzz-pubsub, buzz-search)  │
└──────────────────────────────────────┘
```

---

## 4. 關鍵實作細節

### 4.1 Docker Compose 服務定義 (片段)

```yaml
services:
  relay:
    image: ghcr.io/block/buzz-relay:latest
    environment:
      - BUZZ_RELAY_BIND=0.0.0.0:8080
      - BUZZ_DATABASE_URL=postgres://buzz:${POSTGRES_PASSWORD}@db:5432/buzz
      - BUZZ_REDIS_URL=redis://:${REDIS_PASSWORD}@redis:6379
      - BUZZ_PRIVATE_KEY=${NOSTR_PRIVKEY}
      - BUZZ_AUTH_TAG=${AUTH_TAG}
      - RUST_LOG=info
    depends_on: [db, redis]
    healthcheck:
      test: ["CMD", "wget", "-qO-", "http://localhost:8080/healthz"]
      interval: 30s
      timeout: 10s
      retries: 3

  web:
    image: ghcr.io/block/buzz-web:latest
    environment:
      - BUZZ_RELAY_URL=wss://${DOMAIN}
    depends_on: [relay]

  caddy:
    image: caddy:2-alpine
    ports: ["80:80", "443:443", "443:443/udp"]
    volumes:
      - ./Caddyfile:/etc/caddy/Caddyfile
      - caddy_data:/data
      - caddy_config:/config
    environment:
      - ACME_EMAIL=${ACME_EMAIL}
      - DOMAIN=${DOMAIN}

  db:
    image: postgres:16-alpine
    environment:
      - POSTGRES_DB=buzz
      - POSTGRES_USER=buzz
      - POSTGRES_PASSWORD=${POSTGRES_PASSWORD}
    volumes:
      - pgdata:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U buzz"]
      interval: 10s

  redis:
    image: redis:7-alpine
    command: redis-server --requirepass ${REDIS_PASSWORD}
    volumes:
      - redisdata:/data
    healthcheck:
      test: ["CMD", "redis-cli", "-a", "${REDIS_PASSWORD}", "ping"]
      interval: 10s

volumes: { pgdata:, redisdata:, caddy_data:, caddy_config: }
```

### 4.2 Caddyfile (自動 HTTPS)

```caddyfile
{$DOMAIN} {
    encode zstd gzip
    header {
        Strict-Transport-Security "max-age=31536000; includeSubDomains; preload"
        X-Content-Type-Options "nosniff"
        X-Frame-Options "DENY"
        Referrer-Policy "strict-origin-when-cross-origin"
    }
    # Relay WebSocket
    handle_path /ws* {
        reverse_proxy relay:8080 {
            header_up Host {host}
            header_up X-Real-IP {remote}
            header_up X-Forwarded-For {remote}
            header_up X-Forwarded-Proto https
        }
    }
    # Web 靜態資源 + SPA fallback
    handle {
        reverse_proxy web:3000
    }
}
```

### 4.3 systemd 服務 (`buzz.service`)

```ini
[Unit]
Description=Buzz Full Stack (Docker Compose)
Requires=docker.service
After=docker.service network-online.target
Wants=network-online.target

[Service]
Type=oneshot
RemainAfterExit=yes
WorkingDirectory=/opt/buzz
ExecStart=/usr/bin/docker compose -f docker-compose.yml up -d
ExecStop=/usr/bin/docker compose -f docker-compose.yml down
ExecReload=/usr/bin/docker compose -f docker-compose.yml pull && /usr/bin/docker compose -f docker-compose.yml up -d
TimeoutStartSec=300

[Install]
WantedBy=multi-user.target
```

啟用：`sudo systemctl enable --now buzz`

### 4.4 備份策略 (`backup.sh`)

```bash
#!/usr/bin/env bash
set -euo pipefail
BACKUP_DIR="/opt/buzz/backups"
DATE=$(date +%F_%H-%M)
mkdir -p "$BACKUP_DIR"
# Postgres
docker compose exec -T db pg_dump -U buzz buzz | gzip > "$BACKUP_DIR/db_$DATE.sql.gz"
# Redis (RDB snapshot)
docker compose exec -T redis redis-cli -a "$REDIS_PASSWORD" --rdb - | gzip > "$BACKUP_DIR/redis_$DATE.rdb.gz"
# 環境變數備份
cp /opt/buzz/.env "$BACKUP_DIR/env_$DATE.bak"
# 保留 14 天
find "$BACKUP_DIR" -type f -mtime +14 -delete
```
Cron：`0 3 * * * /opt/buzz/scripts/backup.sh >> /var/log/buzz-backup.log 2>&1`

---

## 5. 驗收條件 (ACCEPTANCE)

| ID | 條件 | 驗收方式 |
|----|------|----------|
| AC-1 | Relay WebSocket 於 `wss://<domain>/ws` 可連線 | `wscat -c wss://<domain>/ws` 握手成功 |
| AC-2 | Web 前端於 `https://<domain>` 載入無錯誤 | 瀏覽器開發者工具 Console 無紅字 |
| AC-3 | HTTPS 憑證由 Let's Encrypt 簽發且自動續期 | `curl -I https://<domain>` 顯示有效憑證 |
| AC-4 | `systemctl status buzz` 顯示 active (exited) | 重啟 VM 後服務自動拉起 |
| AC-5 | 備份腳本每日產出 `db_*.sql.gz` + `redis_*.rdb.gz` | `ls -lh /opt/buzz/backups/` 檢查 |
| AC-6 | 還原腳本能從備份完整復原資料庫 | 測試環境跑一次 `restore.sh` |
| AC-7 | `/healthz` 回傳 `{ "relay": "ok", "db": "ok", "redis": "ok" }` | `curl https://<domain>/healthz` |

---

## 6. 部署檢核清單 (部署當天逐項核對)

- [ ] Oracle VM 建立完成，開放 22/80/443 防火牆
- [ ] DNS A 紀錄指向 VM 公網 IP
- [ ] `git clone` 本專案至 `/opt/buzz`
- [ ] `cp .env.example .env` 填入所有密鑰
- [ ] `docker compose pull` 預拉鏡像
- [ ] `systemctl enable --now buzz`
- [ ] 觀察 `journalctl -u buzz -f` 確認啟動序列
- [ ] 執行 AC-1~AC-7 全項驗收
- [ ] 設定每日備份 cron
- [ ] 記錄部署版本 `docker compose images` 至 `DEPLOY_LOG.md`

---

## 7. 後續擴充 (非 MVP)

- Prometheus + Grafana 監控堆疊
- Loki 日誌聚合
- 零停機藍綠部署 (雙 relay 實例 + Caddy 健康檢查切換)
- 多區域災難復原 (Oracle 另一區域備用 VM)

---

**下一步**：請 Sentry 進行三閘審核 (Syntax / Semantic / Fingerprint Circuit Breaker)。通過後由 Wax 歸檔至 Wiki，最後由 Fizz 向老闆匯總核心步驟與關鍵指令。
