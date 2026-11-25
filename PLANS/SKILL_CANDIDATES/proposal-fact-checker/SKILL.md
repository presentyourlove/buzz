---
name: proposal-fact-checker
description: >
  專責讀取提案/計畫/規格檔案，提取結構化表格與核取方塊狀態，輸出純事實 JSON 供特工引用，杜絕憑記憶回覆
version: 1
---

# 提案事實核對員

> **類型**：新流程技能產出 (New Skill)  
> **提煉來源**：主理人明確要求 Honey 先核對檔案再回覆，Fizz 承諾建立「先派 Honey 讀檔核對」流程  
> **狀態**：候選中 (Pending Approval)  
> **規格標準**：Buzz Native Skill v1.0

---

## 🎯 觸發場景 (Trigger Conditions)
- @Honey check <file>
- 偵測到用戶查詢含 proposal/plan/status/config 關鍵字

---

## 📋 輸入與前置需求 (Prerequisites)
- 遵守 Buzz 安全門禁與本機工作目錄規範

---

## 🛠️ 標準作業程序 (Standard Operating Procedure)
1. 解析觸發指令中的目標檔案路徑
2. 呼叫 `read_file` 讀取完整內容
3. 以 Markdown 表格/核取方塊解析器提取關鍵欄位
4. 輸出 `{ items: [{id, title, category, assignee, status, evidence_line}] }` 純事實 JSON

---

## 🔒 安全與授權約束 (Security & Authorization Constraints)
- 須經主理人同意並通過 Sentry 四大語意審核後掛載
- 嚴格遵循 Buzz 代理人通訊紀律與老闆審批關卡 (Boss Approval Gatekeeper)
- 禁止私自執行未授權的高風險系統命令
