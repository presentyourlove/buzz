#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Buzz 投資部市場數據與財務指標擷取工具 (Market Data Fetcher)

提供 Nectar (基本面)、Comb (技術動能) 與 Royal (決策風控) 標準化之公開數據介面：
1. Yahoo Finance (yfinance)：即時報價、歷史 K 線、技術指標 (SMA/EMA/RSI/MACD/ATR)、基本面財務摘要
2. SEC EDGAR：自動組裝並查詢公司申報索引端點 (完全免費公開資料)
3. FRED：總體經濟指標觀察 URL 與基準資料介面

嚴格遵守資安規範：不處理任何機敏憑據，僅存取公開金融市場數據。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional, Sequence

TICKER_PATTERN = re.compile(r"^[A-Za-z0-9\.\-\^=]{1,20}$")
DEFAULT_PERIOD = "6mo"
SEC_SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik}.json"
SEC_TICKER_MAP_URL = "https://www.sec.gov/files/company_tickers.json"
FRED_CSV_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={series_id}"
DEFAULT_USER_AGENT = "BuzzInvestmentResearch/1.0 (research@local.buzz)"


def validate_ticker(ticker: str) -> str:
    """校驗並正規化股票/資產標的代碼，防範字元注入。"""
    cleaned = ticker.strip().upper()
    if not cleaned or not TICKER_PATTERN.match(cleaned):
        raise ValueError(f"無效或不安全的標的代碼: {ticker!r}")
    return cleaned


def validate_fred_series_id(series_id: str) -> str:
    """校驗 FRED 總經數列代碼（僅允許英數字與底線）。"""
    cleaned = series_id.strip().upper()
    if not cleaned or not re.match(r"^[A-Z0-9_]{1,32}$", cleaned):
        raise ValueError(f"無效的 FRED 指標代碼: {series_id!r}")
    return cleaned


def _mean(values: Sequence[float]) -> Optional[float]:
    if not values:
        return None
    return sum(values) / len(values)


def compute_sma(closes: Sequence[float], window: int) -> Optional[float]:
    """計算指定期數之簡單移動平均 (SMA)。"""
    if window <= 0 or len(closes) < window:
        return None
    return sum(closes[-window:]) / window


def compute_ema_series(closes: Sequence[float], span: int) -> List[float]:
    """計算指數移動平均 (EMA) 序列。"""
    if span <= 0 or not closes:
        return []
    alpha = 2.0 / (span + 1.0)
    series = [float(closes[0])]
    for price in closes[1:]:
        series.append(alpha * float(price) + (1.0 - alpha) * series[-1])
    return series


def compute_rsi(closes: Sequence[float], period: int = 14) -> Optional[float]:
    """計算 Wilder RSI 相對強弱指標 (0~100)。"""
    if period <= 0 or len(closes) <= period:
        return None
    gains: List[float] = []
    losses: List[float] = []
    for idx in range(1, len(closes)):
        delta = float(closes[idx]) - float(closes[idx - 1])
        gains.append(max(delta, 0.0))
        losses.append(max(-delta, 0.0))

    avg_gain = sum(gains[:period]) / period
    avg_loss = sum(losses[:period]) / period
    for idx in range(period, len(gains)):
        avg_gain = (avg_gain * (period - 1) + gains[idx]) / period
        avg_loss = (avg_loss * (period - 1) + losses[idx]) / period

    if avg_loss == 0.0:
        return 100.0 if avg_gain > 0.0 else 50.0
    rs = avg_gain / avg_loss
    return round(100.0 - (100.0 / (1.0 + rs)), 2)


def compute_macd(closes: Sequence[float]) -> Optional[Dict[str, float]]:
    """計算標準 MACD (12, 26, 9) 最新數值。"""
    if len(closes) < 35:
        return None
    ema12 = compute_ema_series(closes, 12)
    ema26 = compute_ema_series(closes, 26)
    dif_series = [a - b for a, b in zip(ema12, ema26)]
    dea_series = compute_ema_series(dif_series, 9)
    macd_hist = (dif_series[-1] - dea_series[-1]) * 2.0
    return {
        "dif": round(dif_series[-1], 4),
        "dea": round(dea_series[-1], 4),
        "histogram": round(macd_hist, 4),
    }


def compute_atr(
    highs: Sequence[float],
    lows: Sequence[float],
    closes: Sequence[float],
    period: int = 14,
) -> Optional[float]:
    """計算平均真實波幅 (ATR)。"""
    if period <= 0 or len(closes) <= period or not (len(highs) == len(lows) == len(closes)):
        return None
    true_ranges: List[float] = []
    for idx in range(1, len(closes)):
        h = float(highs[idx])
        l = float(lows[idx])
        prev_c = float(closes[idx - 1])
        tr = max(h - l, abs(h - prev_c), abs(l - prev_c))
        true_ranges.append(tr)
    if len(true_ranges) < period:
        return None
    atr = sum(true_ranges[:period]) / period
    for tr in true_ranges[period:]:
        atr = (atr * (period - 1) + tr) / period
    return round(atr, 4)


def build_technical_snapshot(
    ticker: str,
    opens: Sequence[float],
    highs: Sequence[float],
    lows: Sequence[float],
    closes: Sequence[float],
    volumes: Sequence[float],
    dates: Optional[Sequence[str]] = None,
) -> Dict[str, Any]:
    """依據歷史 OHLCV 數列組裝技術面結構化快照（供 Comb 分析使用）。"""
    safe_ticker = validate_ticker(ticker)
    if not closes:
        raise ValueError(f"標的 {safe_ticker} 缺少收盤價歷史資料")

    latest_close = float(closes[-1])
    prev_close = float(closes[-2]) if len(closes) >= 2 else latest_close
    pct_change_1d = ((latest_close - prev_close) / prev_close * 100.0) if prev_close else 0.0

    sma20 = compute_sma(closes, 20)
    sma50 = compute_sma(closes, 50)
    sma200 = compute_sma(closes, 200)
    rsi14 = compute_rsi(closes, 14)
    macd = compute_macd(closes)
    atr14 = compute_atr(highs, lows, closes, 14)

    avg_vol_20 = _mean([float(v) for v in volumes[-20:]]) if volumes else None
    latest_vol = float(volumes[-1]) if volumes else None
    vol_ratio = (
        round(latest_vol / avg_vol_20, 2)
        if (latest_vol is not None and avg_vol_20 and avg_vol_20 > 0)
        else None
    )

    trend = "資料不足無法判定"
    if sma20 is not None and sma50 is not None:
        if latest_close > sma20 > sma50:
            trend = "多頭排列偏強"
        elif latest_close < sma20 < sma50:
            trend = "空頭回落偏弱"
        else:
            trend = "震盪盤整區間"

    return {
        "ticker": safe_ticker,
        "as_of": dates[-1] if dates else None,
        "bars": len(closes),
        "latest_open": round(float(opens[-1]), 4) if opens else None,
        "latest_close": round(latest_close, 4),
        "pct_change_1d": round(pct_change_1d, 2),
        "trend_regime": trend,
        "sma_20": round(sma20, 4) if sma20 is not None else None,
        "sma_50": round(sma50, 4) if sma50 is not None else None,
        "sma_200": round(sma200, 4) if sma200 is not None else None,
        "rsi_14": rsi14,
        "macd": macd,
        "atr_14": atr14,
        "latest_volume": int(latest_vol) if latest_vol is not None else None,
        "volume_ratio_20d": vol_ratio,
        "period_high": round(max(float(h) for h in highs), 4) if highs else None,
        "period_low": round(min(float(l) for l in lows), 4) if lows else None,
    }


def extract_fundamental_snapshot(ticker: str, info: Dict[str, Any]) -> Dict[str, Any]:
    """由 Yahoo Finance info 字典提煉基本面關鍵財務指標（供 Nectar 分析使用）。"""
    safe_ticker = validate_ticker(ticker)
    keys = [
        "shortName",
        "sector",
        "industry",
        "currency",
        "currentPrice",
        "marketCap",
        "trailingPE",
        "forwardPE",
        "priceToBook",
        "pegRatio",
        "dividendYield",
        "revenueGrowth",
        "earningsGrowth",
        "grossMargins",
        "operatingMargins",
        "profitMargins",
        "returnOnEquity",
        "freeCashflow",
        "totalCash",
        "totalDebt",
        "debtToEquity",
        "fiftyTwoWeekHigh",
        "fiftyTwoWeekLow",
        "recommendationKey",
        "targetMeanPrice",
    ]
    extracted = {k: info.get(k) for k in keys if info.get(k) is not None}
    return {
        "ticker": safe_ticker,
        "metrics": extracted,
    }


def fetch_yfinance_bundle(ticker: str, period: str = DEFAULT_PERIOD) -> Dict[str, Any]:
    """透過 yfinance 拉取公開基本面與歷史技術行情資料。"""
    safe_ticker = validate_ticker(ticker)
    try:
        import yfinance as yf  # noqa: PLC0415
    except ImportError as exc:
        raise RuntimeError("尚未安裝 yfinance，請先執行 python -m pip install yfinance") from exc

    t = yf.Ticker(safe_ticker)
    hist = t.history(period=period, auto_adjust=True)
    if hist is None or hist.empty:
        raise ValueError(f"yfinance 查無 {safe_ticker} 於期間 {period} 的歷史行情資料")

    dates = [idx.strftime("%Y-%m-%d") for idx in hist.index]
    technical = build_technical_snapshot(
        ticker=safe_ticker,
        opens=hist["Open"].tolist(),
        highs=hist["High"].tolist(),
        lows=hist["Low"].tolist(),
        closes=hist["Close"].tolist(),
        volumes=hist["Volume"].tolist(),
        dates=dates,
    )

    info: Dict[str, Any] = {}
    try:
        info = t.info or {}
    except Exception:
        info = {}
    fundamental = extract_fundamental_snapshot(safe_ticker, info)

    return {
        "ticker": safe_ticker,
        "period": period,
        "fundamental": fundamental,
        "technical": technical,
    }


def fetch_fred_latest(series_id: str, timeout: int = 10) -> Dict[str, Any]:
    """從 FRED 公開 CSV 端點讀取最新總體經濟指標讀數（無須 API Key）。"""
    safe_id = validate_fred_series_id(series_id)
    url = FRED_CSV_URL.format(series_id=safe_id)
    req = urllib.request.Request(url, headers={"User-Agent": DEFAULT_USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            text = resp.read().decode("utf-8", errors="replace")
    except urllib.error.URLError as exc:
        return {"series_id": safe_id, "ok": False, "error": str(exc)}

    rows = [line.strip().split(",") for line in text.splitlines()[1:] if "," in line]
    valid_rows = [(d, v) for d, v in rows if v and v != "."]
    if not valid_rows:
        return {"series_id": safe_id, "ok": False, "error": "無有效觀測值"}
    last_date, last_val = valid_rows[-1]
    return {
        "series_id": safe_id,
        "ok": True,
        "date": last_date,
        "value": last_val,
        "source_url": url,
    }


def build_sec_edgar_reference(ticker: str) -> Dict[str, str]:
    """組裝 SEC EDGAR 公開申報搜尋與最新 10-K/10-Q 參考端點。"""
    safe_ticker = validate_ticker(ticker)
    return {
        "ticker": safe_ticker,
        "sec_ticker_map_url": SEC_TICKER_MAP_URL,
        "edgar_search_url": f"https://www.sec.gov/edgar/browse/?CIK={safe_ticker}",
    }


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Buzz 投資部市場數據擷取工具")
    parser.add_argument("ticker", help="標的代碼（例如 AAPL、NVDA、2330.TW）")
    parser.add_argument("--period", default=DEFAULT_PERIOD, help="歷史行情區間（預設 6mo，例如 3mo, 1y）")
    parser.add_argument(
        "--mode",
        choices=["fundamental", "technical", "full"],
        default="full",
        help="輸出模式",
    )
    parser.add_argument("--fred", help="額外查詢 FRED 總經數列代碼（例如 DGS10、CPIAUCSL）")
    args = parser.parse_args(argv)

    bundle = fetch_yfinance_bundle(args.ticker, period=args.period)
    output: Dict[str, Any] = {"ticker": bundle["ticker"], "period": bundle["period"]}
    if args.mode in ("fundamental", "full"):
        output["fundamental"] = bundle["fundamental"]
        output["sec_edgar"] = build_sec_edgar_reference(bundle["ticker"])
    if args.mode in ("technical", "full"):
        output["technical"] = bundle["technical"]
    if args.fred:
        output["fred"] = fetch_fred_latest(args.fred)

    print(json.dumps(output, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
