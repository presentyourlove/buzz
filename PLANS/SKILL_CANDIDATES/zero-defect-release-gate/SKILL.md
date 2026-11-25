---
name: zero-defect-release-gate
description: >
  合成 `qa-guard`、`env-guardian` 與 `system-health-guardian`，在發布新版 `buzz-agent.exe` 或提交代碼前執行環境完整度、UTF-8 無 BOM+LF、`cargo check` 0 warning 與守護進程健康度一站式檢查。
version: 1
---

# 熱部署前環境、編碼與語法全自動三合一門禁合成技能

> **類型**：既有技能互相合成 (Skill Synthesis)  
> **合成配方**：`qa-guard + env-guardian + system-health-guardian` ➔ `zero-defect-release-gate`  
> **提煉來源**：跨技能合成：qa-guard + env-guardian + system-health-guardian  
> **狀態**：候選中 (Pending Approval)  
> **規格標準**：Buzz Native Skill v1.0

---

## 🎯 觸發場景 (Trigger Conditions)
- Pollen 完成代碼開發準備請求 Sentry 驗收時
- 準備執行 `cargo build --release` 與熱替換本地執行檔前

---

## 📋 輸入與前置需求 (Prerequisites)
- 在庫已具備 `qa-guard`、`env-guardian`、`system-health-guardian`

---

## 🛠️ 標準作業程序 (Standard Operating Procedure)
1. 執行 `env-guardian` 確認必要環境變數、工具鏈與本地端口 (3000/8888) 正常
2. 執行 `qa-guard` 檢查 Git Patch UTF-8 無 BOM、LF 換行符與靜態語法完整性
3. 驗證所有目標 crate 之 `cargo check --all-targets` 達到 0 Error / 0 Warning
4. 於部署後調用 `system-health-guardian` 確認所有背景特工重連成功且無孤兒進程

---

## 🔒 安全與授權約束 (Security & Authorization Constraints)
- 任一門禁未通過即阻斷發版，嚴禁帶錯強制覆蓋線上執行檔
- 嚴格遵循 Buzz 代理人通訊紀律與老闆審批關卡 (Boss Approval Gatekeeper)
- 禁止私自執行未授權的高風險系統命令
