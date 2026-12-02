# Antigravity 移交協議標準規範 (`antigravity_handoff` Protocol v1.0)

> **適用範圍**：Buzz 蜂群特工（Honey2 / Pollen / Fizz / Sentry）與後台工程代工代理人（Antigravity）之間的跨端需求與規格移交。  
> **自動驗證工具**：`scripts/antigravity_handoff_validator.py`

---

## 1. 標準區塊格式

凡涉及 Rust 後台架構開發、跨服務整合或需交由 Antigravity 代工落地的需求，特工產出規格後**必須**使用以下 `antigravity_handoff` 區塊封裝（或使用頂層 `## [FIELD]` 標題格式）：

```antigravity_handoff
[MODULE]: 模組名稱（例如：crates/buzz-agent/src/semantic_router.rs）
[MVP_TARGET]: 本次 MVP 欲解決的單一明確痛點與成功定義
[INPUT_SPEC]: 輸入資料型別、結構欄位與格式範例
[OUTPUT_SPEC]: 輸出資料型別、錯誤處理與格式範例
[ACCEPTANCE]: 具體可執行之驗收條件與自動化測試用例
```

---

## 2. 必填五大欄位規格

| 欄位鍵值 | 說明 | 驗證規則 |
|---|---|---|
| `[MODULE]` | 目標實作模組或檔案代號 | 非空字串，不得包含佔位符（如 `TBD`、`TODO`） |
| `[MVP_TARGET]` | 單一痛點與可量化目標 | 非空字串，建議簡明扼要 |
| `[INPUT_SPEC]` | 輸入結構與範例 | 非空字串，應具明確型別或 JSON/Struct 定義 |
| `[OUTPUT_SPEC]` | 輸出結構與範例 | 非空字串，應具明確返回型別與失敗降級行為 |
| `[ACCEPTANCE]` | 驗收門檻與測試項目 | 非空字串，至少包含 1 項可自動化驗證之條件 |

---

## 3. 驗證錯誤碼規範

| 錯誤碼 | 觸發條件 | 處置建議 |
|---|---|---|
| `HANDOFF_EMPTY_INPUT` | 輸入文本為空或無法辨識 | 補齊標準 `antigravity_handoff` 區塊 |
| `HANDOFF_MISSING_FIELD` | 缺少 `[MODULE]` 等五大必填欄位之一 | 逐項補全缺少的欄位標籤 |
| `HANDOFF_EMPTY_VALUE` | 欄位標籤存在但內容為空白或僅含 `TBD` | 填入實際規格定義後再送審 |
| `HANDOFF_PARSE_ERROR` | 區塊格式損毀無法解析 | 依照第 1 節範本重新格式化 |
