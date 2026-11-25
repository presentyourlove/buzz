---
name: quant-signal-bridge
description: >
  將 Walk-Forward Optimization、蒙地卡羅模擬、VaR 模型與風險控制模組串聯，自動從 `alpha-research` 產出的策略草案生成可回測、可部署的訊號規格，並由 `risk` 技能即時校驗倉位上限與最大回撤閾值。
version: 1
---

# 量化訊號橋接器

> **類型**：既有技能互相合成 (Skill Synthesis)  
> **合成配方**：`quant-methods + strategies + var-models + risk + alpha-research` ➔ `quant-signal-bridge`  
> **提煉來源**：核心記憶 Quantitative_Trading_Walk_Forward_Optimization_Methodology.md 記錄了 WFO + Monte Carlo 方法論；冷記憶 INDEX.md 顯示量化交易主題地圖生效中；已安裝技能庫包含完整量化棧卻缺乏端到端串聯技能。  
> **狀態**：候選中 (Pending Approval)  
> **規格標準**：Buzz Native Skill v1.0

---

## 🎯 觸發場景 (Trigger Conditions)
- alpha-research 產出新策略草案
- 每日盤前觸發 proactive-trigger-runtime 排程

---

## 📋 輸入與前置需求 (Prerequisites)
- 遵守 Buzz 安全門禁與本機工作目錄規範

---

## 🛠️ 標準作業程序 (Standard Operating Procedure)
1. 讀取 alpha-research 輸出的策略參數空間
2. 呼叫 quant-methods 執行 Walk-Forward 分割與蒙地卡羅路徑模擬
3. 引用 var-models 計算 99% VaR 與預期尾部損失
4. 經 risk 技能檢核倉位規模與相關性限制
5. 輸出標準化 JSON 訊號供 strategies 技能執行下單

---

## 🔒 安全與授權約束 (Security & Authorization Constraints)
- 須經主理人同意並通過 Sentry 四大語意審核後掛載
- 嚴格遵循 Buzz 代理人通訊紀律與老闆審批關卡 (Boss Approval Gatekeeper)
- 禁止私自執行未授權的高風險系統命令
