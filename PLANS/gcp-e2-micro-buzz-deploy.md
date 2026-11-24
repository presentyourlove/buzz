# GCP Free Tier (`e2-micro` 1GB RAM) Buzz 9 特工全棧與記憶遷移部署規格藍圖

> **狀態**：`IMPLEMENTED_READY_FOR_DEPLOY`  
> **目標機型**：Google Cloud Platform Free Tier `e2-micro`（`x86_64`, 2 vCPU 共享, 1 GB RAM, 30 GB Standard Persistent Disk）  
> **免費合規區域**：`us-west1`（奧勒岡）、`us-central1`（愛荷華）或 `us-east1`（南卡羅來納），磁碟必須選擇 **Standard Persistent Disk（非 SSD）<= 30 GB**，網路層級選擇 **Standard Tier**（每月 1 GB 免費出站流量內，連接 Relay 與 LLM API 流量極低）。

---

## 1. 為什麼 `e2-micro` (1 GB RAM) 需要專門優化？

| 原 Windows 配置直接搬上 Linux 的瓶頸 | GCP `e2-micro` 專屬瘦身方案 | 資源節省效果 |
| :--- | :--- | :--- |
| 9 位特工預設 `--agents 10` + Chromium BrowserPool (~3.5 GB RAM) | **單例按需喚醒 (`--agents 1`) + 停用瀏覽器池 (`BUZZ_DISABLE_BROWSER_POOL=1`) + 120 秒閒置休眠** | **3.5 GB ➔ ~90 MB**（平時待機） |
| 4 個獨立 Node.js 守護進程 (~250 MB RAM) | **四合一單進程守護引擎 (`gcp_unified_daemons.mjs`) + `--max-old-space-size=96`** | **250 MB ➔ ~55 MB** |
| 在 1 GB RAM 上直接 `cargo build --release` 必發生 OOM 死機 | **GitHub Actions (`.github/workflows/build-linux-x86_64.yml`) 免費 7 GB RAM 雲端編譯 + 本機啟用 ZRAM 與 4 GB Swap** | **免本地編譯且 0 OOM** |
| 本地 Docker 跑 Postgres + Redis + MinIO (~600 MB RAM) | **直連現有雲端 Relay (`wss://presentyourlove.communities.buzz.xyz`)**，`e2-micro` 專注跑特工與記憶庫 | **整機待機總耗用 ~380 MB / 1024 MB** |

---

## 2. 已產出之部署套件與記憶包清單

1. **雲端全量記憶與金鑰遷移包**：`C:\私人\buzz_gcp_cloud_bundle.tar.gz`
   - 打包腳本：`tools/pack_cloud_migration.py`
   - 內含：`buzz-obsidian` 全套知識金字塔、9 位特工 Nostr 私鑰 (`managed-agents.json`)、會話檢查點 (`retention/*.db`)、`archive.db`、`.env` 與雙棲工具腳本。
2. **GCP 一鍵初始化腳本**：`deploy/gcp-e2-micro/gcp-e2-micro-bootstrap.sh`
   - 自動配置 ZRAM 記憶體壓縮 + 4 GB Swap、安裝 Node.js 20 / Python 3 套件、解壓還原遷移包並註冊 `systemd` 服務。
3. **四合一省記憶體守護引擎**：`deploy/gcp-e2-micro/gcp_unified_daemons.mjs`
4. **9 特工低記憶體守護總管**：`deploy/gcp-e2-micro/gcp_buzz_fleet_supervisor.py` & `buzz-gcp-fleet.service`
5. **跨平台路徑正規化還原器**：`deploy/gcp-e2-micro/restore_cloud_migration.py`
6. **Antigravity 遠端代工遙控器**：`tools/gcp_remote_helper.py`
   - 支援在本地 Notebook 改完代碼/設定後透過加密 SSH/SCP 直接熱同步至 GCP，並支援 `switch-mode cloud/local` 防雙開互踢。
7. **手動觸發雲端編譯器**：`.github/workflows/build-linux-x86_64.yml`（僅限 `workflow_dispatch` 手動觸發，零平時配額消耗）。

---

## 3. 上雲 4 步標準操作 SOP

1. **在 GCP 建立 `e2-micro` 實例**：
   - Region：`us-west1`（或 `us-central1` / `us-east1`）
   - Machine type：`e2-micro`
   - Boot disk：Ubuntu 22.04 LTS / 24.04 LTS (`x86_64`)，**Standard persistent disk，30 GB**
   - Networking：Network Service Tiers 選 **Standard**
2. **下載 Linux 執行檔**：
   - 於私有 GitHub Repo 頁面手動執行一次 **Build Linux x86_64 Binaries** Action，取得 `buzz-linux-x86_64-binaries.tar.gz` 解壓至 GCP 的 `/usr/local/bin/`。
3. **上傳遷移包並執行初始化**：
   ```bash
   # 在本機上傳遷移包與安裝腳本
   scp C:\私人\buzz_gcp_cloud_bundle.tar.gz ubuntu@<GCP_IP>:~/
   ssh ubuntu@<GCP_IP>
   mkdir -p /opt/buzz && tar -xzf ~/buzz_gcp_cloud_bundle.tar.gz -C /opt/buzz gcp_deploy
   bash /opt/buzz/gcp_deploy/gcp-e2-micro-bootstrap.sh ~/buzz_gcp_cloud_bundle.tar.gz
   ```
4. **Notebook 與雲端協同代工**：
   - 於 `C:\私人\ai agent\buzz\.env` 填入 `GCP_SSH_HOST=ubuntu@<GCP_IP>` 與 `GCP_SSH_KEY`。
   - 執行 `python tools/gcp_remote_helper.py switch-mode cloud` 讓雲端 24/7 接管。
   - 日後要找 Antigravity 代工修改技能或查 Log，直接透過 `python tools/gcp_remote_helper.py logs`、`push-code`、`push-config` 即可秒級同步！
