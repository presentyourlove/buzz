---
name: chaos-failure-matrix
description: >
  輸入架構規格（Markdown/Mermaid），自動推演 9 大類失效模式、關鍵路徑、RTO/RPO 目標，產出符合 Sentry 審核標準的「第 8 節 強制失效模式推演」文檔區塊，並內建混沌注入腳本模板（網路分區、記憶體耗盡、併發耗盡）。
version: 1
---

# 混沌失效矩陣生成器

> **類型**：既有技能互相合成 (Skill Synthesis)  
> **合成配方**：`qa-guard + risk` ➔ `chaos-failure-matrix`  
> **提煉來源**：Sentry 強制要求補件失效模式推演且通過後才准動工，現行流程高度依賴 Honey2 人工腦力推演，耗時且易漏項；qa-guard 提供審核框架，risk 提供金融級風險建模邏輯，合成可實現『規格即測試案例』左移。  
> **狀態**：候選中 (Pending Approval)  
> **規格標準**：Buzz Native Skill v1.0

---

## 🎯 觸發場景 (Trigger Conditions)
- buzz-cli plan submit 偵測缺失 failure-mode 區塊
- 手動執行 buzz-cli chaos gen-matrix --plan-path=xxx.md

---

## 📋 輸入與前置需求 (Prerequisites)
- 遵守 Buzz 安全門禁與本機工作目錄規範

---

## 🛠️ 標準作業程序 (Standard Operating Procedure)
1. 解析計畫書 Mermaid 架構圖提取元件與依賴邊
2. 套用預設 9 大失效類別模板逐元件推演
3. 引入 risk 技能的 Monte Carlo 引擎估算 RTO/RPO 分佈
4. 輸出標準化 Markdown 區塊 + Python 混沌注入腳本骨架
5. 整合進 qa-guard pre-commit hook 強制生成

---

## 🔒 安全與授權約束 (Security & Authorization Constraints)
- 須經主理人同意並通過 Sentry 四大語意審核後掛載
- 嚴格遵循 Buzz 代理人通訊紀律與老闆審批關卡 (Boss Approval Gatekeeper)
- 禁止私自執行未授權的高風險系統命令
