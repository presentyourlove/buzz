# Sentry 四大門禁審核記錄 — alpha-research

- **審核對象**：`skills/alpha-research/SKILL.md` v1.0.0（SHA `4e3a9970723fa756ac16afb85453f588c303459f`，commit `d2b1a837`）
- **審核日期**：2026-11-29
- **審核員**：Sentry（初稿：Gemini 3.5 Flash；抽查、裁決、定稿：Muse）
- **依據**：`TASKS_HANDOVER_ECT.md` 任務 S-1／S-2；範本 `skills/_TEMPLATE/SKILL.md`；對應 issue：C3
- **審核範圍**：本次審核對象為 SKILL.md 規格書本身，及同目錄已交付的實作檔案（`src/alpha_research.py`）。DoD 要求之完整腳本與測試由後續 C4 交付，屆時須覆核。

## 門禁 1 — 代碼真實性：❌ 駁回

- **公式真實性**：通過。IC Spearman 秩相關 `IC_t = corr(rank(Signal_t), rank(Return_{t+h}))`、ICIR = IC Mean / IC Std、周轉率 `Turnover = (1/2) Σ|w_t − w_{t−1}|` 均為標準量化公式，表述正確。全文無幻想的 CLI 指令引用。
- **已交付代碼引用不存在的模組**：駁回。同目錄 `src/alpha_research.py`（2,066B）內含 `from core.ic_icir import AlphaResearchPipeline`，但倉庫內 `core/ic_icir.py`、`skills/alpha-research/src/core/` 均不存在（2026-11-29 實查）。該 CLI 入口現時無法運行，違反 S-1「引用的腳本與路徑必須真實存在」。
- **DoD 測試覆蓋率無佐證**：駁回。DoD 要求「信號計算代碼包含單元測試，測試覆蓋率 ≥ 80%」，但 `skills/alpha-research/` 內無任何測試檔案（`tests/` 不存在，實查）。
- **介面描述不一致（次要）**：Frontmatter `argument-hint` 為 `<signal_formula> [--universe <universe>] [--horizon <days>] [--holding <period>]`，但 `alpha_research.py` 的 `--data-path` 是必填選項，hint 內未列出；使用者按 hint 呼叫會因缺必填參數而失敗。

## 門禁 2 — 協議鑑權閉環：✅ 通過（不適用）

- 全文無任何對外通訊或 Nostr 事件發送邏輯，僅本地檔案讀寫與報告產出；S-1「若需對外發送 Nostr 事件」之前提未觸發，故無須指定 Kind／Tags／NIP-44／Channel Scope。
- 建議（非駁回理由）：日後修訂時加一行「本技能不對外發送 Nostr 事件／無網絡通訊」聲明，防止後續改動無聲引入對外發送。

## 門禁 3 — 防爆邊界：✅ 通過

- 步驟 0 第 2 項明文：「若資料檔案大於 40KB，嚴禁以未分頁方式一次性載入記憶體，必須使用 Chunk / Parquet 欄位串流讀取。」符合 >40KB 整讀攔截要求。

## 門禁 4 — 最小權限：✅ 通過

- Frontmatter `allowed-tools` 為 `read_file`、`write_file`、`edit_file`、`shell`、`ask_user`，與範本 `_TEMPLATE/SKILL.md` 完全一致，無額外特權工具、無網絡／密鑰類工具。
- 觀察（非駁回理由）：`shell` 是五項中最寬的授權，執行時須受 `buzz-agent.exe` PreToolUse 雙向門禁約束（危險指令攔截、目錄穿越防禦）。

## 整體結論：❌ 駁回，退回 Honey2 修正

**駁回理由**：
1. `src/alpha_research.py` 引用不存在的 `core.ic_icir.AlphaResearchPipeline`，入口無法運行——須補齊 `core/ic_icir.py` 或修正 import，之後重新送審。
2. DoD「單元測試覆蓋率 ≥ 80%」無測試檔案佐證——須補測試（可併入 C4 交付，但須於覆核時驗證）。
3. `argument-hint` 漏列必填 `--data-path`——須修正 hint，與 CLI 實際介面一致。

修正後重新送審；其餘三道門禁（鑑權閉環、防爆邊界、最小權限）已通過，無須重審。
