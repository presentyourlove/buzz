---
name: collab-regression-harness
description: >
  融合協作協定定義、品質閘守護、系統健康監控，將人工觸發的三條鏈路測試轉為可編程、可 CI、可觀測的自動化測試管線
version: 1
---

# 協作流程自動化回歸測試套件

> **類型**：既有技能互相合成 (Skill Synthesis)  
> **合成配方**：`collab-protocol + qa-guard + system-health-guardian` ➔ `collab-regression-harness`  
> **提煉來源**：近期 4 輪重跑同樣三條鏈路（Minimal/Standard/Full），完全依賴 Fizz/Honey 手動串聯，極度低效且易漏測  
> **狀態**：候選中 (Pending Approval)  
> **規格標準**：Buzz Native Skill v1.0

---

## 🎯 觸發場景 (Trigger Conditions)
- buzz test:collab 指令
- PR 標籤 collaboration-change
- 每日排程 03:00

---

## 📋 輸入與前置需求 (Prerequisites)
- 遵守 Buzz 安全門禁與本機工作目錄規範

---

## 🛠️ 標準作業程序 (Standard Operating Procedure)
1. 讀取 `collab-protocol` 定義的鏈路拓撲與驗收規則
2. 啟動臨時 Agent 實例執行鏈路（隔離進程，避免污染主線程）
3. 攔截所有頻道訊息、工具呼叫、檔案寫入作為斷言依據
4. 調用 `qa-guard` 執行 Sentry 三閘審核模擬
5. 彙總結果生成 JUnit XML + Markdown 報告至 `PLANS/COLLAB_REGRESSION_<timestamp>.md`
6. 失敗時自動建立 GitHub Issue 並 @Honey2 分析

---

## 🔒 安全與授權約束 (Security & Authorization Constraints)
- 須經主理人同意並通過 Sentry 四大語意審核後掛載
- 嚴格遵循 Buzz 代理人通訊紀律與老闆審批關卡 (Boss Approval Gatekeeper)
- 禁止私自執行未授權的高風險系統命令
