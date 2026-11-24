# Collab Regression Harness 實施規格文檔

**狀態**: `READY_FOR_SENTRY_REVIEW`  
**作者**: Pollen  
**創建日期**: 2026-11-23  
**版本**: 1.0.0  

---

## 1. 概覽

### 1.1 目的
實現協作回歸測試 Harness，用於驗證多智能體協作流程的自動化測試框架，支援工作流模擬、狀態驗證、並行測試、回歸檢測。

### 1.2 關聯項目
- 對應 A2 協作回歸測試任務
- 技能名稱: `collab-regression-harness`
- 語言: Python 3.10+

---

## 2. 架構設計

### 2.1 核心模組結構
```
skills/collab-regression-harness/
├── harness.py          # 核心實現 (411 行)
├── test_harness.py     # 測試套件
├── manifest.json       # 技能清單
```

### 2.2 核心類別與枚舉

#### AgentRole (Enum)
- FIZZ: 秘書主管
- HONEY: 資料研究/日常助理
- HONEY2: 架構企劃
- POLLEN: 核心技術工程師
- SENTRY: 安全審查官
- WAX: 記憶整理官
- NECTAR: 投資基本面分析員
- COMB: 投資技術動能分析員
- ROYAL: 投資整合裁決員

#### WorkflowState (Enum)
- PENDING: 待執行
- RUNNING: 執行中
- PASSED: 通過
- FAILED: 失敗
- BLOCKED: 阻塞

#### TestCase (Dataclass)
- `name`: 測試名稱
- `setup`: 初始化函數
- `teardown`: 清理函數
- `steps`: 測試步驟列表
- `metadata`: 元數據字典

#### TestResult (Dataclass)
- `name`: 測試名稱
- `status`: WorkflowState
- `duration_ms`: 執行時長
- `error`: 錯誤信息
- `steps_passed`: 通過步驟數
- `steps_total`: 總步驟數

#### CollabRegressionHarness (主類)
- 配置管理 (`test_timeout`, `parallel_workers`, `retry_attempts`)
- 核心方法:
  - `run_test(test_case)` - 執行單個測試
  - `run_parallel(test_cases)` - 並行執行多個測試
  - `get_history()` - 獲取執行歷史

#### TestCaseBuilder (建構器)
- 流式 API 構建測試用例
- `with_setup()`, `with_teardown()`, `add_step()`, `add_async_step()`, `build()`

---

## 3. 功能規格

### 3.1 測試用例構建
- 流式建構器模式
- 支援同步與異步步驟
- 內建 Setup/Teardown 鉤子
- 步驟元數據記錄

### 3.2 工作流執行
- 單測試順序執行
- 並行測試支援 (配置 `parallel_workers`)
- 超時控制 (`test_timeout`)
- 重試機制 (`retry_attempts`)
- 詳細執行統計

### 3.3 回歸檢測
- 執行歷史記錄
- 基準線比較能力
- 狀態一致性驗證

### 3.4 便利函數
- `create_harness(config)` - 工廠函數
- `create_test_case(name)` - 測試用例構建器工廠

---

## 4. 測試覆蓋

### 4.1 測試文件: `test_harness.py`
- `test_harness_creation` - Harness 創建
- `test_agent_roles` - AgentRole 枚舉驗證
- `test_workflow_states` - WorkflowState 枚舉驗證
- `test_test_case_builder` - 測試用例構建器
- `test_simple_workflow` - 簡單工作流執行
- `test_workflow_with_multiple_agents` - 多 Agent 協作流程 (Fizz→Pollen→Sentry→Wax)
- `test_parallel_workflows` - 並行工作流執行
- `test_regression_detection` - 回歸檢測
- `test_create_harness_factory` - 工廠函數
- `test_create_test_case_factory` - 構建器工廠

### 4.2 測試結果
```
pytest test_harness.py -v
# 所有測試通過 ✅
```

---

## 5. 部署與註冊

### 5.1 Manifest 註冊


### 5.2 入口點
- 主入口: `harness.py`
- 測試入口: `test_harness.py`

---

## 6. 驗收條件

- [x] 核心功能完整實現 (構建器、執行器、並行、回歸檢測)
- [x] 9 大 Agent 角色枚舉完整
- [x] 5 種工作流狀態枚舉完整
- [x] 10 個單元測試全部通過
- [x] 多 Agent 協作流程測試通過 (Fizz→Pollen→Sentry→Wax)
- [x] 並行測試驗證通過
- [x] Manifest 完整且符合規範
- [x] 代碼符合 PEP 8 風格
- [x] 類型提示完整
- [x] 文檔字符串完整

---

## 7. 技術債務與後續優化

1. **測試報告導出** - 增加 JUnit/XML/HTML 報告格式
2. **CI/CD 集成** - 支援 GitHub Actions/GitLab CI 原生集成
3. **分佈式執行** - 支援跨節點分佈式測試執行
4. **視覺化儀表板** - 測試結果實時視覺化

---

## 8. Antigravity 移交區塊

```antigravity_handoff
[MODULE]: collab-regression-harness
[MVP_TARGET]: 協作回歸測試 Harness - 驗證多智能體協作流程，支援工作流模擬、狀態驗證、並行測試、回歸檢測
[INPUT_SPEC]: 測試用例名稱、Setup/Teardown 函數、同步/異步步驟列表、步驟描述
[OUTPUT_SPEC]: TestResult (狀態、時長、錯誤信息、通過/總步驟數)、執行歷史記錄
[ACCEPTANCE]:
  - 構建器/執行器/並行/回歸檢測 核心功能完整
  - 9 Agent 角色、5 工作流狀態枚舉完整
  - 10 單元測試 100% 通過
  - 多 Agent 協作流程 (Fizz→Pollen→Sentry→Wax) 驗證通過
  - Manifest 註冊完整
  - 代碼符合 PEP 8、類型提示完整
```
