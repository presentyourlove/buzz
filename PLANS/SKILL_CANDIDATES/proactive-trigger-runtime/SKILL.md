---
name: proactive-trigger-runtime
description: >
  融合健康守護的 Cron 調度、反重力的後台長駐執行、協作協議的事件匯流排、CLI 的管理介面，封裝成 Phase 1 所需的『全天候主動背景觸發器』完整運行時，支援熱插拔排程、事件回放、熔斷降級。
version: 1
---

# 主動觸發器運行時

> **類型**：既有技能互相合成 (Skill Synthesis)  
> **合成配方**：`system-health-guardian + antigravity + collab-protocol + buzz-cli` ➔ `proactive-trigger-runtime`  
> **提煉來源**：PROACTIVE_TRIGGERS_PLAN.md 明確要求複用 HealthGuardian CronSchedule、實作 event_bus.rs、提供 CLI 管理，現有四技能恰好對應四大支柱，合成可避免重複造輪子並統一錯誤處理。  
> **狀態**：候選中 (Pending Approval)  
> **規格標準**：Buzz Native Skill v1.0

---

## 🎯 觸發場景 (Trigger Conditions)
- 計畫書狀態變更為 Approved
- Daemon 啟動參數含 --enable-proactive-triggers

---

## 📋 輸入與前置需求 (Prerequisites)
- 遵守 Buzz 安全門禁與本機工作目錄規範

---

## 🛠️ 標準作業程序 (Standard Operating Procedure)
1. 於 system-health-guardian 抽離 CronScheduler trait 供複用
2. 於 antigravity 注入 EventBus 客戶端實現背景輪詢
3. 於 collab-protocol 定義 EventEnvelope 序列化標準
4. 於 buzz-cli 新增 trigger:* 子命令集
5. 編寫整合測試：排程觸發 → 事件發布 → 特工喚醒 → 結果回寫

---

## 🔒 安全與授權約束 (Security & Authorization Constraints)
- 須經主理人同意並通過 Sentry 四大語意審核後掛載
- 嚴格遵循 Buzz 代理人通訊紀律與老闆審批關卡 (Boss Approval Gatekeeper)
- 禁止私自執行未授權的高風險系統命令
