# 投研報告/分析驗收條件模板

> 適用場景：基本面報告、技術面報告、綜合分析報告、風險評估、資產配置建議。

---

## [MODULE]
模組名稱：如：投研/基本面/Nectar, 投研/技術面/Comb, 投研/整合/Royal

---

## [MVP_TARGET]
- 痛點描述：需要為哪個標的/賽道提供決策支撐
- 成功定義：報告結構完整、數據可溯源、結論可執行、風控區間明確

---

## [INPUT_SPEC]
輸入型別與格式範例：
```json
{
  "target": "AAPL / BTC / AI賽道",
  "time_horizon": "短期(1-4週) / 中期(1-3月) / 長期(3月+)",
  "data_sources": ["SEC EDGAR", "FRED", "yfinance", "Blossom"],
  "template_version": "5.4.1 / 5.4.2 / 5.4.3",
  "blind_test": true
}
```

---

## [OUTPUT_SPEC]
輸出型別與格式範例：
```json
{
  "report_path": "/opt/buzz-obsidian/wiki/investments/YYYY-MM-DD_<標的>_報告類型.md",
  "key_metrics": {
    "fair_value_range": "150-180",
    "var_99": "-5.2%",
    "cvar_99": "-8.1%",
    "max_drawdown": "-12%"
  },
  "recommendation": "BUY / HOLD / SELL / ACCUMULATE",
  "confidence": 0.85,
  "risk_flags": ["流動性風險", "政策不確定性"]
}
```

---

## [ACCEPTANCE]
驗收條件與測試用例：

| # | 驗收項目 | 測試步驟 | 預期結果 | 狀態 |
|---|----------|----------|----------|------|
| 1 | 結構合規 | 對照標準範本 (5.4.1/5.4.2/5.4.3) 檢查 | 所有必填章節齊全，格式規範 | ☐ |
| 2 | 數據可溯源 | 逐項核對關鍵數據引用來源 | 每個關鍵數據標註 [來源: URL, 日期] | ☐ |
| 3 | 邏輯自洽 | 交叉驗證假設→推導→結論鏈路 | 無循環論證、無矛盾、因果清晰 | ☐ |
| 4 | 盲測獨立性 | Nectar/Comb 各自獨立產出，無交流 | 兩份報告方法論獨立，結論可比較 | ☐ |
| 5 | 交叉審查 | Royal 識別共識與矛盾點 | 產出綜合建議書與風控區間 | ☐ |
| 6 | 量化風控 | 套用 quant-portfolio-risk-sentinel | 產出 VaR/CVaR/最大回撤，狀態機正常 | ☐ |
| 7 | 可執行性 | 結論轉化為具體進場/停損/倉位 | 給出明確價格區間與時間窗口 | ☐ |
| 8 | 歸檔完整 | Wax 沉澱至 /opt/buzz-obsidian/wiki/investments/ | 索引更新、標籤打標、可檢索 | ☐ |

---

## [REGRESSION]
回歸測試綁定點：

| 測試類型 | 綁定的生產代碼路徑 | 測試指令 | 守護目標 |
|----------|-------------------|----------|----------|
| Template | skills/investment-research/templates/5.4.x.md | diff 對比 | 範本結構不變 |
| Data Pipeline | skills/investment-research/src/data_fetch.rs | cargo test -p investment-research | 數據獲取不中斷 |
| Quant Model | skills/quant-portfolio-risk-sentinel/src/lib.rs | cargo test -p quant-portfolio-risk-sentinel | VaR/CVaR 計算正確 |
| Archive | skills/daily-digest/src/archive.rs | just test | 歸檔流程不丟失 |

---

## [ROLLBACK]
失敗回滾步驟：

1. 偵測觸發：關鍵數據錯誤、邏輯矛盾未被發現、風控模型輸出異常、歸檔缺失
2. 執行指令：
   - 報告：刪除錯誤報告 + 重新生成
   - 數據：清除快取重跑
   - 模型：git revert 量化模型變更
3. 驗證恢復：重新跑完整盲測→交叉審查→歸檔流程
4. 通知機制：@Royal 標記 revision-needed，@Fizz 於投資部通報
