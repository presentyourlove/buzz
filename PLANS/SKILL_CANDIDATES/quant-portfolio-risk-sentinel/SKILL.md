---
name: quant-portfolio-risk-sentinel
description: >
  合成 `alpha-research`、`trend-following` 與 `var-models` 三大量化技能，對關注標的執行趨勢突破訊號分析與尾部風險 (VaR/CVaR) 定時健檢。
version: 1
---

# 量化持倉趨勢與 VaR 風險自動化巡檢合成技能

> **類型**：既有技能互相合成 (Skill Synthesis)  
> **合成配方**：`alpha-research + trend-following + var-models` ➔ `quant-portfolio-risk-sentinel`  
> **提煉來源**：跨技能合成：alpha-research + trend-following + var-models  
> **狀態**：候選中 (Pending Approval)  
> **規格標準**：Buzz Native Skill v1.0

---

## 🎯 觸發場景 (Trigger Conditions)
- 主理人詢問持有標的（如港股/ETF 組合）趨勢動量與風險回撤評估時
- 透過 Proactive Triggers 進行每週投資組合風險覆盤時

---

## 📋 輸入與前置需求 (Prerequisites)
- 在庫已具備 `alpha-research`、`trend-following` 與 `var-models`
- 具備公開市場歷史價格數據存取管道

---

## 🛠️ 標準作業程序 (Standard Operating Procedure)
1. 以 `trend-following` 計算關注標的多週期動量趨勢與 ATR 波動率水位
2. 以 `alpha-research` 檢驗 Alpha 因子衰減與多信號強弱對比
3. 呼叫 `var-models` 計算 95%/99% 信賴水準下的 VaR 與壓力情境虧損
4. 輸出結構化風險儀表板報告並透過 DM 私訊推播給主理人

---

## 🔒 安全與授權約束 (Security & Authorization Constraints)
- 僅供輔助決策參考，嚴禁自動執行任何真實下單或資金異動指令
- 明確揭露數據來源與計算假設
- 嚴格遵循 Buzz 代理人通訊紀律與老闆審批關卡 (Boss Approval Gatekeeper)
- 禁止私自執行未授權的高風險系統命令
