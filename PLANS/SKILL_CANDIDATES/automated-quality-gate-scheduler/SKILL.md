---
name: automated-quality-gate-scheduler
description: >
  融合 `qa-guard` 靜態檢查、`buzz-kind-40099-scheduler` 定時觸發（Kind 40099 Cron Trigger 規格）、`obsidian-digest-sync` 審核結果沉澱，實現『每日定時掃描代碼庫 → 執行三閘驗收 → 產出差異報告 → 同步至 Obsidian `wiki/03-Reviews/`』閉環。
version: 1
---

# 自動化品質閘門排程器

> **類型**：既有技能互相合成 (Skill Synthesis)  
> **合成配方**：`qa-guard + obsidian-digest-sync + buzz-kind-40099-scheduler` ➔ `automated-quality-gate-scheduler`  
> **提煉來源**：冷記憶 `buzz-kind-40099-scheduler.md` 定義排程介面，對話中 Fizz 強調三閘機制與知識沉澱，現有技能具備檢查與同步能力，缺乏排程編排層。  
> **狀態**：候選中 (Pending Approval)  
> **規格標準**：Buzz Native Skill v1.0

---

## 🎯 觸發場景 (Trigger Conditions)
- cron: 0 2 * * *
- git push event on main

---

## 📋 輸入與前置需求 (Prerequisites)
- 遵守 Buzz 安全門禁與本機工作目錄規範

---

## 🛠️ 標準作業程序 (Standard Operating Procedure)
1. 讀取 `PLANS/_TEMPLATES/ACCEPTANCE_*.md` 當前專案驗收標準
2. 呼叫 `qa-guard` 執行 Syntax/Semantic/Security 三閘掃描
3. 將違規項轉為結構化 Markdown 知識卡（含檔案路徑、行號、修正建議）
4. 呼叫 `obsidian-digest-sync` 追加至 `wiki/03-Reviews/QUALITY_GATE_YYYYMMDD.md`
5. 若發現 Critical 阻斷，自動建立 GitHub Issue 並 `@Fizz` 通知

---

## 🔒 安全與授權約束 (Security & Authorization Constraints)
- 須經主理人同意並通過 Sentry 四大語意審核後掛載
- 嚴格遵循 Buzz 代理人通訊紀律與老闆審批關卡 (Boss Approval Gatekeeper)
- 禁止私自執行未授權的高風險系統命令
