---
name: unified-observability-gateway
description: >
  將健康指標、通訊品質、發布閘道決策三大事件流聚合為單一遙測主題，提供主理人單一儀表板即時掌握系統整體健康度
version: 1
---

# 統一觀測閘道

> **類型**：既有技能互相合成 (Skill Synthesis)  
> **合成配方**：`system-health-guardian + comm-quality-guard + zero-defect-release-gate` ➔ `unified-observability-gateway`  
> **提煉來源**：對話與技能庫顯示三項能力分散於不同技能，缺乏中央匯總導致異常發現延遲  
> **狀態**：候選中 (Pending Approval)  
> **規格標準**：Buzz Native Skill v1.0

---

## 🎯 觸發場景 (Trigger Conditions)
- health-metric-emitted
- comm-quality-alert
- release-gate-decision

---

## 📋 輸入與前置需求 (Prerequisites)
- 遵守 Buzz 安全門禁與本機工作目錄規範

---

## 🛠️ 標準作業程序 (Standard Operating Procedure)
1. 訂閱三大技能發出的事件總線
2. 正規化為統一 `ObservabilityEvent` 結構
3. 推送至 `buzz-acp` telemetry 主題
4. 提供 `GET /observability/snapshot` 唯讀 API 供儀表板輪詢

---

## 🔒 安全與授權約束 (Security & Authorization Constraints)
- 須經主理人同意並通過 Sentry 四大語意審核後掛載
- 嚴格遵循 Buzz 代理人通訊紀律與老闆審批關卡 (Boss Approval Gatekeeper)
- 禁止私自執行未授權的高風險系統命令
