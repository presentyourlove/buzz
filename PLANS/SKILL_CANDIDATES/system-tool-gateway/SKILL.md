---
name: system-tool-gateway
description: >
  融合 Antigravity 底層維運權限、Buzz CLI 指令分發、Env Guardian 環境隔離，產出統一的 dev-mcp/shell 掛載介面與 RBAC 權限矩陣，讓 Buzz 依需求動態獲取 Antigravity 級工具鏈
version: 1
---

# 系統工具閘道器

> **類型**：既有技能互相合成 (Skill Synthesis)  
> **合成配方**：`antigravity + buzz-cli + env-guardian` ➔ `system-tool-gateway`  
> **提煉來源**：主理人確認核心缺口在工具與權限；Honey 分析需解鎖 dev-mcp、shell、完整工作目錄；現有三技能分別掌握權限核心、CLI 入口、環境防護，合成可即時交付 buzz-acp 核心模組  
> **狀態**：候選中 (Pending Approval)  
> **規格標準**：Buzz Native Skill v1.0

---

## 🎯 觸發場景 (Trigger Conditions)
- 主理人下達需系統級操作指令
- Triple Gate 驗證通過需執行部署/重構
- 特工申請臨時提權經審批

---

## 📋 輸入與前置需求 (Prerequisites)
- 遵守 Buzz 安全門禁與本機工作目錄規範

---

## 🛠️ 標準作業程序 (Standard Operating Procedure)
1. 定義 ToolManifest Schema（工具名、權限等級、沙箱路徑、審批鏈）
2. 實作 `ToolGateway` Rust 模組掛載 dev-mcp/shell 並攔截未授權調用
3. 整合 `env-guardian` 產生隔離工作目錄快照與回滾點
4. 暴露 `buzz tool grant/revoke/list` CLI 供主理人/審批鏈操作
5. 編寫契約測試驗證權限矩陣與審計日誌完整性

---

## 🔒 安全與授權約束 (Security & Authorization Constraints)
- 須經主理人同意並通過 Sentry 四大語意審核後掛載
- 嚴格遵循 Buzz 代理人通訊紀律與老闆審批關卡 (Boss Approval Gatekeeper)
- 禁止私自執行未授權的高風險系統命令
