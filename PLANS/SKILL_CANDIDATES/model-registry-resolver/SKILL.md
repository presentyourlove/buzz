---
name: model-registry-resolver
description: >
  提供統一介面解析模型識別碼至可用端點，支援多供應商發現、健康檢查、成本/延遲路由、自動降級與配額感知排程
version: 1
---

# 動態模型註冊表解析器

> **類型**：新流程技能產出 (New Skill)  
> **提煉來源**：Honey2 因靜態配置指向已下架模型導致 404（Phase 73 修補），且對話顯示模型配置錯誤頻發，需從根本解決模型可用性問題  
> **狀態**：候選中 (Pending Approval)  
> **規格標準**：Buzz Native Skill v1.0

---

## 🎯 觸發場景 (Trigger Conditions)
- Agent 啟動時讀取模型配置
- 模型呼叫回傳 404/429/5xx
- 定期健康檢查排程

---

## 📋 輸入與前置需求 (Prerequisites)
- 遵守 Buzz 安全門禁與本機工作目錄規範

---

## 🛠️ 標準作業程序 (Standard Operating Procedure)
1. 掃描已知供應商（OpenRouter, Ollama, LM Studio, Azure, Vertex）可用模型列表
2. 建立模型別名映射表（如 `nemotron-3-ultra` -> `[openrouter/nvidia/nemotron-3-ultra, ollama/nemotron3:latest]`）
3. 實作 `resolve(model_hint, constraints?)` 回傳最佳端點 URL + API Key + 參數覆蓋
4. 內建熔斷器：連續失敗 3 次自動標記端點降級，觸發下一優先級
5. 暴露 `buzz model:doctor` CLI 供人工診斷與手動切換

---

## 🔒 安全與授權約束 (Security & Authorization Constraints)
- 須經主理人同意並通過 Sentry 四大語意審核後掛載
- 嚴格遵循 Buzz 代理人通訊紀律與老闆審批關卡 (Boss Approval Gatekeeper)
- 禁止私自執行未授權的高風險系統命令
