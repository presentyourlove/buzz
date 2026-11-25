---
name: obsidian-digest-sync
description: >
  自動化對話摘要提取、標籤分類與 Obsidian 第二大腦雙向知識庫同步流程。
version: 1
---

# Obsidian 對話摘要與第二大腦同步技能

> **類型**：新流程技能產出 (New Skill)  
> **提煉來源**：對話紀錄與知識庫摘要高頻提煉 (詞頻: 69)  
> **狀態**：候選中 (Pending Approval)  
> **規格標準**：Buzz Native Skill v1.0

---

## 🎯 觸發場景 (Trigger Conditions)
- 日常對話結束或定時收割時需要沉澱知識
- 使用者指示將重大決策或技術架構整理至 Obsidian

---

## 📋 輸入與前置需求 (Prerequisites)
- 本機已啟動 sync_obsidian/main.mjs 背景同步守護程式
- 知識庫目錄 `C:\私人\ai agent\buzz-obsidian` 具備讀寫權限

---

## 🛠️ 標準作業程序 (Standard Operating Procedure)
1. 檢查今日對話紀錄並過濾純機器狀態報告雜訊
2. 依據時間戳與主題產出結構化摘要並更新 INDEX.md 索引表
3. 執行機敏詞脫敏過濾並向頻道回報沉澱筆記路徑

---

## 🔒 安全與授權約束 (Security & Authorization Constraints)
- 不得覆蓋已存在之歷史封存筆記
- 禁止將私鑰寫入公開筆記
- 嚴格遵循 Buzz 代理人通訊紀律與老闆審批關卡 (Boss Approval Gatekeeper)
- 禁止私自執行未授權的高風險系統命令
