# 工程實作/技能編寫驗收條件模板

> **適用場景**：Rust/Python/TypeScript 代碼實作、技能開發、CLI 子命令、HTTP 端點、資料庫遷移、前端組件。

---

## [MODULE]
模組名稱：`[如：crates/buzz-agent/src/triggers, skills/quant-portfolio-risk-sentinel, desktop/src/features/xxx]`

---

## [MVP_TARGET]
- **痛點描述**：`[具體要解決的工程問題]`
- **成功定義**：`[代碼編譯通過、測試綠燈、功能可手動驗證]`

---

## [INPUT_SPEC]
輸入型別與格式範例：
```json
{
  "spec_file": "PLANS/xxx_SPEC.md",
  "dependencies": ["crate_a", "crate_b"],
  "breaking_changes": false,
  "config_schema": "{...}"
}
```

---

## [OUTPUT_SPEC]
輸出型別與格式範例：
```json
{
  "files_changed": ["src/xxx.rs", "tests/xxx.rs", "Cargo.toml"],
  "new_tests": ["test_function_name", "test_edge_case"],
  "binary_size_delta_kb": 12,
  "compile_time_sec": 45
}
```

---

## [ACCEPTANCE]
驗收條件與測試用例：

| # | 驗收項目 | 測試步驟 | 預期結果 | 狀態 |
|---|----------|----------|----------|------|
| 1 | **編譯通過** | `cargo build --release -p <crate>` | 無 warning/error，產出物正常 | ☐ |
| 2 | **單元測試全綠** | `cargo test -p <crate>` | 所有測試通過，覆蓋率 ≥ 80% | ☐ |
| 3 | **整合測試通過** | `just test` | E2E 流程無回歸 | ☐ |
| 4 | **靜態檢查通過** | `just check` / `cargo clippy` | 無 clippy warning，fmt 乾淨 | ☐ |
| 5 | **功能手動驗證** | 依 SPEC 操作流程 | 功能符合 [MVP_TARGET] 定義 | ☐ |
| 6 | **邊界/錯誤處理** | 傳遞無效輸入、斷網、超時 | 返回明確錯誤碼，不 panic | ☐ |
| 7 | **效能基線** | `cargo bench` / 負載測試 | 延遲/吞吐在預算內，無記憶體洩漏 | ☐ |
| 8 | **安全掃描** | `cargo audit` / `cargo deny` | 無高危漏洞，依賴許可證相容 | ☐ |

---

## [REGRESSION]
回歸測試綁定點：

| 測試類型 | 綁定的生產代碼路徑 | 測試指令 | 守護目標 |
|----------|-------------------|----------|----------|
| Unit | `crates/<crate>/src/<module>.rs::<fn>` | `cargo test -p <crate> <fn>` | 核心邏輯不回歸 |
| Integration | `crates/buzz-test-client/tests/e2e_*.rs` | `just test` | 端到端流程不中斷 |
| Contract | `schema/tables/public/<table>.sql` | `just check` | Schema 契約相容 |
| API | `crates/buzz-cli/src/commands/<cmd>.rs` | `buzz <cmd> --help` | CLI 介面穩定 |

---

## [ROLLBACK]
失敗回滾步驟：

1. **偵測觸發**：CI 紅燈、生產環境錯誤率 > 1%、效能退化 > 20%
2. **執行指令**：
   - 代碼：`git revert <commit-hash> && git push`
   - 數據庫：`./scripts/reconcile-schema-after-pgschema.sql` (若有 migration)
   - 部署：`buzz pack rollback` / Helm `rollout undo`
3. **驗證恢復**：跑全量 `just ci`，確認關鍵指標回到基線
4. **通知機制**：自動在 PR 添加標籤 `rollback-needed`，@Fizz 於 The Hive 通報
