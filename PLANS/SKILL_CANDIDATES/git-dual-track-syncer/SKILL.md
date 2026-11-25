---
name: git-dual-track-syncer
description: >
  專為 GCP 24/7 環境設計，處理 `buzz.mine` 倉庫的自動同步提交（`sync/auto` 分支）與特工/人工功能提交（`feat/*` `fix/*` 分支）的隔離、路徑正規化（Linux/Windows）、提交訊息規範強制、三向合併預檢與衝突自動標記。
version: 1
---

# Git 雙軌同步器

> **類型**：新流程技能產出 (New Skill)  
> **提煉來源**：Git 異動顯示頻繁 `chore(gcp-sync)` 且近期修正 Windows 硬編碼路徑、整合跨平台同步腳本，顯示現有同步邏輯脆弱且缺乏分支策略。  
> **狀態**：候選中 (Pending Approval)  
> **規格標準**：Buzz Native Skill v1.0

---

## 🎯 觸發場景 (Trigger Conditions)
- file system watch on `.buzz/` `obsidian/`
- manual `buzz sync --push`

---

## 📋 輸入與前置需求 (Prerequisites)
- 遵守 Buzz 安全門禁與本機工作目錄規範

---

## 🛠️ 標準作業程序 (Standard Operating Procedure)
1. 偵測變更集，分類為 Auto-Sync（配置、日誌、快照）或 Feature-Sync（代碼、規格、筆記）
2. 對 Auto-Sync：自動 `git add -A`、產生 Conventional Commit `chore(sync): ...`、推送至 `sync/auto/<date>` 分支
3. 對 Feature-Sync：攔截至暫存區，要求特工填寫 `ACCEPTANCE` 關鍵字段，通過 `qa-guard` 預檢後允許建立 `feat/<slug>` 分支
4. 定時合併 `sync/auto/*` → `main`（Fast-forward only），若衝突則建立 `conflict/<timestamp>` 分支並通知 `@Pollen`
5. 執行 `path-normalize` 掃描全倉庫，發現 `C:\\` 或 `/mnt/c/` 等非標準路徑即阻擋並報錯

---

## 🔒 安全與授權約束 (Security & Authorization Constraints)
- 須經主理人同意並通過 Sentry 四大語意審核後掛載
- 嚴格遵循 Buzz 代理人通訊紀律與老闆審批關卡 (Boss Approval Gatekeeper)
- 禁止私自執行未授權的高風險系統命令
