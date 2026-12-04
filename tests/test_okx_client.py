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
    funding_cost,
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

class TestFundingCost(unittest.TestCase):
    # 2024-01-01 00:00:00 UTC = 1704067200000 ms
    DAY0 = 1704067200000
    H = 3600 * 1000

    def test_no_crossing_between_settlements(self):
        self.assertEqual(
            funding_cost("long", self.DAY0 + 1 * self.H, self.DAY0 + 7 * self.H, 0.0001),
            0.0,
        )

    def test_one_crossing(self):
        self.assertAlmostEqual(
            funding_cost("long", self.DAY0 + 7 * self.H, self.DAY0 + 9 * self.H, 0.0001),
            0.0001,
        )

    def test_entry_exactly_on_settlement_does_not_pay_that_one(self):
        # Entry at 08:00 exactly, exit at 09:00: no settlement strictly inside.
        self.assertEqual(
            funding_cost("long", self.DAY0 + 8 * self.H, self.DAY0 + 9 * self.H, 0.0001),
            0.0,
        )

    def test_exit_exactly_on_settlement_pays_it(self):
        # Entry 07:00, exit 08:00 exactly: 08:00 is inside (entry < t <= exit).
        self.assertAlmostEqual(
            funding_cost("long", self.DAY0 + 7 * self.H, self.DAY0 + 8 * self.H, 0.0001),
            0.0001,
        )

    def test_entry_and_exit_both_on_same_settlement(self):
        self.assertEqual(
            funding_cost("long", self.DAY0 + 8 * self.H, self.DAY0 + 8 * self.H, 0.0001),
            0.0,
        )

    def test_midnight_boundary(self):
        # Entry 23:00 day 0, exit 01:00 day 1: crosses 00:00 day 1 once.
        self.assertAlmostEqual(
            funding_cost("long", self.DAY0 + 23 * self.H, self.DAY0 + 25 * self.H, 0.0001),
            0.0001,
        )

    def test_three_settlements_in_24h(self):
        self.assertAlmostEqual(
            funding_cost("long", self.DAY0 + 1 * self.H, self.DAY0 + 25 * self.H, 0.0001),
            0.0003,
        )

    def test_sign_symmetry(self):
        entry = self.DAY0 + 7 * self.H
        exit_ts = self.DAY0 + 9 * self.H
        long_cost = funding_cost("long", entry, exit_ts, 0.0001)
        short_cost = funding_cost("short", entry, exit_ts, 0.0001)
        self.assertAlmostEqual(long_cost, -short_cost)
        self.assertAlmostEqual(short_cost, -0.0001)

    def test_sign_symmetry_multiple_crossings(self):
        entry = self.DAY0 + 1 * self.H
        exit_ts = self.DAY0 + 25 * self.H
        self.assertAlmostEqual(
            funding_cost("long", entry, exit_ts, 0.0002),
            -funding_cost("short", entry, exit_ts, 0.0002),
        )

    def test_zero_length_trade(self):
        self.assertEqual(
            funding_cost("short", self.DAY0 + 5 * self.H, self.DAY0 + 5 * self.H, 0.0001),
            0.0,
        )

    def test_invalid_side(self):
        with self.assertRaises(ValueError):
            funding_cost("buy", self.DAY0, self.DAY0 + self.H, 0.0001)

    def test_exit_before_entry(self):
        with self.assertRaises(ValueError):
            funding_cost("long", self.DAY0 + self.H, self.DAY0, 0.0001)

if __name__ == "__main__":
    unittest.main()
