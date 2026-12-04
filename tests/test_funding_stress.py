import random
import unittest

from backtest import runner as R

H = R.HOUR_MS
DAY0 = 1704067200000

def path(n, seed=1, drift=0.0, vol=0.005, quote=2e8):
    rng = random.Random(seed)
    price = 100.0
    out = []
    for i in range(n):
        o = price
        c = o * (1 + rng.gauss(drift, vol))
        out.append([str(DAY0 + i * H), str(o), str(max(o, c) * 1.002), str(min(o, c) * 0.998), str(c), "1", "1", str(quote), "1"])
        price = c
    return out

class EveryN:
    def __init__(self, n=40, stop_frac=0.01, target_r=1.5):
        self.n, self.stop_frac, self.target_r = n, stop_frac, target_r

    def signal(self, visible, regime):
        if len(visible) % self.n:
            return None
        close = float(visible[-1][4])
        stop = close * (1.0 - self.stop_frac)
        return {"side": "long", "stop": stop, "targets": [close + self.target_r * (close - stop)]}

class TestScaleAssumedFunding(unittest.TestCase):
    def test_assumed_trades_are_scaled_and_real_ones_are_not(self):
        trades = [
            {"funding_source": "assumed", "funding_cost": 0.0004, "fees": 0.0011, "gross_return": 0.02, "net_return": 0.0185},
            {"funding_source": "real", "funding_cost": 0.0009, "fees": 0.0011, "gross_return": 0.02, "net_return": 0.0180},
        ]
        out = R.scale_assumed_funding(trades, 3.0)
        self.assertAlmostEqual(out[0]["funding_cost"], 0.0012, places=15)
        self.assertAlmostEqual(out[0]["net_return"], 0.02 - 0.0011 - 0.0012, places=15)
        self.assertAlmostEqual(out[1]["funding_cost"], 0.0009, places=15)
        self.assertAlmostEqual(out[1]["net_return"], trades[1]["net_return"], places=15)

    def test_the_original_trades_are_not_mutated(self):
        trades = [{"funding_source": "assumed", "funding_cost": 0.0004, "fees": 0.0011, "gross_return": 0.02, "net_return": 0.0185}]
        R.scale_assumed_funding(trades, 3.0)
        self.assertAlmostEqual(trades[0]["funding_cost"], 0.0004, places=15)

    def test_scaling_matches_a_real_rerun_at_the_higher_rate(self):
        # the stress must be identical to running the same signals with a 3x assumed rate
        candles = path(900, seed=5)
        base = R.run_backtest(candles, EveryN(40), assumed_rate_per_8h=0.0001, settlements=None)
        three = R.run_backtest(candles, EveryN(40), assumed_rate_per_8h=0.0003, settlements=None)
        scaled = R.scale_assumed_funding(base, 3.0)
        self.assertEqual(len(base), len(three))
        self.assertGreater(len(base), 5)
        for a, b in zip(scaled, three):
            self.assertEqual(a["entry_ts"], b["entry_ts"])
            self.assertAlmostEqual(a["funding_cost"], b["funding_cost"], places=15)
            self.assertAlmostEqual(a["net_return"], b["net_return"], places=15)

    def test_stress_never_improves_a_long_paying_funding(self):
        candles = path(900, seed=6)
        base = R.run_backtest(candles, EveryN(40), assumed_rate_per_8h=0.0001)
        stressed = R.scale_assumed_funding(base, 3.0)
        for a, b in zip(base, stressed):
            self.assertLessEqual(b["net_return"], a["net_return"] + 1e-15)

    def test_one_x_is_a_no_op(self):
        candles = path(400, seed=7)
        base = R.run_backtest(candles, EveryN(40))
        self.assertEqual(base, R.scale_assumed_funding(base, 1.0))

if __name__ == "__main__":
    unittest.main()
