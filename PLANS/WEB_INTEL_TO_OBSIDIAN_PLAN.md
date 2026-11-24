---
title: "Web Intel → Obsidian 技能計畫書"
tags: [web-intel, obsidian, knowledge-ingestion, skill-candidate]
status: draft
created: 2026-11-22
---

## 1. MVP 目標
將網頁情報自動化擷取、結構化、去雜質後，以標準化 Markdown 格式寫入 Obsidian Vault (`C:\私人\ai agent\buzz-obsidian\wiki/`) 指定領域，支援增量更新與去重。

## 2. 觸發源與輸入
| 觸發類型 | 配置範例 | 輸入格式 |
|----------|----------|----------|
| Schedule (Cron) | `0 */6 * * *` 定時掃描 RSS/書籤 | URL 列表 (JSON) |
| Nostr Event | Kind 30000 (Bookmark) + `#t` 標籤 | Nostr Event JSON |
| Webhook | 外部系統推送 | `{ "url": "...", "metadata": {} }` |
| Manual CLI | `buzz skill web-intel ingest --url <...>` | CLI 參數 |

## 3. 處理管線 (Pipeline Stages)
```
Fetch → Extract → Sanitize → Structure → Deduplicate → Write Vault
```
1. **Fetch**：`reqwest` 非同步抓取，支援 gzip/brotli，超時 30s，重試 3 次指數退避
2. **Extract**：`scraper` / `html2text` / `readability` 三引擎降級，輸出純文本 + 結構化元數據 (title, author, date, tags, headings)
3. **Sanitize**：調用 `comm-quality-guard` 清理角括號、控制字元、零寬空格；移除廣告/導航/樣板文（啟發式 + 選擇器黑名單）
4. **Structure**：轉換為標準 Front-matter + Markdown 體：
   ```yaml
   ---
   source_url: "https://..."
   fetched_at: "2026-11-22T06:26:00Z"
   source_kind: "rss|nostr|webhook|manual"
   tags: ["wiki/04-Social-Scraps", "ai-agent"]
   ---
   # Title
   Content...
   ```
5. **Deduplicate**：以 `source_url` + 內容 SHA256 雙鍵去重；Vault 內既有同鍵 → 比對內容哈希，無變化跳過，有變化產生版本備份 `.bak.<timestamp>`
6. **Write Vault**：原子寫入 (`temp -> rename`)，目錄 `wiki/<domain>/<slug>.md`，slug 由標題 slugify 衍生，衝突加後綴 `-2`

## 4. 配置模板 (TOML)
```toml
[skill]
name = "web-intel-to-obsidian"
version = "0.1.0"
enabled = true

[vault]
root = "C:\私人\ai agent\buzz-obsidian\wiki"
domain_map = { "github.com" = "03-Code-Reference", "twitter.com" = "04-Social-Scraps", "default" = "01-Cold-Memory" }

[fetch]
timeout_secs = 30
max_retries = 3
user_agent = "Buzz-WebIntel/0.1"
concurrency = 5

[extract]
engines = ["readability", "html2text", "scraper"]
prefer_first_success = true

[sanitize]
remove_selectors = ["nav", "footer", "aside", ".ad", "#comments"]
comm_quality_guard = true

[deduplicate]
key_fields = ["source_url", "content_sha256"]
backup_versions = 5

[write]
atomic = true
create_missing_dirs = true
```

## 5. 可觀測性
- 指標：`web_intel_fetch_total{status}`, `web_intel_write_total{status}`, `web_intel_dedup_hits_total`, `web_intel_latency_seconds_bucket`
- 日誌：JSON 結構化，含 `source_url`, `stage`, `duration_ms`, `status`, `error`
- 告警：`fetch_failure_rate_5m > 0.2`、寫入 Vault 失敗

## 6. 安全邊界
- **網路隔離**：僅允許 HTTPS，禁止私有 IP 段 (RFC1918)、localhost、元數據服務 (169.254.169.254)
- **沙箱執行**：Extract 階段在 `buzz-acp` 沙箱 (無網路、唯讀 tmpfs、CPU 2s 配額)
- **內容大小限制**：原始 HTML ≤ 10MB，提取文本 ≤ 1MB，超限截斷並標記 `truncated=true`
- **速率限制**：同域名 `max 10 req/min`，全域 `max 100 req/min`，Token Bucket

## 7. 回滾與恢復
- Vault 寫入前自動備份目標檔案至 `.buzz/backups/web-intel/<timestamp>/`
- `buzz skill web-intel rollback --url <url> --version <n>` 還原指定版本
- 災難恢復：`buzz skill web-intel export-backup` / `import-backup`

---

```antigravity_handoff
[MODULE]: web-intel-to-obsidian
[MVP_TARGET]: 自動化網頁情報入庫 Obsidian Vault —— 多源觸發、三引擎降級擷取、去雜質/去重/原子寫入、完整可觀測與回滾
[INPUT_SPEC]: URL 列表 (JSON)、Nostr Kind 30000 Event、Webhook JSON、CLI 參數
[OUTPUT_SPEC]: Vault Markdown 檔案 (Front-matter + Body)、指標 (Prometheus)、審計日誌、備份快照
[ACCEPTANCE]:
  - 4 類觸發源均可在 2 分鐘內完成「抓取→入庫」閉環
  - 同一 URL 重複觸發 10 次，Vault 僅產生 1 份檔案（去重生效）
  - 惡意頁面 (10MB+、腳本注入、私有 IP) 全部被沙箱攔截或截斷，不影響主進程
  - 網路抖動 (5% 失敗率) 下連續運行 1 小時無資料遺失、無死鎖
  - `rollback`、`export-backup`、`import-backup` 全部在 10 秒內完成
```
