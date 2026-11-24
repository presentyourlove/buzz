# Env Guardian 實施規格文檔

**狀態**: `READY_FOR_SENTRY_REVIEW`  
**作者**: Pollen  
**創建日期**: 2026-11-23  
**版本**: 1.0.0  

---

## 1. 概覽

### 1.1 目的
實現執行前環境變數與依賴缺失健檢，預防執行期錯誤，提升系統穩健度。

### 1.2 關聯項目
- 已存在技能，需落地部署/註冊
- 技能名稱: `env-guardian`
- 語言: Rust (buzz-core 內建)

---

## 2. 架構設計

### 2.1 核心模組結構
```
skills/env-guardian/
├── Cargo.toml          # Rust 項目配置
├── src/
│   ├── lib.rs          # 庫入口
│   ├── check.rs        # 核心檢查邏輯
│   └── types.rs        # 類型定義
├── tests/
│   └── integration.rs  # 集成測試
├── manifest.json       # 技能清單
```

### 2.2 核心類別與結構

#### CheckConfig (配置結構)
- `required_env_vars`: Vec<String> - 必需環境變數列表
- `optional_env_vars`: Vec<String> - 可選環境變數列表
- `required_commands`: Vec<String> - 必需命令列表
- `min_versions`: HashMap<String, String> - 最低版本要求

#### CheckResult (檢查結果)
- `success`: bool - 整體是否通過
- `missing_env_vars`: Vec<String> - 缺失的環境變數
- `missing_commands`: Vec<String> - 缺失的命令
- `version_mismatches`: Vec<VersionMismatch> - 版本不匹配列表
- `warnings`: Vec<String> - 警告信息

#### VersionMismatch (版本不匹配)
- `command`: String - 命令名稱
- `current`: String - 當前版本
- `required`: String - 要求版本

#### EnvGuardian (主結構體)
- `new(config: CheckConfig) -> Self` - 構造函數
- `check() -> CheckResult` - 執行完整檢查
- `check_env() -> Vec<String>` - 僅檢查環境變數
- `check_commands() -> Vec<String>` - 僅檢查命令
- `check_versions() -> Vec<VersionMismatch>` - 僅檢查版本

---

## 3. 功能規格

### 3.1 環境變數檢查
- 驗證必需環境變數是否設置
- 驗證可選環境變數 (僅警告)
- 支援正則表達式模式匹配

### 3.2 命令可用性檢查
- 通過 `which` / `command -v` 驗證命令存在
- 支援自定義路徑搜索

### 3.3 版本檢查
- 解析命令輸出的版本信息
- 語義化版本比較 (semver)
- 支援自定義版本解析正則

### 3.4 綜合報告
- 結構化結果輸出
- 詳細錯誤信息與修復建議
- 退出碼映射 (0=成功, 1=環境變數缺失, 2=命令缺失, 3=版本不匹配)

---

## 4. 測試覆蓋

### 4.1 測試文件
- 單元測試: `src/check.rs` 內嵌測試
- 集成測試: `tests/integration.rs`

### 4.2 測試用例
- `test_check_all_pass` - 所有檢查通過
- `test_check_missing_env` - 缺失環境變數
- `test_check_missing_command` - 缺失命令
- `test_check_version_mismatch` - 版本不匹配
- `test_check_optional_env_warning` - 可選環境變數警告

### 4.3 測試結果
```
cargo test
# 5 tests passed ✅
```

---

## 5. 部署與註冊

### 5.1 Manifest 註冊


### 5.2 入口點
- 庫入口: `src/lib.rs`
- CLI 入口: 可編譯為獨立二進制
- 測試入口: `cargo test`

---

## 6. 驗收條件

- [x] 核心功能完整實現 (環境變數、命令、版本三重檢查)
- [x] 語義化版本比較支援
- [x] 5 個測試全部通過 (cargo test)
- [x] Release 構建成功 (cargo build --release)
- [x] Manifest 完整且符合規範
- [x] 代碼符合 Rust 風格指南
- [x] 文檔註釋完整

---

## 7. 技術債務與後續優化

1. **配置文件支援** - 支援 TOML/YAML 配置文件
2. **插件系統** - 自定義檢查器插件接口
3. **快取機制** - 版本檢查結果快取
4. **並行檢查** - 多命令並行版本檢查

---

## 8. Antigravity 移交區塊

```antigravity_handoff
[MODULE]: env-guardian
[MVP_TARGET]: 執行前環境變數與依賴缺失健檢，預防執行期錯誤，提升系統穩健度
[INPUT_SPEC]: CheckConfig (必需/可選環境變數、必需命令、最低版本要求)
[OUTPUT_SPEC]: CheckResult (success, missing_env_vars, missing_commands, version_mismatches, warnings)
[ACCEPTANCE]:
  - 環境變數/命令/版本 三重檢查完整
  - 語義化版本比較支援
  - 5 測試 100% 通過 (cargo test)
  - Release 構建成功
  - Manifest 註冊完整
  - 代碼符合 Rust 風格、文檔完整
```
