---
name: comm-quality-guard
description: >
  預飛行檢查特工訊息：標點/斷字修正、Tag 白名單強制比對、技術斷言交叉驗證（需引用代碼路徑或記憶連結）、輸出模板強制結構化，從源頭杜絕幻覺與格式錯誤
version: 1
---

# 通訊品質衛士

> **類型**：新流程技能產出 (New Skill)  
> **提煉來源**：主理人公開痛罵特工「亂講嘢、亂tag、食字」；Fizz 承諾修正但缺乏自動化防線；現有技能庫無通訊品質管控技能，需新建作為所有特工的共享前置處理器  
> **狀態**：候選中 (Pending Approval)  
> **規格標準**：Buzz Native Skill v1.0

---

## 🎯 觸發場景 (Trigger Conditions)
- 特工準備發送訊息至主理人頻道
- 工程頻道出現 @提及
- 訊息長度超過 200 字或包含技術斷言關鍵詞

---

## 📋 輸入與前置需求 (Prerequisites)
- 遵守 Buzz 安全門禁與本機工作目錄規範

---

## 🛠️ 標準作業程序 (Standard Operating Procedure)
1. 建立 Tag 白名單註冊表（含角色、專案、緊急度標籤）
2. 接入繁體中文斷詞/標點修正模型（輕量級 on-device）
3. 實作 Claim-Verifier：技術斷言必須附帶 `file.rs:123` 或 `[[WikiLink]]` 來源
4. 定義輸出模板：[狀態] [動作] [證據] [風險] [下一步]
5. 編寫單元測試覆蓋誤觸 Tag、脫字、無來源斷言、非模板格式四大類違規

---

## 🔒 安全與授權約束 (Security & Authorization Constraints)
- 須經主理人同意並通過 Sentry 四大語意審核後掛載
- 嚴格遵循 Buzz 代理人通訊紀律與老闆審批關卡 (Boss Approval Gatekeeper)
- 禁止私自執行未授權的高風險系統命令
