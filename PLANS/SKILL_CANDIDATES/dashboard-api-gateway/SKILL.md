---
name: dashboard-api-gateway
description: >
  為獨立本地 Web 儀表板 提供統一 REST + WebSocket 介面，聚合 `buzz-cron` 任務狀態、`system-health-guardian` 健康指標、`proactive-trigger-orchestrator` 觸發歷史、Git 同步狀態，支援組織圖視覺化所需的特工拓撲資料流。
version: 1
---

# 本地儀表板 API 閘道

> **類型**：新流程技能產出 (New Skill)  
> **提煉來源**：對話記錄 Fizz 分工矩陣明確要求 Buzz 負責 API 資料串接；冷記憶 MULTI_AGENT_ENHANCEMENT_IMPLEMENTATION_PLAN.md 規劃 Port 8765 零侵入架構；現有技能庫無專門對外 API 閘道技能。  
> **狀態**：候選中 (Pending Approval)  
> **規格標準**：Buzz Native Skill v1.0

---

## 🎯 觸發場景 (Trigger Conditions)
- buzz-cli 啟動時自動掛載
- Web 儀表板 前端發起 /api/agents/topology 請求

---

## 📋 輸入與前置需求 (Prerequisites)
- 遵守 Buzz 安全門禁與本機工作目錄規範

---

## 🛠️ 標準作業程序 (Standard Operating Procedure)
1. 實作 Axum 架構的 HTTP 伺服器綁定 127.0.0.1:8765
2. 定義 OpenAPI 3.1 規格並自動生成 TypeScript Client
3. 整合 `buzz-acp` 訂閱特工狀態變更事件推送至 WebSocket
4. 實作 JWT 本地簽發與驗證（單機模式免登入）
5. 編寫契約測試確保 Antigravity 前端對接零破壞性變更

---

## 🔒 安全與授權約束 (Security & Authorization Constraints)
- 須經主理人同意並通過 Sentry 四大語意審核後掛載
- 嚴格遵循 Buzz 代理人通訊紀律與老闆審批關卡 (Boss Approval Gatekeeper)
- 禁止私自執行未授權的高風險系統命令
