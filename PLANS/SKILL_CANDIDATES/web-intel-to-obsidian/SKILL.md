---
name: web-intel-to-obsidian
description: >
  將 `browser-automation` 的動態網頁渲染抓取與 `obsidian-digest-sync` 的結構化整理合成為單一管線，自動將 GitHub 專案/技術文章轉存為 Obsidian 雙鏈筆記。
version: 1
---

# 網頁情報自動擷取與第二大腦沉澱合成技能

> **類型**：既有技能互相合成 (Skill Synthesis)  
> **合成配方**：`browser-automation + obsidian-digest-sync` ➔ `web-intel-to-obsidian`  
> **提煉來源**：跨技能合成：browser-automation + obsidian-digest-sync（配合 Social-Scraps / inbox 筆記累積）  
> **狀態**：候選中 (Pending Approval)  
> **規格標準**：Buzz Native Skill v1.0

---

## 🎯 觸發場景 (Trigger Conditions)
- 主理人在討論串或 `inbox/` 丟入 URL 並要求閱讀與整理時
- 夜間 GitHub 雷達需要對動態 SPA 頁面進行深度擷取並沉澱進筆記時

---

## 📋 輸入與前置需求 (Prerequisites)
- 已啟用 `browser-automation` 安全網域白名單與 Playwright 環境
- 已啟用 `obsidian-digest-sync` 寫入 `04-Social-Scraps/`

---

## 🛠️ 標準作業程序 (Standard Operating Procedure)
1. 呼叫 `browser-automation` 安全造訪目標網頁並擷取乾淨正文與結構化欄位
2. 使用 Honey2 語義提煉出「核心用途、架構亮點、與 Buzz 的結合點」
3. 呼叫 `obsidian-digest-sync` 自動建立 `YYYY-MM-DD_<主題>.md` 並更新 `INDEX.md` 雙鏈
4. 完成後回傳 Obsidian 筆記連結並於明日進化報告引用

---

## 🔒 安全與授權約束 (Security & Authorization Constraints)
- 嚴格遵守 SSRF 網域與私人 IP 黑名單攔截規範
- 寫入筆記前必須執行金鑰與 PII 脫敏過濾
- 嚴格遵循 Buzz 代理人通訊紀律與老闆審批關卡 (Boss Approval Gatekeeper)
- 禁止私自執行未授權的高風險系統命令
