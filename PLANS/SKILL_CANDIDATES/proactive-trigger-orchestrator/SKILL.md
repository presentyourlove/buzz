---
name: proactive-trigger-orchestrator
description: >
  指導特工安全註冊 Cron 排程、EventBus 事件訂閱與優雅關閉流程，避免背景孤兒進程殘留。
version: 1
---

# 主動式事件與 Cron 觸發器編排技能

> **類型**：新流程技能產出 (New Skill)  
> **提煉來源**：Proactive Triggers 實作與 Always-On 筆記提煉 (觸發詞頻: 33)  
> **狀態**：候選中 (Pending Approval)  
> **規格標準**：Buzz Native Skill v1.0

---

## 🎯 觸發場景 (Trigger Conditions)
- 特工需要建立定時巡檢、檔案變更監聽或事件驅動主動通報任務時
- 需要串接 `RunCtx` 的 `EventBus` 與 `Scheduler` 觸發回呼時

---

## 📋 輸入與前置需求 (Prerequisites)
- 核心引擎已實裝 `crates/buzz-agent/src/triggers/` (已通過 19 項測試)
- 任務處理邏輯具備冪等性與取消安全 (CancellationToken)

---

## 🛠️ 標準作業程序 (Standard Operating Procedure)
1. 使用 `preview_cron` / `parse_interval` 驗證排程週期並加入合理 Jitter 抖動
2. 透過 `TriggerRegistry` 註冊觸發器與對應事件類型，設定背壓上限
3. 實作明確的 Shutdown hook 確保關閉時持久化狀態並回收 Tokio 任務

---

## 🔒 安全與授權約束 (Security & Authorization Constraints)
- 嚴禁建立高頻輪詢 (< 30s) 造成 API 429 耗盡
- 所有定時發送給主理人的通知優先遵守 DM 私訊規定
- 嚴格遵循 Buzz 代理人通訊紀律與老闆審批關卡 (Boss Approval Gatekeeper)
- 禁止私自執行未授權的高風險系統命令
