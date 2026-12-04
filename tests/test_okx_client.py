import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from data.okx_client import (
    BAR_INTERVAL_MS,
    from_okx_symbol,
    normalize_candles,
    to_okx_symbol,
    candles_history,
)

def _candle(ts, close=100.0):
    return [str(ts), str(close), str(close + 1), str(close - 1), str(close), "10", "1000", "100000", "1"]

class TestSymbolMapping(unittest.TestCase):
    def test_to_okx(self):
        self.assertEqual(to_okx_symbol("BTCUSDT"), "BTC-USDT-SWAP")
        self.assertEqual(to_okx_symbol("ethusdt"), "ETH-USDT-SWAP")
        self.assertEqual(to_okx_symbol("BTC-USDT-SWAP"), "BTC-USDT-SWAP")

    def test_from_okx(self):
        self.assertEqual(from_okx_symbol("BTC-USDT-SWAP"), "BTCUSDT")
        self.assertEqual(from_okx_symbol("SOL-USDT-SWAP"), "SOLUSDT")

    def test_roundtrip(self):
        for sym in ["BTCUSDT", "ETHUSDT", "SOLUSDT", "DOGEUSDT"]:
            self.assertEqual(from_okx_symbol(to_okx_symbol(sym)), sym)

class TestNormalizeCandles(unittest.TestCase):
    def test_reverses_newest_first_order(self):
        interval = BAR_INTERVAL_MS["1H"]
        base = 1700000000000
        newest_first = [_candle(base + 2 * interval), _candle(base + interval), _candle(base)]
        candles, gaps = normalize_candles(newest_first, interval)
        self.assertEqual([int(c[0]) for c in candles], [base, base + interval, base + 2 * interval])
        self.assertEqual(gaps, [])

    def test_removes_duplicates_keeps_first(self):
        interval = BAR_INTERVAL_MS["1H"]
        base = 1700000000000
        raw = [_candle(base + interval, close=101.0), _candle(base + interval, close=999.0), _candle(base, close=100.0)]
        candles, gaps = normalize_candles(raw, interval)
        self.assertEqual(len(candles), 2)
        self.assertEqual(candles[1][1], "101.0")
        self.assertEqual(gaps, [])

    def test_detects_gap(self):
        interval = BAR_INTERVAL_MS["1H"]
        base = 1700000000000
        raw = [_candle(base), _candle(base + 3 * interval)]
        candles, gaps = normalize_candles(raw, interval)
        self.assertEqual(len(candles), 2)
        self.assertEqual(len(gaps), 1)
        self.assertEqual(gaps[0]["from_ts"], base)
        self.assertEqual(gaps[0]["to_ts"], base + 3 * interval)
        self.assertEqual(gaps[0]["missing_bars"], 2)

    def test_detects_gap_in_15m(self):
        interval = BAR_INTERVAL_MS["15m"]
        base = 1700000000000
        raw = [_candle(base), _candle(base + 2 * interval)]
        _, gaps = normalize_candles(raw, interval)
        self.assertEqual(len(gaps), 1)
        self.assertEqual(gaps[0]["missing_bars"], 1)

    def test_no_gap_for_exact_interval(self):
        interval = BAR_INTERVAL_MS["1H"]
        base = 1700000000000
        raw = [_candle(base + i * interval) for i in range(5)]
        _, gaps = normalize_candles(raw, interval)
        self.assertEqual(gaps, [])

class TestCandlesHistoryNoNetwork(unittest.TestCase):
    def test_uses_after_paging_and_saves_and_skips_second_run(self):
        interval = BAR_INTERVAL_MS["1H"]
        base = 1700000000000
        end = base + 5 * interval
        start = base
        pages = [
            {"data": [_candle(end - interval), _candle(end - 2 * interval)]},
            {"data": [_candle(end - 3 * interval), _candle(end - 4 * interval)]},
            {"data": [_candle(end - 5 * interval)]},
        ]
        calls = []

        def fake_get(path, params=None):
            calls.append(params)
            return pages.pop(0) if pages else {"data": []}

        with tempfile.TemporaryDirectory() as tmp:
            first = candles_history(
                "BTC-USDT-SWAP", "1H", start, end, data_dir=tmp, get_fn=fake_get
            )
            self.assertFalse(first["skipped"])
            self.assertTrue(first["complete"])
            self.assertEqual(len(first["candles"]), 5)
            self.assertEqual(
                [int(c[0]) for c in first["candles"]],
                [base, base + interval, base + 2 * interval, base + 3 * interval, base + 4 * interval],
            )
            self.assertTrue(os.path.exists(first["file"]))
            self.assertTrue(os.path.exists(os.path.join(tmp, "manifest.json")))
            calls_before = len(calls)
            second = candles_history(
                "BTC-USDT-SWAP", "1H", start, end, data_dir=tmp, get_fn=fake_get
            )
            self.assertTrue(second["skipped"])
            self.assertEqual(len(calls), calls_before)
            self.assertEqual(len(second["candles"]), 5)

class TestApiErrorNotTruncation(unittest.TestCase):
    def test_error_code_raises_instead_of_marking_complete(self):
        def fake(path, params):
            return {"code": "50011", "msg": "Too many requests", "data": []}
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(RuntimeError):
                candles_history("BTC-USDT-SWAP", "1H", 0, 10 * 3600 * 1000, data_dir=d, get_fn=fake)
            self.assertFalse(os.path.exists(os.path.join(d, "manifest.json")))

if __name__ == "__main__":
    unittest.main()
