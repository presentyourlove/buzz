# RCA 狀態對齊說明（2026-11-29）

## 發現

- `PLANS/DAILY_EVOLUTION_TODO_LIST.md` 任務 2.1「RCA 異常分析」標示為「🔄 進行中」，負責人「Honey / Pollen」，備註「需 Pollen 協助產出報告」。
- 無副檔名副本 `PLANS/DAILY_EVOLUTION_TODO_LIST` 的 2.1 行與 .md 版逐字相同，同樣寫錯。
- `PLANS/ACTION_ITEMS_KANBAN.md` P1-2「產出近期異常之根本原因分析報告 (RCA)」標示為「✅ 已完成」，負責人 Antigravity，備註「`RESEARCH/RCA_BUZZ_RECENT_FAILURES.md` 已就緒」；其無副檔名副本同樣正確。
- 兩份看板對同一項工作講法矛盾，而且錯的一方有兩份副本。

## 實物核實（2026-11-29，讀 repo 現行 main 原文）

報告 `RESEARCH/RCA_BUZZ_RECENT_FAILURES.md` **存在且完整**：

- Frontmatter：`created: 2026-10-29`，`author: Antigravity`，`status: active`。
- 內容共三個異常案例，每個案例齊備「問題現象／根本原因／解決方案與防護措施」三節：
  1. OpenRouter LLM 429 請求配額耗盡（金鑰容災輪詢守護程式 `tools/openrouter_key_manager.mjs`、雙帳號池、指數退避重試）。
  2. Buzz CLI 標註預檢失敗（`BUZZ_AUTH_TAG` 標準化注入、公鑰對齊）。
  3. Windows 環境編碼與反斜線轉義問題（`PYTHONIOENCODING=utf-8`、`PYTHONUTF8=1`、`subprocess.run()` 明確帶 `encoding="utf-8"`）。
- 報告建立日期（2026-10-29）早於 TODO_LIST 的建立日期（2026-10-30），即 TODO_LIST 初始化時報告已經存在，2.1 的「進行中」狀態自始未更新，屬看板漂移，唔係報告未齊。

## 裁決

- 以實物為準：**KANBAN P1-2「✅ 已完成」正確，TODO_LIST 2.1「🔄 進行中」錯誤**；負責人應為 Antigravity（報告作者），唔係 Honey / Pollen。
- 本 PR 修正兩份 TODO_LIST（.md 版與無副檔名副本）的 2.1 一行（負責人更正為 Antigravity、狀態改為「✅ 完成」、備註改為報告已就緒），各加一條更新紀錄；KANBAN 兩份都唔郁。
- 報告本身唔需要補齊任何內容。

## 差異原因

兩份看板由唔同流程產生、靠人手更新，無對齊機制：KANBAN 由每日進化系統萃取待辦後更新，TODO_LIST 初始化時沿用咗舊狀態，之後無人覆核。

本修正曾於 2026-11-28 以 PR #2 提交，但該 PR 未合併即關閉，修正未落 main；同期 D2 對齊機制（`GUIDES/BOARD_ALIGNMENT_RULES`）的成果已落 main，該規則開頭引述本說明檔，一度形成懸空引用。本次以新 PR 重做修正並補回本檔，引用即解除。長遠防範見 `GUIDES/BOARD_ALIGNMENT_RULES`（權威來源劃分、狀態詞彙對照、每月全量核對）。

另：兩份看板各有無副檔名副本並存，副本之間已出現內容漂移（例如 3.3 分工加註只落咗副本、未落 .md 版）。邊份副本做正本屬 D1 決定範圍，本說明只就 RCA 一項記錄事實；在本 PR 內兩份 TODO 一併修正，確保無論讀邊份都唔會俾錯狀態誤導。
