---
name: system-health-guardian
description: >
  自動化執行 CLI 狀態診斷、環境變數檢驗與常駐守護重啟標準作業流程。
version: 1
---

# Buzz 系統健康監控與熔斷自癒技能

> **類型**：新流程技能產出 (New Skill)  
> **提煉來源**：系統維運歷史提煉 (詞頻: 12)  
> **狀態**：候選中 (Pending Approval)  
> **規格標準**：Buzz Native Skill v1.0

---

## 🎯 觸發場景 (Trigger Conditions)
- 日常進化流程啟動前之例行體檢或守護行程異常時

---

## 📋 輸入與前置需求 (Prerequisites)
- 具備 Python 3 與 Node.js 執行環境

---

## 🛠️ 標準作業程序 (Standard Operating Procedure)
1. 檢查常駐進程與端口健康度
2. 排查錯誤日誌並上報異常摘要

---

## 🔒 安全與授權約束 (Security & Authorization Constraints)
- 遇不可逆崩潰必須立即停止 (STOP)
- 嚴格遵循 Buzz 代理人通訊紀律與老闆審批關卡 (Boss Approval Gatekeeper)
- 禁止私自執行未授權的高風險系統命令
