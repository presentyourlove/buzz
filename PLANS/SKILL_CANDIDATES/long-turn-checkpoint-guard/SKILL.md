---
name: long-turn-checkpoint-guard
description: >
  防止特工在單一大型任務中連續運行超過 `buzz-acp` 的 7200 秒硬性天花板，透過階段性檢查點強制階段結案與無縫接關。
version: 1
---

# 長程開發任務斷點存檔與分段結案護欄技能

> **類型**：新流程技能產出 (New Skill)  
> **提煉來源**：由夜間 600 輪 / 7200s 超時復盤與長程日誌提煉 (觸發詞頻: 5)  
> **狀態**：候選中 (Pending Approval)  
> **規格標準**：Buzz Native Skill v1.0

---

## 🎯 觸發場景 (Trigger Conditions)
- 任務預估超過 80 輪工具調用或涵蓋跨模組重構 + 整合測試時
- 任務已連續執行超過 50 分鐘時自動切分為子里程碑

---

## 📋 輸入與前置需求 (Prerequisites)
- 專案具備 `git status` 與增量編譯驗證能力
- 對話串支援接力回覆機制

---

## 🛠️ 標準作業程序 (Standard Operating Procedure)
1. 開工前將巨型工單拆分為獨立可驗收的里程碑 (Milestone 1/2/3)
2. 每完成一個可編譯模組並通過單元測試，立即落盤存檔並提交階段報告
3. 於單回合耗時達 60 分鐘前主動結束本回合，建議主理人發起下一接續回合避開 7200s 強制切斷

---

## 🔒 安全與授權約束 (Security & Authorization Constraints)
- 斷點交接時必須在討論串留下可複製的接關上下文與測試結果
- 確保磁碟上絕不留下一半未閉合語法錯誤的中間狀態
- 嚴格遵循 Buzz 代理人通訊紀律與老闆審批關卡 (Boss Approval Gatekeeper)
- 禁止私自執行未授權的高風險系統命令
