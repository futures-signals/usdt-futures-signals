import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from backtest.runner import (
    MAX_SLIPPAGE_RATE_PER_SIDE,
    _slippage_rate,
    HOUR_MS,
    DummyRandomStrategy,
    RandomSignalStrategy,
    bootstrap_mean_zero,
    evaluate,
    evaluate_and_log,
    random_signal_test,
    run_backtest,
    run_walk_forward,
)

DAY0 = 1704067200000

def _candles(n, start=DAY0, base=100.0):
    out = []
    for i in range(n):
        ts = start + i * HOUR_MS
        close = base + i * 0.1
        out.append([str(ts), str(close), str(close + 0.5), str(close - 0.5), str(close), "10", "1000", "100000", "1"])
    return out

def _future_peeking_strategy():
    class S:
        def __init__(self):
            self.seen_max_ts = None

        def signal(self, candles_up_to_t, regime):
            if candles_up_to_t:
                self.seen_max_ts = max(int(c[0]) for c in candles_up_to_t)
            return None
    return S()

class TestRunner(unittest.TestCase):
    def test_engine_never_shows_future_candles(self):
        candles = _candles(120)
        strat = _future_peeking_strategy()
        run_backtest(candles, strat)
        self.assertIsNotNone(strat.seen_max_ts)
        self.assertLessEqual(strat.seen_max_ts, DAY0 + 119 * HOUR_MS)

    def test_strategy_receives_only_closed_candles_up_to_t(self):
        seen = []

        class S:
            def signal(self, candles_up_to_t, regime):
                if candles_up_to_t:
                    seen.append(int(candles_up_to_t[-1][0]))
                return None

        run_backtest(_candles(60), S())
        for i, ts in enumerate(seen):
            self.assertEqual(ts, DAY0 + i * HOUR_MS)

    def test_stop_first_when_stop_and_target_same_candle(self):
        candles = _candles(14, base=100.0)
        candles[8] = [str(DAY0 + 8 * HOUR_MS), "100.8", "200", "0", "100.8", "10", "1000", "100000", "1"]

        class S:
            def signal(self, candles_up_to_t, regime):
                if len(candles_up_to_t) == 8:
                    return {"side": "long", "entry_ts": DAY0 + 8 * HOUR_MS, "stop": 99.0, "targets": [101.0]}
                return None

        trades = run_backtest(candles, S(), max_holding_hours=24, slippage_multiplier=0.0)
        self.assertEqual(len(trades), 1)
        self.assertEqual(trades[0]["exit_reason"], "stop_first")
        self.assertAlmostEqual(trades[0]["exit_price"], 99.0)

    def test_entry_at_next_candle_open(self):
        candles = _candles(14, base=100.0)

        class S:
            def signal(self, candles_up_to_t, regime):
                if len(candles_up_to_t) == 8:
                    return {"side": "long", "entry_ts": DAY0 + 8 * HOUR_MS, "stop": 90.0, "targets": [110.0]}
                return None

        trades = run_backtest(candles, S(), max_holding_hours=1, slippage_multiplier=0.0)
        self.assertEqual(len(trades), 1)
        self.assertEqual(trades[0]["entry_ts"], DAY0 + 8 * HOUR_MS)
        self.assertAlmostEqual(trades[0]["entry_price"], 100.8, places=6)

    def test_fees_and_funding_reduce_net(self):
        candles = _candles(14, base=100.0)

        class S:
            def signal(self, candles_up_to_t, regime):
                if len(candles_up_to_t) == 8:
                    return {"side": "long", "entry_ts": DAY0 + 8 * HOUR_MS, "stop": 90.0, "targets": [110.0]}
                return None

        trades = run_backtest(candles, S(), max_holding_hours=1, slippage_multiplier=0.0, assumed_rate_per_8h=0.0)
        self.assertEqual(len(trades), 1)
        self.assertLess(trades[0]["net_return"], trades[0]["gross_return"])
        self.assertAlmostEqual(trades[0]["fees"], 0.0011)

    def test_evaluate_gates_fail_on_too_few_trades(self):
        trades = [{"net_return": 0.01, "funding_source": "real", "period": "judgment"} for _ in range(5)]
        result = evaluate(trades, bootstrap={"p_value": 0.01}, random_test={"p_value": 0.01})
        self.assertEqual(result["verdict"], "FAIL")
        self.assertFalse(result["gates"]["min_trades_total"]["passed"])
        self.assertEqual(result["n_trades"], 5)

    def test_evaluate_assumed_share(self):
        trades = [
            {"net_return": 0.01, "funding_source": "assumed", "period": "judgment"},
            {"net_return": 0.01, "funding_source": "real", "period": "judgment"},
        ]
        result = evaluate(trades, bootstrap={"p_value": 0.01}, random_test={"p_value": 0.01})
        self.assertAlmostEqual(result["assumed_share"], 0.5)

    def test_bootstrap_mean_zero_seeded(self):
        returns = [0.01, -0.005, 0.02, -0.01, 0.005, 0.015, -0.002, 0.008]
        a = bootstrap_mean_zero(returns, n_iter=200, seed=42)
        b = bootstrap_mean_zero(returns, n_iter=200, seed=42)
        self.assertEqual(a, b)
        self.assertGreaterEqual(a["p_value"], 0.0)
        self.assertLessEqual(a["p_value"], 1.0)

    def test_random_signal_strategy_fails_gates(self):
        candles = _candles(600, base=100.0)
        strat = DummyRandomStrategy(seed=7, every_n=50)
        trades = run_backtest(candles, strat, slippage_multiplier=2.0)
        self.assertGreater(len(trades), 0)
        boot = bootstrap_mean_zero([t["net_return"] for t in trades], n_iter=200, seed=1)
        rand = {"p_value": 0.9}
        result = evaluate(trades, bootstrap=boot, random_test=rand)
        self.assertEqual(result["verdict"], "FAIL")

    def test_random_signal_test_same_timing(self):
        candles = _candles(300, base=100.0)
        strat = DummyRandomStrategy(seed=3, every_n=50)
        out = random_signal_test(candles, strat, n_random=10, seed=5)
        self.assertIn("p_value", out)
        self.assertGreater(out["n_real_trades"], 0)

    def test_evaluate_without_trial_log_raises(self):
        trades = [{"net_return": 0.01, "funding_source": "real", "period": "judgment"}]
        with self.assertRaises(ValueError):
            evaluate_and_log(trades, "dummy", None)

    def test_evaluate_and_log_writes_json(self):
        trades = [{"net_return": 0.01, "funding_source": "real", "period": "judgment"}]
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "trials.json")
            result = evaluate_and_log(trades, "dummy", path, bootstrap={"p_value": 0.01}, random_test={"p_value": 0.01})
            self.assertEqual(result["verdict"], "FAIL")
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            self.assertEqual(len(data), 1)
            self.assertEqual(data[0]["candidate"], "dummy")

    def test_walk_forward_periods(self):
        start = 1609459200000
        candles = _candles(300, start=start, base=100.0)
        out = run_walk_forward({"BTCUSDT": candles}, lambda s: DummyRandomStrategy(seed=1, every_n=50))
        self.assertIn("tune", out)
        self.assertIn("validation", out)
        self.assertIn("judgment", out)
        for period_trades in out.values():
            for t in period_trades:
                self.assertIn(t["period"], ("tune", "validation", "judgment"))

class TestCorrectedSlippage(unittest.TestCase):
    def _candle(self, high, low, quote, close=100.0):
        return ["0", str(close), str(high), str(low), str(close), "10", "1000", str(quote), "1"]

    def test_high_volatility_does_not_raise_slippage(self):
        calm = self._candle(high=100.5, low=99.5, quote=200_000_000)
        volatile = self._candle(high=110.0, low=90.0, quote=200_000_000)
        calm_rate = _slippage_rate(calm, 1000.0, slippage_multiplier=1.0)
        volatile_rate = _slippage_rate(volatile, 1000.0, slippage_multiplier=1.0)
        self.assertEqual(calm_rate, volatile_rate)

    def test_extreme_volatility_does_not_raise_slippage(self):
        calm = self._candle(high=101.0, low=99.0, quote=200_000_000)
        crash = self._candle(high=150.0, low=50.0, quote=200_000_000)
        self.assertEqual(
            _slippage_rate(calm, 1000.0, slippage_multiplier=1.0),
            _slippage_rate(crash, 1000.0, slippage_multiplier=1.0),
        )

    def test_high_volatility_does_not_raise_slippage_doubled(self):
        calm = self._candle(high=100.5, low=99.5, quote=200_000_000)
        volatile = self._candle(high=120.0, low=80.0, quote=200_000_000)
        self.assertEqual(
            _slippage_rate(calm, 1000.0, slippage_multiplier=2.0),
            _slippage_rate(volatile, 1000.0, slippage_multiplier=2.0),
        )

    def test_slippage_never_exceeds_cap(self):
        huge_candle = self._candle(high=200.0, low=0.0, quote=60_000_000)
        rate = _slippage_rate(huge_candle, 100_000_000.0, slippage_multiplier=10.0)
        self.assertLessEqual(rate, MAX_SLIPPAGE_RATE_PER_SIDE)
        self.assertEqual(rate, MAX_SLIPPAGE_RATE_PER_SIDE)

    def test_slippage_cap_applies_after_multiplier(self):
        candle = self._candle(high=101.0, low=99.0, quote=60_000_000)
        base = _slippage_rate(candle, 1000.0, slippage_multiplier=1.0)
        doubled = _slippage_rate(candle, 1000.0, slippage_multiplier=2.0)
        self.assertAlmostEqual(doubled, base * 2.0)
        capped = _slippage_rate(candle, 1000.0, slippage_multiplier=100.0)
        self.assertEqual(capped, MAX_SLIPPAGE_RATE_PER_SIDE)

    def test_tier_500m_half_spread(self):
        candle = self._candle(high=101.0, low=99.0, quote=600_000_000)
        rate = _slippage_rate(candle, 0.0, slippage_multiplier=1.0)
        self.assertAlmostEqual(rate, 0.00005)

    def test_tier_100m_half_spread(self):
        candle = self._candle(high=101.0, low=99.0, quote=200_000_000)
        rate = _slippage_rate(candle, 0.0, slippage_multiplier=1.0)
        self.assertAlmostEqual(rate, 0.00010)

    def test_tier_60m_half_spread(self):
        candle = self._candle(high=101.0, low=99.0, quote=80_000_000)
        rate = _slippage_rate(candle, 0.0, slippage_multiplier=1.0)
        self.assertAlmostEqual(rate, 0.00020)

    def test_tier_below_60m_half_spread(self):
        candle = self._candle(high=101.0, low=99.0, quote=10_000_000)
        rate = _slippage_rate(candle, 0.0, slippage_multiplier=1.0)
        self.assertAlmostEqual(rate, 0.00040)

    def test_tier_boundary_500m(self):
        just_below = self._candle(high=101.0, low=99.0, quote=499_999_999)
        at = self._candle(high=101.0, low=99.0, quote=500_000_000)
        self.assertAlmostEqual(_slippage_rate(just_below, 0.0), 0.00010)
        self.assertAlmostEqual(_slippage_rate(at, 0.0), 0.00005)

    def test_tier_boundary_100m(self):
        just_below = self._candle(high=101.0, low=99.0, quote=99_999_999)
        at = self._candle(high=101.0, low=99.0, quote=100_000_000)
        self.assertAlmostEqual(_slippage_rate(just_below, 0.0), 0.00020)
        self.assertAlmostEqual(_slippage_rate(at, 0.0), 0.00010)

    def test_impact_scales_with_size_over_turnover(self):
        candle = self._candle(high=101.0, low=99.0, quote=100_000_000)
        small = _slippage_rate(candle, 1000.0, slippage_multiplier=1.0, lam=0.0005)
        large = _slippage_rate(candle, 10000.0, slippage_multiplier=1.0, lam=0.0005)
        self.assertAlmostEqual(small, 0.00010 + 0.0005 * (1000.0 / 100_000_000))
        self.assertAlmostEqual(large, 0.00010 + 0.0005 * (10000.0 / 100_000_000))
        self.assertGreater(large, small)

    def test_impact_zero_when_size_zero(self):
        candle = self._candle(high=101.0, low=99.0, quote=100_000_000)
        rate = _slippage_rate(candle, 0.0, slippage_multiplier=1.0)
        self.assertAlmostEqual(rate, 0.00010)

    def test_spread_bound_low_high(self):
        candle = self._candle(high=101.0, low=99.0, quote=200_000_000)
        low = _slippage_rate(candle, 0.0, slippage_multiplier=1.0, spread_bound="low")
        base = _slippage_rate(candle, 0.0, slippage_multiplier=1.0, spread_bound="base")
        high = _slippage_rate(candle, 0.0, slippage_multiplier=1.0, spread_bound="high")
        self.assertAlmostEqual(low, 0.00005)
        self.assertAlmostEqual(base, 0.00010)
        self.assertAlmostEqual(high, 0.00020)
        self.assertLess(low, base)
        self.assertLess(base, high)

    def test_old_bug_would_fail(self):
        candle = self._candle(high=101.0, low=99.0, quote=200_000_000)
        old_buggy = 0.5 * (101.0 - 99.0) / 100.0
        self.assertAlmostEqual(old_buggy, 0.01)
        corrected = _slippage_rate(candle, 1000.0, slippage_multiplier=1.0)
        self.assertLess(corrected, 0.001)
        self.assertNotAlmostEqual(corrected, old_buggy)

    def test_zero_turnover_uses_widest_tier(self):
        candle = self._candle(high=101.0, low=99.0, quote=0)
        rate = _slippage_rate(candle, 0.0, slippage_multiplier=1.0)
        self.assertAlmostEqual(rate, 0.00040 + 0.0005)

    def test_negative_size_rejected(self):
        candle = self._candle(high=101.0, low=99.0, quote=100_000_000)
        with self.assertRaises(ValueError):
            _slippage_rate(candle, -100.0)

    def test_invalid_spread_bound_rejected(self):
        candle = self._candle(high=101.0, low=99.0, quote=100_000_000)
        with self.assertRaises(ValueError):
            _slippage_rate(candle, 1000.0, spread_bound="middle")


if __name__ == "__main__":
    unittest.main()
