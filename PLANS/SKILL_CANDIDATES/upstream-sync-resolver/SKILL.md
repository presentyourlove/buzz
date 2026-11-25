---
name: upstream-sync-resolver
description: >
  標準化官方 `upstream/main` 追蹤、本地 `main` 快進更新與 `feature/custom-local-core` 無損合流檢查流程。
version: 1
---

# Buzz 官方雙軌無損同步與版本升級技能

> **類型**：新流程技能產出 (New Skill)  
> **提煉來源**：雙軌版控無損合流歷程提煉 (詞頻: 2)  
> **狀態**：候選中 (Pending Approval)  
> **規格標準**：Buzz Native Skill v1.0

---

## 🎯 觸發場景 (Trigger Conditions)
- 官方發布新版本提交需要同步合流時

---

## 📋 輸入與前置需求 (Prerequisites)
- Git 工作區乾淨
- 已設定 `upstream` 遠端追蹤

---

## 🛠️ 標準作業程序 (Standard Operating Procedure)
1. 執行 `git fetch upstream` 並檢視與本地修改檔案是否重疊
2. 將本地與 origin 的 `main` 快進至 `upstream/main`
3. 切回 `feature/custom-local-core` 執行無損 merge/rebase 並跑編譯測試

---

## 🔒 安全與授權約束 (Security & Authorization Constraints)
- 嚴禁使用 `git push --force`
- 嚴禁改動凍結檢查點 Tag
- 嚴格遵循 Buzz 代理人通訊紀律與老闆審批關卡 (Boss Approval Gatekeeper)
- 禁止私自執行未授權的高風險系統命令
