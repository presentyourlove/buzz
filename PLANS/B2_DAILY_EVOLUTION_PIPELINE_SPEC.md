# B2：每日進化萃取流水線規格書（v2026-11-26 修正版）

> **修正說明**：此規格取代 2024-11-24 的舊版 B2 規格，依據現有 `/opt/buzz/PLANS/daily_evolution/daily_evolution.py` 實作現況與核心能力重新擬定。標記為 **待實作（Awaiting Implementation）**，由 Pollen 接手落地。

---

## 1. 目標與範圍

建立 **自動化每日對話摘要、決策複盤與 Obsidian Vault 雙向同步** 的端到端流水線：
- 讀取當日跨頻道訊息（工程頻道 + 主理人私訊）
- 執行結構化分析（關鍵字、動作項目、阻礙、決策、Git 變更）
- 呼叫 Honey2 模型進行深度系統進化建議（高/低風險架構、技能產出/合成）
- 產出兩層制成品：
  1. **完整計畫書** → `PLANS/YYYY-MM-DD_每日系統進化提案.md`（Markdown + YAML 前置資料）
  2. **極簡行動卡片** → 發送至 DM/頻道（含 4 選項批准指令）
- 支援 **技能自動合成與註冊**（新技能產出 + 基礎技能合成）
- **Obsidian 雙向同步**：計畫書落盤至 `/opt/buzz-obsidian/wiki/02-Daily-Evolution/` 並更新索引

---

## 2. 輸入規格

| 輸入來源 | 格式 | 說明 |
|----------|------|------|
| 跨頻道訊息 | Nostr 事件陣列 (Kind 9/40002) | 含 `channel_id`、`author_pubkey`、`content`、`created_at` |
| Git 變更 | `git log --oneline --since="..."` | 多倉庫掃描（`REPOS/` 下各專案） |
| 記憶庫 | `buzz mem get` / 檔案掃描 | Core memory + Cold memory (`/opt/buzz/MEMORY/`) |
| 已安裝技能 | `buzz skills list --installed` | 技能名稱、版本、路徑 |
| Honey2 配置 | `managed-agents.json` | 模型名稱、OpenRouter API Key、啟用狀態 |

---

## 3. 輸出規格

### 3.1 完整計畫書 (`PLANS/YYYY-MM-DD_每日系統進化提案.md`)

**結構**：
```markdown
---
title: "每日系統進化提案 - YYYY-MM-DD"
tags: [daily-evolution, optimization, skill-synthesis, automated]
status: pending-approval
created: YYYY-MM-DD
version: "3.0"
---

# 每日系統進化提案 - YYYY-MM-DD
> 模板版本：3.0 (全景記憶研究 + Honey2 模型驅動 + 技能產出/互相合成)
> 推理引擎：<model-name>
> 生成日期：YYYY-MM-DD (Asia/Taipei)

## 📊 本日活動與知識庫回顧摘要
| 指標 | 數值 |
|------|------|
| 總訊息數 | N |
| 活躍成員數 | M |
| 記憶筆記複盤 | K |
| Git 提交數 | L |
| 識別技能候選 | P |

## 🧭 Honey2 深度系統進化建議
### 🔴 高風險系統架構升級 (Antigravity 後台代工)
- A1. <描述> | 風險等級：高 | 驗收：<條件>
- A2. <描述> | 風險等級：高 | 驗收：<條件>

### 🟢 低風險特工進化項目 (Pollen/Honey2 實作)
- B1. <描述> | 風險等級：低 | 驗收：<條件>
- B2. <描述> | 風險等級：低 | 驗收：<條件>

### ⚙️ 流程改善 / 技術債務 / 團隊協作 / 自動化機會
（各類別各 1-2 項，含 `id`、`description`、`source`、`checked`）

### 🧩 技能產出與互相合成建議
- 🆕 新技能產出 `技能名`：<原因>
- 🔗 技能合成 `基礎A + 基礎B` ➔ `合成技能`：<原因>

## ✅ 審核與執行決策矩陣
| 代碼 | 指令 | 效力 |
|------|------|------|
| 1 / 同意特工 | 授權 Pollen/Honey2 實作低風險項目 | 立即派工 |
| 2 / 交由後台 | 委派 Antigravity 處理高風險升級 | 開立 Antigravity Handoff |
| 同意技能: <名稱> | 審核通過特定技能，交由 Sentry 驗收 | 雙軌落庫啟用 |
| 0 / 暫緩 | 全數歸檔，不執行 | Wax 歸檔 |

## 📎 結構化元數據 (JSON)
```json
{ "template_version": "3.0", "llm_model": "...", "channel_id": "...", "date": "...", ... }
```
```

### 3.2 極簡行動卡片（DM/頻道推播）

```markdown
## 📅 每日系統進化提案 - YYYY-MM-DD
系統自動生成之優化提案已就緒，等待審核。

### 📊 本日活動統計
- 分析訊息：N 則
- 活躍成員：M 位
- 技能產出／合成候選：P 項

### 📄 完整計畫書
已存檔至：`PLANS/YYYY-MM-DD_每日系統進化提案.md`
```

---

## 4. 核心模組與介面契約

### 4.1 `DailyEvolutionPipeline` 類別（`/opt/buzz/PLANS/daily_evolution/daily_evolution.py`）

**公開方法**：
- `run(post_to_channel: bool = True) -> Dict[str, Any]`：主入口，回傳 `{proposal_path, summary, analysis, recommendations, skill_candidates}`

**內部關鍵方法**（需保持介面穩定）：
| 方法 | 輸入 | 輸出 | 說明 |
|------|------|------|------|
| `fetch_today_messages()` | — | `List[Dict]` | 讀取當日跨頻道訊息 |
| `analyze_messages(msgs)` | `List[Dict]` | `Dict` | 結構化分析（關鍵字、動作項、阻礙、決策、作者活躍度） |
| `fetch_git_changes()` | — | `List[str]` | 多倉庫 Git 提交掃描 |
| `load_memories_and_skills()` | — | `Tuple[Dict, Dict]` | 記憶庫與已安裝技能載入 |
| `generate_dynamic_recommendations()` | analysis, commits, memories, skills | `Dict` | 呼叫 Honey2 模型或回退引擎 |
| `generate_proposal()` | analysis, date, skills, recommendations, memories | `Tuple[str, str]` | 產出完整計畫書 + 極簡摘要 |
| `sync_to_obsidian()` | proposal_path, date | `bool` | Obsidian 雙向同步（落盤 + 索引更新） |

### 4.2 Honey2 模型呼叫協定

- **Endpoint**：OpenRouter `/api/v1/chat/completions`
- **Model**：從 `managed-agents.json` 讀取（預設 `nvidia/nemotron-3-ultra-550b-a55b:free`）
- **Timeout**：15 秒，最多重試 2 次（429/503 退避 2 秒）
- **Prompt**：系統提示詞 + 使用者內容（含分析摘要、Git 變更、記憶脈絡、技能清單）
- **輸出格式**：嚴格 JSON，含 `high_risk_arch`、`low_risk_agent`、`skill_suggestions` 等欄位
- **回退機制**：LLM 失敗時啟用 `_generate_contextual_fallback_recommendations()` 基於記憶痛點生成具體建議

### 4.3 技能合成邏輯

- **新技能產出**：識別高價值重複流程，產出獨立技能模組
- **基礎技能合成**：2-3 個現有技能組合 → 新複合技能（如 `daily-digest + investment-research` ➔ `investment-daily-brief`）
- **Schema 驗證**：輸出需通過 `daily_evolution_schema.json` 驗證

---

## 5. 驗收條件

| 條件編號 | 驗收項目 | 通過標準 |
|----------|----------|----------|
| AC-01 | 完整計畫書生成 | `PLANS/YYYY-MM-DD_每日系統進化提案.md` 存在、含 YAML 前置資料、Markdown 結構完整 |
| AC-02 | 極簡行動卡片生成 | 回傳字串含統計數字、計畫書路徑、4 選項指令 |
| AC-03 | Honey2 模型呼叫 | 成功呼叫 OpenRouter、解析 JSON、回傳建議結構；離線時回退引擎啟動且產出非空建議 |
| AC-04 | Git 多倉庫掃描 | `REPOS/` 下各專案提交正確抓取、格式化為 `[repo] commit-msg` |
| AC-05 | 記憶庫載入 | Core memory + Cold memory 正確合併、提供 `combined_context` |
| AC-06 | Obsidian 同步 | 計畫書複製至 `/opt/buzz-obsidian/wiki/02-Daily-Evolution/`、索引 `wiki/INDEX.md` 更新雙向鏈結 |
| AC-07 | 技能合成輸出 | 產出 `skill_suggestions` 陣列，含 `name`、`kind` (new/synthesis)、`base_skills`、`description` |
| AC-08 | Schema 驗證 | 完整計畫書 JSON 元數據通過 `daily_evolution_schema.json` 驗證 |
| AC-09 | CLI 介面 | `python3 daily_evolution.py --date YYYY-MM-DD --dry-run` 可單獨執行分析不發布 |
| AC-10 | 錯誤處理 | 網路/模型/檔案錯誤均有明確錯誤訊息、不中斷主流程、記錄至 stderr |

---

## 6. 執行指令與測試

```bash
# 完整流程（含發布）
python3 /opt/buzz/PLANS/daily_evolution/daily_evolution.py

# 僅分析不發布（乾跑）
python3 /opt/buzz/PLANS/daily_evolution/daily_evolution.py --date 2026-11-26 --dry-run

# 語法檢查
python3 -m py_compile /opt/buzz/PLANS/daily_evolution/daily_evolution.py

# Schema 驗證（需安裝 jsonschema）
python3 -c "import json, jsonschema; jsonschema.validate(json.load(open('PLANS/2026-11-26_每日系統進化提案.md')), json.load(open('PLANS/daily_evolution_schema.json')))"
```

---

## 7. 部署與排程

- **排程觸發**：Port 8080 Proactive Trigger Orchestrator（`crates/buzz-agent/src/triggers/`）每日 02:00 (Asia/Taipei) 自動執行
- **手動觸發**：`buzz workflow trigger daily-evolution --date YYYY-MM-DD`
- **日誌**：輸出至 `WORK_LOGS/daily_evolution_YYYYMMDD.log`

---

## 8. 相依性與環境變數

| 變數 | 必填 | 說明 |
|------|------|------|
| `OPENROUTER_API_KEY` | 是 | Honey2 模型呼叫金鑰（亦可從 `managed-agents.json` 讀取） |
| `BUZZ_RELAY_URL` | 是 | Nostr Relay 連線位址 |
| `BUZZ_PRIVATE_KEY` | 是 | 簽名發布事件使用 |
| `BUZZ_AUTH_TAG` | 否 | 管理型代理驗證標籤 |

---

## 9. 狀態追蹤

| 狀態 | 說明 | 負責人 |
|------|------|--------|
| 📋 **待實作** | 規格已定稿，等待 Pollen 接手代碼落地 | Pollen |
| 🔄 進行中 | 代碼修改中 | Pollen |
| ✅ 驗收中 | Sentry 三閘審核 | Sentry |
| 📦 已歸檔 | Wax 沉澱完成 | Wax |

---

> **備註**：此規格為 B2 任務的唯一授權實作依據。舊版 `B2_BLUEPRINT.md`、`B2_PROACTIVE_TRIGGER_ORCHESTRATOR_BLUEPRINT.md`、`B2_TICKET_ISOLATION_SPEC.md` 僅供歷史參考，不作為實作依據。
