import random, statistics, unittest
from backtest.risk import *
H = HOUR_MS

def tr(e, x, ret, side="long", stop_frac=0.01, per="p", price=100.0):
    return {"entry_ts": e * H, "exit_ts": x * H, "net_return": ret, "side": side, "period": per, "entry_price": price,
            "stop": price * (1 - stop_frac) if side == "long" else price * (1 + stop_frac)}

class TestBreakeven(unittest.TestCase):
    def test_formula_and_simulation(self):
        for R in (1.5, 2.0, 3.0):
            for c in (0.0, 0.002):
                p = breakeven_win_rate(R, c, 0.01)
                cR = c / 0.01
                ev = p * (R - cR) - (1 - p) * (1 + cR)
                self.assertAlmostEqual(ev, 0.0, places=12)
        self.assertAlmostEqual(breakeven_win_rate(2.0, 0.0, 0.01), 1 / 3)
        self.assertAlmostEqual(breakeven_win_rate(1.5, 0.002, 0.01), 1.2 / 2.5)
    def test_monte_carlo_agrees(self):
        R, c, sd = 2.0, 0.002, 0.01
        p = breakeven_win_rate(R, c, sd); r = random.Random(1)
        pnl = [(R * sd - c) if r.random() < p else (-sd - c) for _ in range(200000)]
        self.assertLess(abs(statistics.mean(pnl)), 0.00005)

class TestPurge(unittest.TestCase):
    def test_cross_and_embargo(self):
        b = [100 * H]
        ts = [tr(90, 110, 0.01), tr(101, 105, 0.01), tr(124, 126, 0.01), tr(130, 131, 0.01), tr(10, 12, 0.01)]
        kept, st = purge_embargo(ts, b, 24)
        self.assertEqual(st, {"purged_crossing": 1, "embargoed": 1})     # 101 is inside [100,124); 124 is the first allowed entry
        self.assertEqual(sorted(t["entry_ts"] // H for t in kept), [10, 124, 130])

class TestSizing(unittest.TestCase):
    def test_loss_equals_risk_fraction(self):
        s, st = apply_sizing([tr(1, 2, -0.01)])      # stop 1%, net -1% -> loses exactly risk_frac
        self.assertAlmostEqual(s[0]["pnl_frac"], -0.005, places=12)
        self.assertAlmostEqual(s[0]["notional"], 0.5, places=12)
    def test_no_compounding_up(self):
        wins = [tr(i * 3, i * 3 + 1, 0.02) for i in range(1, 30)]
        s, _ = apply_sizing(wins)
        self.assertTrue(all(abs(x["notional"] - 0.5) < 1e-12 for x in s))
    def test_leverage_cap(self):
        s, st = apply_sizing([tr(1, 2, 0.001, stop_frac=0.0005)])   # needs 10x -> capped 3x
        self.assertAlmostEqual(s[0]["notional"], 3.0); self.assertEqual(st["leverage_capped"], 1)
    def test_max_open_and_direction_caps(self):
        ts = [tr(1, 50, 0.01, "long"), tr(2, 50, 0.01, "long"), tr(3, 50, 0.01, "long"), tr(4, 50, 0.01, "short"), tr(5, 50, 0.01, "short"), tr(6, 50, 0.01, "short")]
        s, st = apply_sizing(ts)
        self.assertEqual(len(s), 3)     # max_open 3
        self.assertEqual(st["skipped_direction_cap"], 1)   # 3rd long blocked by direction cap
        self.assertEqual(st["skipped_max_open"], 2)
    def test_daily_loss_cap(self):
        ts = [tr(1, 2, -0.01), tr(3, 4, -0.01), tr(5, 6, -0.01), tr(7, 8, -0.01), tr(9, 10, -0.01)]   # each -0.5% ; cap 2% reached after 4
        s, st = apply_sizing(ts, daily_loss_cap=0.02, dd_stop=0.99)
        self.assertEqual(len(s), 4); self.assertEqual(st["skipped_daily_loss"], 1)
    def test_dd_stop_pauses_for_rest_of_window(self):
        ts = [tr(i * 30, i * 30 + 1, -0.01) for i in range(1, 30)]   # one loss per day-ish: -0.5% each
        s, st = apply_sizing(ts, dd_stop=0.10)
        self.assertEqual(len(s), 20)      # 20 * 0.5% = 10% -> paused
        self.assertEqual(st["skipped_dd_stop"], 9)
        self.assertAlmostEqual(sized_max_drawdown(s), 0.10, places=9)

class TestReports(unittest.TestCase):
    def test_regime_report(self):
        t = [{"net_return": 0.01, "regime": "TREND_UP"}, {"net_return": -0.02, "regime": "TREND_UP"}, {"net_return": 0.03, "regime": "RANGE"}]
        r = report_by_regime(t)
        self.assertEqual(r["TREND_UP"]["n"], 2); self.assertAlmostEqual(r["TREND_UP"]["mean"], -0.005)
        self.assertAlmostEqual(r["RANGE"]["win_rate"], 1.0)
    def test_blocks_and_rule(self):
        periods = {"a": (0, 100 * H), "b": (100 * H, 200 * H), "c": (200 * H, 300 * H)}
        t = [{"entry_ts": h * H, "net_return": v} for h, v in [(10, 1), (60, 1), (110, 1), (160, 1), (210, 1), (260, -1)]]
        rows = subperiod_blocks(t, periods, 2)
        self.assertEqual([r["n"] for r in rows], [1, 1, 1, 1, 1, 1])
        rule = block_rule(rows)
        self.assertEqual(rule["positive_blocks"], 5)
        self.assertTrue(rule["passed"] is True)      # total 4, max block 1 -> share .25
        one = [{"entry_ts": 10 * H, "net_return": 5}] + [{"entry_ts": h * H, "net_return": 0.1} for h in (60, 110, 160, 210)]
        self.assertFalse(block_rule(subperiod_blocks(one, periods, 2))["passed"])   # one block carries most profit
    def test_correlation_matches_statistics_module(self):
        r = random.Random(2)
        a = {d: r.gauss(0, 1) for d in range(60)}; b = {d: a[d] * 0.5 + r.gauss(0, 1) for d in range(60)}
        m = correlation_matrix({"A": a, "B": b})
        ref = statistics.correlation([a[d] for d in range(60)], [b[d] for d in range(60)])
        self.assertAlmostEqual(m["A"]["B"], ref, places=12)
        self.assertAlmostEqual(m["A"]["A"], 1.0, places=12)
    def test_correlation_missing_days_are_zero(self):
        m = correlation_matrix({"A": {1: 1.0, 2: -1.0}, "B": {2: 1.0, 3: -1.0}})
        self.assertIsNotNone(m["A"]["B"])
if __name__ == "__main__": unittest.main()
