---
name: investment-research
description: "投資部分析技能：封裝 Yahoo Finance (yfinance) 行情財報、技術動能指標、SEC EDGAR 與 FRED 總經查詢工具"
argument-hint: "<ticker> [--period 6mo] [--mode fundamental|technical|full]"
user-invocable: true
disable-model-invocation: true
allowed-tools:
  - read_file
  - write_file
  - shell
model: "inclusionai/ling-3.2-flash:free"
author: "Antigravity"
version: "1.0.0"
tags: [investment, finance, yfinance, sec-edgar, fred, nectar, comb, royal]
---

# Investment Research 投資分析數據擷取技能

> **技能標識**：`investment-research`  
> **使用特工**：[[Nectar]] (基本面) / [[Comb]] (技術動能) / [[Royal]] (整合裁決) / [[Wax]] (歸檔至 `wiki/investments/`)  
> **版本**：v1.0.0

---

## 🎯 一、 啟動時機 (When to Activate)

- [ ] `Nectar` 需要拉取公開公司財務體質（營收、毛利率、自由現金流、PE/PB/市值）與 SEC 10-K/Q 申報連結時。
- [ ] `Comb` 需要拉取股票歷史 K 線、均線（MA20/MA50/MA200）、RSI(14)、ATR(14) 與成交量異動時。
- [ ] `Royal` 進行風險控制複核與報告彙整前核對數據基準時。

> ⚠️ **資安邊界 (Security Boundary)**：
> - **嚴禁**傳送任何帳號密碼、API Token、Nostr 私鑰或個人憑據至外部模型或寫入報告。
> - 僅限讀取公開市場行情、公開財報與公開總經指標。

---

## 📥 二、 CLI 與 Python API 用法

```powershell
# 取得基本面摘要與估值指標 (Nectar)
python "C:\私人\ai agent\buzz\skills\investment-research\market_data_fetcher.py" AAPL --mode fundamental

# 取得技術動能與量價指標 (Comb)
python "C:\私人\ai agent\buzz\skills\investment-research\market_data_fetcher.py" AAPL --mode technical --period 6mo

# 取得完整 JSON 快照 (供進一步計算與 VaR 評估)
python "C:\私人\ai agent\buzz\skills\investment-research\market_data_fetcher.py" NVDA --mode full --json
```

---

## 🚨 三、 防呆紅旗指標

- 🚩 **紅旗 1（無效代碼或注入字串）**：`ticker` 僅允許英數字、點號、連字號與指數前綴 `^`（例如 `AAPL`、`2330.TW`、`0700.HK`、`^GSPC`），違反立即拒絕執行。
- 🚩 **紅旗 2（大檔整讀）**：財報原文不得整本塞入 Context，一律只擷取結構化關鍵比率與重點摘要。
- 🚩 **紅旗 3（產出路徑混淆）**：本技能程式碼只留於 `C:\私人\ai agent\buzz\skills\investment-research\`，最終研報統一由 Wax 存入 `C:\私人\ai agent\buzz-obsidian\wiki\investments\`。
