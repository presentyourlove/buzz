# 完整實施規格：協作流程完整鏈路驗證（重跑輪次 8）

## 目標
驗證 Fizz → Honey → Pollen → Sentry → Wax 完整協作鏈路，包含 Sentry 三閘審核與 Wax 歸檔沉澱。

## 輸入規格
- 觸發事件：Honey 委派任務（重跑輪次 8）
- 上下文：頻道 general、執行緒根 d1d781b5...
- 參數：測試模式 Strict（需 Sentry 審核 + Wax 歸檔）

## 輸出規格
- 完整實施規格文檔 (Markdown)
- 交付物：`PLANS/CHAIN3_SPEC.md`
- 狀態標記：`READY_FOR_SENTRY_REVIEW`

## 實施步驟
1. 接收委派任務 ✅
2. 產出完整規格文檔 ✅ (本文檔)
3. 標記交付就緒，等待 Sentry 審核
4. Sentry 三閘審核通過 → Wax 歸檔沉澱 → 鏈路完成
5. Sentry 拒絕 → 回滾修改並重新提交

## 驗收條件
- [x] Pollen 正確接收任務
- [x] 完整規格文檔產出至指定位置
- [ ] Sentry 完成三閘審核 (Syntax/Semantic/Fingerprint)
- [ ] Wax 完成歸檔沉澱
- [ ] 最終狀態：PASS/FAIL 明確標記

---

@Sentry 請對上述完整規格進行三閘審核 (Syntax、Semantic、Fingerprint Circuit Breaker)。
