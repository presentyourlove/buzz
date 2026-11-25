---
title: "B1 - qa-guard 驗收三閘自動化擴充規格"
tags: [B1, qa-guard, acceptance-gate, automation, spec]
status: READY_FOR_SENTRY_REVIEW
created: 2026-11-25
version: "1.0"
---

# B1 - qa-guard 驗收三閘自動化擴充規格

## 📋 任務概述
擴充現有 `qa-guard` 技能，新增 `--gate=acceptance` 參數，讀取驗收模板於 PR 階段自動核對（編譯/單測/整測/回歸/回滾），失敗即阻擋合併並回寫結果。

## 🎯 核心目標
- 在 PR 檢查階段引入「驗收閘門」機制
- 自動讀取 `ACCEPTANCE_*.md` 模板進行五維驗收核對
- 任一維度失敗即阻擋合併，並將詳細結果回寫 PR 評論

## 🔧 技術規格

### 1. 新增 CLI 參數
```rust
// skills/qa-guard/main.rs 新增參數解析
#[derive(Debug, Clone, clap::ValueEnum)]
pub enum GateMode {
    /// 基礎語法/編碼檢查（現有行為）
    Basic,
    /// 驗收三閘模式：編譯 + 單測 + 整測 + 回歸 + 回滾
    Acceptance,
}

#[derive(Parser, Debug)]
pub struct Args {
    // ... 現有參數 ...
    #[arg(long, value_enum, default_value_t = GateMode::Basic)]
    pub gate: GateMode,
    
    #[arg(long, default_value = "ACCEPTANCE_TEMPLATE.md")]
    pub acceptance_template: String,
}
```

### 2. 驗收模板結構 (ACCEPTANCE_TEMPLATE.md)
```markdown
# 驗收模板

## 1. 編譯驗收 (compile)
- [ ] `cargo check --workspace` 零錯誤
- [ ] `cargo build --release` 成功
- [ ] 無新增 `unsafe` 代碼

## 2. 單元測試驗收 (unit-test)
- [ ] `cargo test --lib` 全綠
- [ ] 覆蓋率 ≥ 80%（核心模組）
- [ ] 新增測試 ≥ 1 針對變更邏輯

## 3. 整合測試驗收 (integration-test)
- [ ] `cargo test --test integration` 全綠
- [ ] E2E 關鍵路徑通過
- [ ] 無資料庫遷移衝突

## 4. 回歸測試驗收 (regression)
- [ ] 既有測試套件零失敗
- [ ] 無破壞性 API 變更
- [ ] 效能基準無顯著退化 (>5%)

## 5. 回滾驗收 (rollback)
- [ ] 提供 `down` 遷移腳本
- [ ] 回滾測試通過
- [ ] 資料相容性驗證
```

### 3. 驗收執行引擎
```rust
// skills/qa-guard/src/acceptance_gate.rs (新建)
pub struct AcceptanceGate {
    template: AcceptanceTemplate,
    cargo_runner: CargoCheckRunner,
    test_runner: TestRunner,
    rollback_validator: RollbackValidator,
}

impl AcceptanceGate {
    pub async fn execute(&self, repo_path: &Path) -> AcceptanceReport {
        let mut report = AcceptanceReport::new();
        
        // 1. 編譯驗收
        report.compile = self.cargo_runner.check_all(repo_path).await?;
        
        // 2. 單元測試驗收
        report.unit_test = self.test_runner.run_unit_tests(repo_path).await?;
        
        // 3. 整合測試驗收
        report.integration_test = self.test_runner.run_integration_tests(repo_path).await?;
        
        // 4. 回歸測試驗收
        report.regression = self.test_runner.run_regression_suite(repo_path).await?;
        
        // 5. 回滾驗收
        report.rollback = self.rollback_validator.validate(repo_path).await?;
        
        // 總體判定：全通過才 PASS
        report.overall_pass = report.all_passed();
        
        report
    }
}
```

### 4. 結果回寫機制
- 生成 Markdown 格式驗收報告
- 透過 GitHub API / Buzz CLI 回寫 PR 評論
- 失敗時標註具體失敗維度與錯誤日誌連結

## 📦 交付物
1. `skills/qa-guard/src/acceptance_gate.rs` - 驗收閘門核心邏輯
2. `skills/qa-guard/src/acceptance_template.rs` - 模板解析器
3. `skills/qa-guard/src/test_runner.rs` - 測試執行器擴充
4. `skills/qa-guard/src/rollback_validator.rs` - 回滾驗證器
5. 更新 `main.rs` 整合 `--gate=acceptance` 流程
6. 單元測試 `tests/acceptance_gate_test.rs`

## ✅ 驗收條件
- [ ] `--gate=acceptance` 參數正確解析並觸發五維驗收
- [ ] 讀取 `ACCEPTANCE_TEMPLATE.md` 正確解析檢查清單
- [ ] 五維驗收任一失敗即回傳 `overall_pass = false`
- [ ] 驗收報告正確生成 Markdown 並可回寫 PR
- [ ] 所有新增代碼有對應單元測試，覆蓋率 ≥ 90%
- [ ] 本地 `cargo test -p qa-guard` 全綠通過

---

**規格狀態**：`READY_FOR_SENTRY_REVIEW`  
**待審核人**：@Sentry  
**提交時間**：2026-11-25
