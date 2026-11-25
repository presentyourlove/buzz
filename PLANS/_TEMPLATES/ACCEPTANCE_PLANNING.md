# 架構企劃/規格書驗收條件模板

> 適用場景：MVP 規格設計、跨模組演化計畫、技術選型決策、架構遷移藍圖。

---

## [MODULE]
模組名稱：如：企劃/Honey2, 架構/Pollen, 遷移/xxx

---

## [MVP_TARGET]
- 痛點描述：欲解決的單一架構痛點
- 成功定義：30 行以內 MVP 規格、可直接移交 Antigravity 落地

---

## [INPUT_SPEC]
輸入型別與格式範例：
```json
{
  "business_context": "業務背景與約束",
  "existing_contracts": ["API 合約", "Schema 版本"],
  "non_functional": {"latency_ms": 100, "throughput_qps": 1000},
  "stakeholders": ["@Fizz", "@Pollen", "@Sentry"]
}
```

---

## [OUTPUT_SPEC]
輸出型別與格式範例（標準 Antigravity 移交區塊）：
```antigravity_handoff
[MODULE]: 模組名稱
[MVP_TARGET]: 本次 MVP 欲解決的單一痛點
[INPUT_SPEC]: 輸入型別與格式範例
[OUTPUT_SPEC]: 輸出型別與格式範例
[ACCEPTANCE]: 驗收條件與測試用例
```

---

## [ACCEPTANCE]
驗收條件與測試用例：

| # | 驗收項目 | 測試步驟 | 預期結果 | 狀態 |
|---|----------|----------|----------|------|
| 1 | 規格脫水度 | 檢查計畫書代碼行數 ≤ 30 行 | 無實體實現代碼，僅 Struct/Enum/Trait/時序圖/矩陣 | ☐ |
| 2 | 介面完整性 | 核對 Trait/Struct 定義齊全 | 所有跨模組邊界有明確介面簽名 | ☐ |
| 3 | 可追溯性 | 每個決策點標註來源 | [source: URL/commit, added: YYYY-MM-DD] | ☐ |
| 4 | 依賴明確 | 列出所有上下游依賴 | 無隱性依賴，版本鎖定 | ☐ |
| 5 | 遷移路徑 | 給出分階段遷移步驟 | 每階段可獨立驗證、可回滾 | ☐ |
| 6 | 風險標註 | 識別技術/業務風險 | 風險等級、緩解措施、擁有者 | ☐ |
| 7 | Sentry 就緒 | 標註 READY_FOR_SENTRY_REVIEW | 可直接進入三閘審核 | ☐ |

---

## [REGRESSION]
回歸測試綁定點：

| 測試類型 | 綁定的生產代碼路徑 | 測試指令 | 守護目標 |
|----------|-------------------|----------|----------|
| Spec Review | PLANS/*.md | 人工審核清單 | 規格質量門檻 |
| Contract Test | crates/buzz-core/src/kind.rs | cargo test -p buzz-core | Kind 註冊表一致性 |
| Schema Diff | schema/tables/public/*.sql | ./bin/pgschema diff | Schema 不衝突 |
| API Compat | crates/buzz-sdk/src/ | cargo test -p buzz-sdk | SDK 介面相容 |

---

## [ROLLBACK]
失敗回滾步驟：

1. 偵測觸發：規格與實作嚴重偏離、介面破壞相容性、遷移中斷
2. 執行指令：
   - 規格：還原 PLANS/*.md 至上一版本
   - 代碼：git revert 相關實作提交
   - Schema：./scripts/reconcile-schema-after-pgschema.sql
3. 驗證恢復：重新跑規格審核 + 契約測試
4. 通知機制：@Sentry 標記 spec-revision，@Fizz 於 The Hive 通報
