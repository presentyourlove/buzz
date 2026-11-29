# obsidian-digest-sync 交付與維運手冊 (Handoff)

- **模組名稱**：`obsidian-digest-sync`
- **負責角色**：Wax（知識清潔工）
- **版本**：`1.0.0`
- **狀態**：Active (已修正 OpenRouter 硬編碼與 Frontmatter 物件漂移)

---

## 🚀 運行方式

### 1. 單次收割 (Run Once)
```bash
cd skills/obsidian-digest-sync
node main.js --run-once                  # 預設收割昨日
node main.js --run-once --date 2026-11-28 # 收割指定日期
```

### 2. 批次補收 (Batch Harvest)
```bash
node main.js --batch --start 2026-11-20 --end 2026-11-28
```

### 3. 常駐守護模式 (Daemon Mode)
```bash
npm install # 首次啟動請確認安裝 node-cron
node main.js --daemon
```

---

## ⚙️ 核心配置與環境變數

| 變數名稱 | 預設值 | 說明 |
| :--- | :--- | :--- |
| `BUZZ_DIGEST_SYNC_CHANNEL` | `5ca019f6-1a27-592a-b015-4baf0eb33572` | 來源頻道 ID |
| `BUZZ_OBSIDIAN_VAULT_PATH` | Windows: `C:/私人/ai agent/buzz-obsidian`<br>Linux: `/opt/buzz-obsidian` | Obsidian Vault 根目錄 |
| `BUZZ_DIGEST_OUTPUT_DIR` | `wiki/02-Conversation-Digest` | 輸出筆記目錄 |
| `BUZZ_LLM_KEY` | *(選填)* | LLM 萃取金鑰（未設定時自動走啟發式關鍵字萃取） |
| `BUZZ_LLM_BASE_URL` | *(選填)* | OpenAI 相容端點 URL |
| `BUZZ_SYNC_OBSIDIAN_CMD` | `node PLANS/sync_obsidian/main.mjs` | 第二大腦外部同步指令 |
| `BUZZ_SYNC_WORKING_DIR` | `~/.buzz` | 外部同步命令工作目錄 |

---

## 🛡️ 容錯與已知限制

1. **零成本離線降級**：若未配置遠端 LLM API，系統將自動啟動內建的 `heuristicExtract` 演算法，從對話萃取關鍵決策與待辦，絕不中斷同步流程。
2. **路徑假設**：外部同步腳本假設 `working_dir` 下有 `PLANS/sync_obsidian/main.mjs`，在 GCP 部署時需確保該目錄已就緒。
