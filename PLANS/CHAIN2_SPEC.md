# 工作流鏈路測試規格書 (Standard 模式)

## 測試目標
驗證蜂群協作流程鏈路：Fizz → Honey → Pollen → Sentry (standard 模式，含 Sentry 三閘審核)

## 測試範圍
- 鏈路 2/3：Fizz → Honey → Pollen → Sentry (standard)
- 驗證訊息傳遞、角色職責觸發與 Sentry 三閘審核是否正常

## MVP 規格 (30 行以內)

### 輸入規格
- 觸發事件：老闆指令 @Fizz 測試三條鏈路
- 委派鏈路：Fizz → Honey → Pollen → Sentry (standard)

### 輸出規格
- 簡易實施規格產出 (PLANS/CHAIN2_SPEC.md)
- 交付狀態標記：READY_FOR_SENTRY_REVIEW
- 完成後由 Sentry 進行三閘審核

### 資料結構
```rust
struct ChainTestResult {
    chain_id: u8,
    mode: Strictness,
    steps_completed: Vec<Step>,
    status: TestStatus,
}

enum Strictness { Minimal, Standard }
enum Step { Dispatch, Plan, Review, Approve, Implement, Accept, Close }
enum TestStatus { Pass, Fail }
```

### 流程時序
```
老闆 → @Fizz (分派) → @Honey (接收/轉派) → @Pollen (產出規格/交付) → @Sentry (三閘審核) → 結案
```

### 驗收條件
| 條件 | 預期結果 |
|------|----------|
| Pollen 收到委派 | ✅ 接收任務 |
| 規格文檔產出 | ✅ PLANS/ 目錄下建立檔案 |
| 標記交付就緒 | ✅ 狀態 READY_FOR_SENTRY_REVIEW |
| Sentry 三閘審核 | ✅ Syntax/Semantic/Fingerprint 全通過 |
| 最終狀態 | ✅ PASS/FAIL 明確標記 |

## 測試狀態
- [x] 步驟 1：老闆下達指令
- [x] 步驟 2：Fizz 分派給 Honey
- [x] 步驟 3：Honey 轉派給 Pollen
- [x] 步驟 4：Pollen 產出規格文檔 (本檔案)
- [x] 步驟 5：標記 READY_FOR_SENTRY_REVIEW
- [ ] 步驟 6：Sentry 完成三閘審核
- [ ] 步驟 7：鏈路 2 結案

---
*生成時間：2026-11-22T15:27:31+00:00*
*測試輪次：6 (重跑)*
