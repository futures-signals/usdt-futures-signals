import random
import unittest

from backtest import runner as R
from backtest import random_gate as G

H = R.HOUR_MS
DAY0 = 1704067200000
QUOTE = 2e8   # 200M: top slippage tier, so the cap never rejects the synthetic trades

def path(n, seed=1, drift=0.0, vol=0.004, start=DAY0):
    rng = random.Random(seed)
    price = 100.0
    out = []
    for i in range(n):
        o = price
        c = o * (1 + rng.gauss(drift, vol))
        hi = max(o, c) * (1 + abs(rng.gauss(0, 0.0015)))
        lo = min(o, c) * (1 - abs(rng.gauss(0, 0.0015)))
        out.append([str(start + i * H), str(o), str(hi), str(lo), str(c), "1", "1", str(QUOTE), "1"])
        price = c
    return out

def jump_path(n=600, every=50, jump_bars=5, jump=0.006, drift=-0.0004):
    """Rises only inside the window after every `every`-th bar; drifts down otherwise."""
    out = []
    price = 100.0
    for i in range(n):
        o = price
        step = jump if (i % every) in range(1, jump_bars + 1) else drift
        c = o * (1 + step)
        hi = max(o, c) * 1.001
        lo = min(o, c) * 0.999
        out.append([str(DAY0 + i * H), str(o), str(hi), str(lo), str(c), "1", "1", str(QUOTE), "1"])
        price = c
    return out

class EveryN:
    """Long every n-th bar with a fixed stop distance and target multiple. Deterministic, no peeking."""
    def __init__(self, n=40, stop_frac=0.01, target_r=1.5):
        self.n = n
        self.stop_frac = stop_frac
        self.target_r = target_r

    def signal(self, visible, regime):
        if len(visible) % self.n:
            return None
        close = float(visible[-1][4])
        stop = close * (1.0 - self.stop_frac)
        return {"side": "long", "stop": stop, "targets": [close + self.target_r * (close - stop)]}

class NoTrades:
    def signal(self, visible, regime):
        return None

def real_and_windows(candles, strategy, start_ts=None, end_ts=None):
    start_ts = DAY0 if start_ts is None else start_ts
    end_ts = DAY0 + len(candles) * H if end_ts is None else end_ts
    real = R.run_backtest(candles, strategy, start_ts=start_ts, end_ts=end_ts)
    for t in real:
        t["symbol"] = "SINGLE"
        t["period"] = "run"
    windows = G.build_windows({"SINGLE": candles}, {"run": (start_ts, end_ts)}, 0)
    return real, windows

class TestMatchedNull(unittest.TestCase):
    def test_trade_count_matches_the_real_result(self):
        candles = path(700, seed=3)
        real, windows = real_and_windows(candles, EveryN(40))
        self.assertGreater(len(real), 5)
        win = windows[("SINGLE", "run")]
        donors = [G._geometry(t) for t in real]
        null = G.null_trades_for_group(win["candles"], win["valid"], donors, len(real), random.Random(5), dict(G.DEFAULT_COSTS))
        self.assertEqual(len(null), len(real))

    def test_sides_and_geometry_are_drawn_from_the_real_trades(self):
        candles = path(700, seed=4)
        real, windows = real_and_windows(candles, EveryN(40))
        donors = [G._geometry(t) for t in real]
        win = windows[("SINGLE", "run")]
        null = G.null_trades_for_group(win["candles"], win["valid"], donors, len(real), random.Random(6), dict(G.DEFAULT_COSTS))
        allowed = {(d["side"], round(d["stop_frac"], 12), round(d["target_r"], 12)) for d in donors}
        for t in null:
            g = G._geometry(t)
            key = (g["side"], round(g["stop_frac"], 12), round(g["target_r"], 12))
            self.assertIn(key, allowed)

    def test_one_open_trade_per_symbol_like_the_real_arm(self):
        candles = path(700, seed=7)
        real, windows = real_and_windows(candles, EveryN(40))
        donors = [G._geometry(t) for t in real]
        win = windows[("SINGLE", "run")]
        null = G.null_trades_for_group(win["candles"], win["valid"], donors, len(real), random.Random(8), dict(G.DEFAULT_COSTS))
        null.sort(key=lambda t: t["entry_ts"])
        for a, b in zip(null, null[1:]):
            self.assertLessEqual(a["exit_ts"], b["entry_ts"])

    def test_null_entry_is_always_a_real_bar_open(self):
        candles = path(500, seed=9)
        real, windows = real_and_windows(candles, EveryN(40))
        donors = [G._geometry(t) for t in real]
        win = windows[("SINGLE", "run")]
        null = G.null_trades_for_group(win["candles"], win["valid"], donors, len(real), random.Random(10), dict(G.DEFAULT_COSTS))
        bar_ts = {R._candle_ts(c) for c in win["candles"]}
        for t in null:
            self.assertIn(t["entry_ts"], bar_ts)
            self.assertEqual(t["entry_ts"] % H, 0)

    def test_costs_are_the_same_as_the_real_arm(self):
        candles = path(500, seed=11)
        real, windows = real_and_windows(candles, EveryN(40))
        donors = [G._geometry(t) for t in real]
        win = windows[("SINGLE", "run")]
        null = G.null_trades_for_group(win["candles"], win["valid"], donors, len(real), random.Random(12), dict(G.DEFAULT_COSTS))
        for t in null:
            self.assertAlmostEqual(t["fees"], 2.0 * R.FEE_RATE, places=12)
            self.assertLess(t["net_return"], t["gross_return"])

    def test_holding_distribution_is_close_to_the_real_one(self):
        candles = path(900, seed=13)
        real, windows = real_and_windows(candles, EveryN(30))
        out = G.random_signal_gate(real, windows, n_random=5, seed=3, costs={})
        real_med = out["real_holding_median_h"]
        null_med = out["null_holding_median_h"]
        self.assertGreater(real_med, 0)
        self.assertGreater(null_med, real_med * 0.2)
        self.assertLess(null_med, real_med * 5.0)

class TestGateResult(unittest.TestCase):
    def test_deterministic_for_a_fixed_seed(self):
        candles = path(600, seed=21)
        real, windows = real_and_windows(candles, EveryN(40))
        a = G.random_signal_gate(real, windows, n_random=25, seed=99, costs={})
        b = G.random_signal_gate(real, windows, n_random=25, seed=99, costs={})
        self.assertEqual(a, b)

    def test_observed_sharpe_is_the_real_sharpe(self):
        candles = path(600, seed=22)
        real, windows = real_and_windows(candles, EveryN(40))
        out = G.random_signal_gate(real, windows, n_random=5, seed=1, costs={})
        self.assertAlmostEqual(out["observed_sharpe"], R._sharpe_per_trade([t["net_return"] for t in real]), places=12)

    def test_p_is_never_zero_and_never_above_one(self):
        candles = path(600, seed=23)
        real, windows = real_and_windows(candles, EveryN(40))
        out = G.random_signal_gate(real, windows, n_random=20, seed=2, costs={})
        self.assertGreaterEqual(out["p_value"], 1.0 / 21.0)
        self.assertLessEqual(out["p_value"], 1.0)

    def test_no_real_trades_means_no_pass(self):
        candles = path(300, seed=24)
        real, windows = real_and_windows(candles, NoTrades())
        out = G.random_signal_gate(real, windows, n_random=10, seed=2, costs={})
        self.assertEqual(out["p_value"], 1.0)
        self.assertEqual(out["n_real_trades"], 0)

    def test_timing_that_carries_information_beats_the_null(self):
        # price rises only right after the bars the strategy picks; random timing should lose
        candles = jump_path()
        real, windows = real_and_windows(candles, EveryN(50, stop_frac=0.01, target_r=1.2))
        self.assertGreater(len(real), 5)
        self.assertGreater(R._sharpe_per_trade([t["net_return"] for t in real]), 0.5)
        out = G.random_signal_gate(real, windows, n_random=200, seed=11, costs={})
        self.assertEqual(out["p_value"], 1.0 / 201.0)

    def test_random_timing_does_not_beat_the_null(self):
        candles = path(900, seed=31, drift=0.0, vol=0.006)
        real, windows = real_and_windows(candles, EveryN(37))
        self.assertGreater(len(real), 10)
        out = G.random_signal_gate(real, windows, n_random=200, seed=12, costs={})
        self.assertGreater(out["p_value"], 0.05)

    def test_median_random_trade_count_equals_the_real_count(self):
        candles = path(700, seed=41)
        real, windows = real_and_windows(candles, EveryN(40))
        out = G.random_signal_gate(real, windows, n_random=10, seed=13, costs={})
        self.assertEqual(out["median_random_trades"], len(real))

class TestFundingStressArm(unittest.TestCase):
    def test_multiplier_stresses_the_real_and_the_null_arm_together(self):
        candles = path(700, seed=61)
        real, windows = real_and_windows(candles, EveryN(40))
        a = G.random_signal_gate(real, windows, n_random=20, seed=5, costs={})
        b = G.random_signal_gate(real, windows, n_random=20, seed=5, costs={}, funding_multiplier=3.0)
        stressed = R.scale_assumed_funding(real, 3.0)
        expected = R._sharpe_per_trade([t["net_return"] for t in stressed])
        self.assertAlmostEqual(b["observed_sharpe"], expected, places=12)
        self.assertNotEqual(b["observed_sharpe"], a["observed_sharpe"])
        self.assertNotEqual(b["null_sharpe_mean"], a["null_sharpe_mean"])   # the null is stressed too
        self.assertEqual(a["n_real_trades"], b["n_real_trades"])
        self.assertEqual(b["funding_multiplier"], 3.0)
        self.assertEqual(a["funding_multiplier"], 1.0)

class TestGateThreshold(unittest.TestCase):
    def test_default_threshold_is_the_recorded_choice(self):
        trades = [{"net_return": 0.01, "funding_source": "real", "period": "judgment"} for _ in range(5)]
        passes = R.evaluate(trades, bootstrap={"p_value": 0.01}, random_test={"p_value": 0.04})
        fails = R.evaluate(trades, bootstrap={"p_value": 0.01}, random_test={"p_value": 0.06})
        self.assertTrue(passes["gates"]["random_signal"]["passed"])
        self.assertFalse(fails["gates"]["random_signal"]["passed"])
        self.assertAlmostEqual(passes["gates"]["random_signal"]["threshold"], 0.05)

    def test_missing_random_test_cannot_pass(self):
        trades = [{"net_return": 0.01, "funding_source": "real", "period": "judgment"}]
        out = R.evaluate(trades)
        self.assertFalse(out["gates"]["random_signal"]["passed"])
        self.assertIsNone(out["gates"]["random_signal"]["value"])

if __name__ == "__main__":
    unittest.main()
