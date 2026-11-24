#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""單元測試：market_data_fetcher (Buzz 投資部數據擷取技能)。"""

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

CURRENT_DIR = Path(__file__).resolve().parent
if str(CURRENT_DIR) not in sys.path:
    sys.path.insert(0, str(CURRENT_DIR))

from market_data_fetcher import (  # noqa: E402
    build_sec_edgar_reference,
    build_technical_snapshot,
    compute_atr,
    compute_macd,
    compute_rsi,
    compute_sma,
    extract_fundamental_snapshot,
    validate_fred_series_id,
    validate_ticker,
)


class TestMarketDataFetcher(unittest.TestCase):
    def test_validate_ticker_allows_standard_symbols_and_rejects_injection(self):
        self.assertEqual(validate_ticker(" aapl "), "AAPL")
        self.assertEqual(validate_ticker("2330.tw"), "2330.TW")
        self.assertEqual(validate_ticker("^GSPC"), "^GSPC")
        for bad in ["", "AAPL; rm -rf", "../etc", "NVDA && whoami", "A" * 25]:
            with self.assertRaises(ValueError):
                validate_ticker(bad)

    def test_validate_fred_series_id(self):
        self.assertEqual(validate_fred_series_id("dgs10"), "DGS10")
        with self.assertRaises(ValueError):
            validate_fred_series_id("DGS10;drop")

    def test_technical_indicators_and_snapshot(self):
        # 構建 60 根逐步上升的模擬 K 線
        closes = [100.0 + i * 0.8 for i in range(60)]
        opens = [c - 0.3 for c in closes]
        highs = [c + 1.2 for c in closes]
        lows = [c - 1.0 for c in closes]
        volumes = [1_000_000 + i * 10_000 for i in range(60)]
        dates = [f"2026-10-{(i % 28) + 1:02d}" for i in range(60)]

        sma20 = compute_sma(closes, 20)
        self.assertIsNotNone(sma20)
        self.assertGreater(closes[-1], sma20)

        rsi14 = compute_rsi(closes, 14)
        self.assertEqual(rsi14, 100.0)

        macd = compute_macd(closes)
        self.assertIsNotNone(macd)
        self.assertGreater(macd["dif"], 0.0)

        atr14 = compute_atr(highs, lows, closes, 14)
        self.assertIsNotNone(atr14)
        self.assertGreater(atr14, 0.0)

        snap = build_technical_snapshot("NVDA", opens, highs, lows, closes, volumes, dates)
        self.assertEqual(snap["ticker"], "NVDA")
        self.assertEqual(snap["trend_regime"], "多頭排列偏強")
        self.assertEqual(snap["bars"], 60)
        self.assertGreater(snap["volume_ratio_20d"], 1.0)

    def test_extract_fundamental_snapshot_filters_none(self):
        info = {
            "shortName": "NVIDIA Corporation",
            "sector": "Technology",
            "trailingPE": 48.5,
            "freeCashflow": 60_000_000_000,
            "ignoredPrivateField": "should-not-pass",
        }
        snap = extract_fundamental_snapshot("nvda", info)
        self.assertEqual(snap["ticker"], "NVDA")
        self.assertEqual(snap["metrics"]["shortName"], "NVIDIA Corporation")
        self.assertEqual(snap["metrics"]["trailingPE"], 48.5)
        self.assertNotIn("ignoredPrivateField", snap["metrics"])

    def test_build_sec_edgar_reference(self):
        ref = build_sec_edgar_reference("aapl")
        self.assertEqual(ref["ticker"], "AAPL")
        self.assertIn("CIK=AAPL", ref["edgar_search_url"])

    def test_fetch_fred_latest_with_mock(self):
        class DummyResp:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                return b"DATE,DGS10\n2026-11-20,4.25\n2026-11-21,.\n2026-11-22,4.31\n"

        from market_data_fetcher import fetch_fred_latest

        with patch("urllib.request.urlopen", return_value=DummyResp()):
            res = fetch_fred_latest("DGS10")
        self.assertTrue(res["ok"])
        self.assertEqual(res["date"], "2026-11-22")
        self.assertEqual(res["value"], "4.31")


if __name__ == "__main__":
    unittest.main()
