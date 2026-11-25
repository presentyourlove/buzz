# 通用驗收條件模板

> **用途**：所有任務下單時必須引用此模板關鍵字段，確保交付可測、可驗、可回滾。

---

## [MODULE]
模組名稱：`[在此填寫具體模組名稱，如：buzz-agent/triggers, skills/daily-digest, 投研/基本面報告]`

---

## [MVP_TARGET]
本次 MVP 欲解決的單一痛點：
- **痛點描述**：`[一句話說明要解決什麼問題]`
- **成功定義**：`[完成後用戶能做到什麼/系統表現如何]`

---

## [INPUT_SPEC]
輸入型別與格式範例：
```json
{
  "field_name": "型別",
  "example": "實際範例值",
  "required": true,
  "description": "欄位說明"
}
```

---

## [OUTPUT_SPEC]
輸出型別與格式範例：
```json
{
  "field_name": "型別",
  "example": "預期輸出值",
  "description": "輸出欄位說明"
}
```

---

## [ACCEPTANCE]
驗收條件與測試用例（逐項可勾選）：

| # | 驗收項目 | 測試步驟 | 預期結果 | 狀態 |
|---|----------|----------|----------|------|
| 1 | `[功能點描述]` | `[具體操作步驟]` | `[可觀測的預期結果]` | ☐ |
| 2 | `[功能點描述]` | `[具體操作步驟]` | `[可觀測的預期結果]` | ☐ |
| 3 | `[邊界條件驗證]` | `[極限/異常輸入測試]` | `[正確處理/錯誤訊息]` | ☐ |
| 4 | `[效能/時效指標]` | `[負載/壓力測試步驟]` | `[延遲/吞吐/資源佔用指標]` | ☐ |

> **最低門檻**：第 1~3 項全部 ☑ 才能進入 Sentry 審核。

---

## [REGRESSION]
回歸測試綁定點（生產代碼路徑）：

| 測試類型 | 綁定的生產代碼路徑 | 測試指令 | 守護目標 |
|----------|-------------------|----------|----------|
| Unit | `crates/xxx/src/yyy.rs::function_name` | `cargo test -p xxx function_name` | 核心邏輯不回歸 |
| Integration | `crates/buzz-test-client/tests/e2e_*.rs` | `just test` | 端到端流程不中斷 |
| Contract | `schema/tables/public/xxx.sql` | `just check` | Schema 契約相容 |

---

## [ROLLBACK]
失敗回滾步驟：

1. **偵測觸發**：`[什麼指標/告警觸發回滾]`
2. **執行指令**：`[具體回滾命令，如：git revert, buzz pack rollback, 數據庫遷移回滾]`
3. **驗證恢復**：`[回滾後如何確認系統恢復正常]`
4. **通知機制**：`[自動/手動通知相關人員]`

---

## 使用範例

參見專用模板：
- `ACCEPTANCE_ENGINEERING.md` —— 工程實作/技能編寫
- `ACCEPTANCE_RESEARCH.md` —— 投研報告/分析
- `ACCEPTANCE_PLANNING.md` —— 架構企劃/規格書
