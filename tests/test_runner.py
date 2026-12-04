import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from backtest.runner import (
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
        candles = _candles(10, base=100.0)
        candles[2] = [str(DAY0 + 2 * HOUR_MS), "100", "200", "0", "100", "10", "1000", "100000", "1"]

        class S:
            def signal(self, candles_up_to_t, regime):
                if len(candles_up_to_t) == 1:
                    return {"side": "long", "entry_ts": DAY0 + HOUR_MS, "stop": 99.0, "targets": [101.0]}
                return None

        trades = run_backtest(candles, S(), max_holding_hours=24, slippage_multiplier=0.0)
        self.assertEqual(len(trades), 1)
        self.assertEqual(trades[0]["exit_reason"], "stop_first")
        self.assertAlmostEqual(trades[0]["exit_price"], 99.0)

    def test_entry_at_next_candle_open(self):
        candles = _candles(10, base=100.0)

        class S:
            def signal(self, candles_up_to_t, regime):
                if len(candles_up_to_t) == 1:
                    return {"side": "long", "entry_ts": DAY0 + HOUR_MS, "stop": 90.0, "targets": [110.0]}
                return None

        trades = run_backtest(candles, S(), max_holding_hours=1, slippage_multiplier=0.0)
        self.assertEqual(len(trades), 1)
        self.assertEqual(trades[0]["entry_ts"], DAY0 + HOUR_MS)
        self.assertAlmostEqual(trades[0]["entry_price"], 100.1, places=6)

    def test_fees_and_funding_reduce_net(self):
        candles = _candles(10, base=100.0)

        class S:
            def signal(self, candles_up_to_t, regime):
                if len(candles_up_to_t) == 1:
                    return {"side": "long", "entry_ts": DAY0 + HOUR_MS, "stop": 90.0, "targets": [110.0]}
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

if __name__ == "__main__":
    unittest.main()
