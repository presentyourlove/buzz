---
name: "obsidian-digest-sync"
description: "Obsidian 摘要同步技能 - 將每日進化報告自動同步至 Obsidian 知識庫"
---

# Obsidian Digest Sync (Obsidian 摘要同步)

## 技能定位

提供每日對話摘要的自動化生成與 Obsidian Vault 雙向同步能力，將 Buzz 平台的每日進化報告、決策複盤、技能提案等結構化知識自動沉澱至本地知識庫，支援標籤組織、模板渲染與增量同步。

## 核心能力

1. **每日摘要收割** - 從 Buzz Relay 查詢指定日期/頻道的訊息，生成結構化每日進化報告
2. **模板化渲染** - 使用 Handlebars 模板引擎生成標準化 Markdown 輸出
3. **Obsidian Vault 同步** - 寫入每日筆記至指定資料夾，自動添加 YAML Front Matter 與標籤
4. **增量/批次模式** - 支援單次收割、批次區間收割、常駐守護進程三種運行模式
5. **外部同步命令** - 整合既有 `sync_obsidian/main.mjs` 腳本完成 Git 提交與推送

## 配置選項

| 參數 | 類型 | 預設值 | 說明 |
|------|------|--------|------|
| `vault_path` | string | **必填** | Obsidian Vault 絕對路徑 |
| `daily_note_folder` | string | `wiki/02-Conversation-Digest/Daily` | 每日筆記相對 Vault 的資料夾路徑 |
| `tags` | string[] | `["daily-evolution", "buzz", "auto-sync"]` | 自動添加的標籤陣列 |

## 環境變數（CLI 模式）

| 變數 | 說明 | 預設值 |
|------|------|--------|
| `BUZZ_DIGEST_SYNC_CHANNEL` | 目標頻道 ID | `5ca019f6-1a27-592a-b015-4baf0eb33572` |
| `BUZZ_OBSIDIAN_VAULT_PATH` | Vault 絕對路徑 | `c:/私人/ai agent/buzz-obsidian` |
| `BUZZ_DIGEST_OUTPUT_DIR` | 輸出目錄 | `wiki/02-Conversation-Digest` |
| `BUZZ_SYNC_OBSIDIAN_CMD` | 外部同步命令 | `node PLANS/sync_obsidian/main.mjs` |
| `BUZZ_SYNC_WORKING_DIR` | 工作目錄 | `/c/Users/user/.buzz` |

## 使用方式

### 作為模組引用

```javascript
import { DigestSync } from './main.js';

const sync = new DigestSync({
  vault_path: 'C:/私人/ai agent/buzz-obsidian',
  output_dir: 'wiki/02-Conversation-Digest',
  tags: ['daily-evolution', 'buzz', 'auto-sync']
});

// 單次收割指定日期（未傳入日期預設為昨天）
await sync.runOnce('2026-11-22');

// 批次收割區間
await sync.runBatch('2026-11-20', '2026-11-22');
```

### CLI 模式

```bash
# 單次收割昨天（支援 --daily 別名）
node main.js --run-once
node main.js --daily

# 單次收割指定日期
node main.js --run-once --date 2026-11-22

# 批次收割區間（支援 --run-range 別名）
node main.js --batch --start 2026-11-20 --end 2026-11-22
node main.js --run-range --start 2026-11-20 --end 2026-11-22

# 常駐守護模式（每日 02:00 自動收割前一天）
node main.js --daemon
```

## 輸出格式

生成的每日筆記包含：

```markdown
---
date: 2026-11-22
channel: general
message_count: 85
tags: [daily-evolution, buzz, auto-sync]
synced_at: 2026-11-23T01:23:45.123Z
---

# 每日進化報告 - 2026-11-22

## 📊 統計概覽
- 訊息總數：85
- 參與特工：Fizz, Honey2, Pollen, Sentry, Wax
- 審核記憶：13 筆

## 🎯 核心決策
...

## 🛠️ 技能提案
...

## 📝 待辦追蹤
...
```

## Hook 接口

| Hook | 觸發時機 | 參數 |
|------|----------|------|
| `on_daily_evolution_complete` | 每日進化報告生成完成 | `{ date, channel_id, message_count, report_path }` |
| `on_manual_trigger` | 手動觸發同步 | `{ days_back: number }` |

## 測試

```bash
cd skills/obsidian-digest-sync
node test_sync.js
```

## 依賴與部署說明

- Node.js 內建模組：`fs`, `path`, `child_process`, `url`, `os`
- 外部 npm 依賴：`node-cron` (^3.0.3，用於 `--daemon` 常駐排程，使用前須執行 `npm install`)
- 摘要萃取引擎：預設內建啟發式關鍵字降級引擎（`heuristicExtract`），無外部強制 LLM 金鑰依賴；若環境變數配置了 `BUZZ_LLM_KEY` 與 `BUZZ_LLM_BASE_URL`，則自動升級為模型萃取。
- 外部同步依賴：`sync_command` 預設在 `working_dir`（預設為 `~/.buzz`）下調用 `node PLANS/sync_obsidian/main.mjs`，部署時須確保目標工作目錄包含對應同步腳本。
