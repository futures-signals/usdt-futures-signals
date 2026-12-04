import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from data.universe_pit import (
    CANDLE_INTERVAL_MS,
    build_universe,
    build_universe_history,
)

HOUR = CANDLE_INTERVAL_MS
DAY0 = 1704067200000

def _candle(ts, vol_ccy_quote, confirm="1"):
    return [
        str(ts),
        "100",
        "101",
        "99",
        "100",
        "10",
        "1000",
        str(vol_ccy_quote),
        confirm,
    ]

def _series(start_ts, count, per_candle_quote, confirm="1"):
    return [_candle(start_ts + i * HOUR, per_candle_quote, confirm=confirm) for i in range(count)]

class TestUniversePit(unittest.TestCase):
    def test_does_not_use_unconfirmed_candle(self):
        decision_ts = DAY0 + 24 * HOUR
        start = DAY0
        candles = _series(start, 24, 3_000_000)
        candles.append(_candle(DAY0 + 24 * HOUR, 1_000_000_000, confirm="0"))
        result = build_universe({"BTCUSDT": candles}, decision_ts)
        self.assertEqual(len(result["included"]), 1)
        self.assertAlmostEqual(result["included"][0]["turnover_usd"], 24 * 3_000_000)
        self.assertEqual(result["included"][0]["candles_used"], 24)

    def test_does_not_use_unclosed_candle_starting_at_decision(self):
        decision_ts = DAY0 + 24 * HOUR
        candles = _series(DAY0, 24, 3_000_000)
        candles.append(_candle(DAY0 + 24 * HOUR, 1_000_000_000, confirm="1"))
        result = build_universe({"BTCUSDT": candles}, decision_ts)
        self.assertEqual(len(result["included"]), 1)
        self.assertAlmostEqual(result["included"][0]["turnover_usd"], 24 * 3_000_000)
        self.assertEqual(result["included"][0]["candles_used"], 24)

    def test_rejects_non_hour_aligned_decision(self):
        decision_ts = DAY0 + 24 * HOUR + 30 * 60 * 1000
        candles = _series(DAY0, 24, 3_000_000)
        with self.assertRaises(ValueError):
            build_universe({"BTCUSDT": candles}, decision_ts)

    def test_rejects_non_hour_aligned_decision_one_minute_off(self):
        decision_ts = DAY0 + 24 * HOUR + 60 * 1000
        candles = _series(DAY0, 24, 3_000_000)
        with self.assertRaises(ValueError):
            build_universe({"BTCUSDT": candles}, decision_ts)

    def test_uses_last_24_closed_candles(self):
        decision_ts = DAY0 + 25 * HOUR
        candles = _series(DAY0, 25, 3_000_000)
        candles[0] = _candle(DAY0, 100_000_000)
        result = build_universe({"BTCUSDT": candles}, decision_ts)
        self.assertEqual(len(result["included"]), 1)
        self.assertAlmostEqual(result["included"][0]["turnover_usd"], 24 * 3_000_000)
        self.assertEqual(result["included"][0]["candles_used"], 24)

    def test_lookahead_changing_future_does_not_change_past(self):
        past_decision = DAY0 + 24 * HOUR
        base = _series(DAY0, 24, 3_000_000)
        before = build_universe({"BTCUSDT": list(base)}, past_decision)
        after_candles = list(base) + _series(DAY0 + 24 * HOUR, 24, 100_000_000)
        after = build_universe({"BTCUSDT": after_candles}, past_decision)
        self.assertEqual(before, after)

    def test_lookahead_in_history(self):
        start = DAY0
        end = DAY0 + 48 * HOUR
        base = _series(DAY0, 48, 3_000_000)
        first = build_universe_history({"BTCUSDT": list(base)}, start, end)
        mutated = list(base)
        for c in mutated:
            if int(c[0]) >= DAY0 + 40 * HOUR:
                c[7] = "100000000"
        second = build_universe_history({"BTCUSDT": mutated}, start, end)
        for decision_ts in [DAY0, DAY0 + 12 * HOUR, DAY0 + 24 * HOUR]:
            self.assertEqual(first["history"][decision_ts], second["history"][decision_ts])

    def test_threshold_exactly_60m(self):
        decision_ts = DAY0 + 24 * HOUR
        per_candle = 60_000_000 / 24
        candles = _series(DAY0, 24, per_candle)
        result = build_universe({"BTCUSDT": candles}, decision_ts)
        self.assertEqual(len(result["included"]), 1)
        self.assertAlmostEqual(result["included"][0]["turnover_usd"], 60_000_000)

    def test_threshold_just_below_60m(self):
        decision_ts = DAY0 + 24 * HOUR
        per_candle = (60_000_000 - 1) / 24
        candles = _series(DAY0, 24, per_candle)
        result = build_universe({"BTCUSDT": candles}, decision_ts)
        self.assertEqual(len(result["included"]), 0)
        self.assertEqual(len(result["excluded"]), 1)
        self.assertEqual(result["excluded"][0]["reason"], "turnover_below_threshold")

    def test_missing_candles_up_to_2_allowed(self):
        decision_ts = DAY0 + 24 * HOUR
        candles = _series(DAY0, 24, 3_000_000)
        del candles[5]
        del candles[10]
        result = build_universe({"BTCUSDT": candles}, decision_ts)
        self.assertEqual(len(result["included"]), 1)
        self.assertEqual(result["included"][0]["missing"], 2)
        self.assertAlmostEqual(result["included"][0]["turnover_usd"], 22 * 3_000_000)

    def test_missing_candles_more_than_2_excluded(self):
        decision_ts = DAY0 + 24 * HOUR
        candles = _series(DAY0, 24, 3_000_000)
        del candles[0]
        del candles[5]
        del candles[10]
        result = build_universe({"BTCUSDT": candles}, decision_ts)
        self.assertEqual(len(result["included"]), 0)
        self.assertEqual(len(result["excluded"]), 1)
        self.assertTrue(result["excluded"][0]["reason"].startswith("missing_candles:"))
        self.assertEqual(result["excluded"][0]["missing"], 3)

    def test_coin_listed_mid_period(self):
        decision_early = DAY0 + 12 * HOUR
        decision_late = DAY0 + 48 * HOUR
        listing_start = DAY0 + 24 * HOUR
        candles = _series(listing_start, 24, 3_000_000)
        early = build_universe({"NEWUSDT": candles}, decision_early)
        self.assertEqual(len(early["included"]), 0)
        self.assertEqual(len(early["excluded"]), 1)
        self.assertTrue(early["excluded"][0]["reason"].startswith("missing_candles:"))
        late = build_universe({"NEWUSDT": candles}, decision_late)
        self.assertEqual(len(late["included"]), 1)
        self.assertAlmostEqual(late["included"][0]["turnover_usd"], 24 * 3_000_000)

    def test_history_survivorship_log_listing_and_ended(self):
        start = DAY0
        end = DAY0 + 48 * HOUR
        candles_by_symbol = {
            "OLDUSDT": _series(DAY0, 24, 3_000_000),
            "NEWUSDT": _series(DAY0 + 24 * HOUR, 24, 3_000_000),
        }
        result = build_universe_history(candles_by_symbol, start, end)
        listing = {x["symbol"]: x for x in result["survivorship_log"]["listing"]}
        ended = {x["symbol"]: x for x in result["survivorship_log"]["ended"]}
        self.assertEqual(listing["NEWUSDT"]["note"], "listed_after_history_start")
        self.assertEqual(listing["OLDUSDT"]["note"], "present_at_history_start")
        self.assertEqual(ended["OLDUSDT"]["note"], "data_ended_before_history_end")
        self.assertEqual(ended["NEWUSDT"]["note"], "present_at_history_end")

    def test_survivorship_ended_exactly_at_end_is_present(self):
        start = DAY0
        end = DAY0 + 48 * HOUR
        candles = _series(DAY0 + 24 * HOUR, 24, 3_000_000)
        result = build_universe_history({"NEWUSDT": candles}, start, end)
        ended = {x["symbol"]: x for x in result["survivorship_log"]["ended"]}
        self.assertEqual(ended["NEWUSDT"]["last_candle_ts"], DAY0 + 47 * HOUR)
        self.assertEqual(ended["NEWUSDT"]["note"], "present_at_history_end")

    def test_survivorship_ended_one_hour_before_end_is_ended(self):
        start = DAY0
        end = DAY0 + 48 * HOUR
        candles = _series(DAY0 + 24 * HOUR, 23, 3_000_000)
        result = build_universe_history({"NEWUSDT": candles}, start, end)
        ended = {x["symbol"]: x for x in result["survivorship_log"]["ended"]}
        self.assertEqual(ended["NEWUSDT"]["last_candle_ts"], DAY0 + 46 * HOUR)
        self.assertEqual(ended["NEWUSDT"]["note"], "data_ended_before_history_end")

    def test_sorted_by_turnover_descending(self):
        decision_ts = DAY0 + 24 * HOUR
        candles_by_symbol = {
            "AAAUSDT": _series(DAY0, 24, 3_000_000),
            "BBBUSDT": _series(DAY0, 24, 5_000_000),
            "CCCUSDT": _series(DAY0, 24, 4_000_000),
        }
        result = build_universe(candles_by_symbol, decision_ts)
        symbols = [x["symbol"] for x in result["included"]]
        self.assertEqual(symbols, ["BBBUSDT", "CCCUSDT", "AAAUSDT"])

    def test_history_rejects_non_aligned_start(self):
        with self.assertRaises(ValueError):
            build_universe_history({"BTCUSDT": []}, DAY0 + 30 * 60 * 1000, DAY0 + 48 * HOUR)

    def test_history_rejects_non_aligned_end(self):
        with self.assertRaises(ValueError):
            build_universe_history({"BTCUSDT": []}, DAY0, DAY0 + 48 * HOUR + 1)

if __name__ == "__main__":
    unittest.main()
