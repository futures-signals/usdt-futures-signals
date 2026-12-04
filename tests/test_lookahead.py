import random, unittest
from backtest.runner import run_backtest, HOUR_MS

def mk(n, seed=1):
    r = random.Random(seed); p = 100.0; out = []
    for i in range(n):
        o = p; c = o * (1 + r.gauss(0, 0.004))
        h = max(o, c) * (1 + abs(r.gauss(0, 0.002))); l = min(o, c) * (1 - abs(r.gauss(0, 0.002)))
        out.append([str(i * HOUR_MS), str(o), str(h), str(l), str(c), "1", "1", str(80e6 + r.random() * 1e8), "1"])
        p = c
    return out

class S:
    def signal(self, visible, regime):
        if len(visible) < 5: return None
        c = float(visible[-1][4]); prev = float(visible[-2][4])
        if c > prev:
            return {"side": "long", "stop": c * 0.99, "targets": [c * 1.015]}
        return None

class TestLookahead(unittest.TestCase):
    def test_future_truncation_invariance(self):
        full = mk(300)
        base = run_backtest(full, S(), regime="X", max_holding_hours=6)
        trades = base["trades"] if isinstance(base, dict) else base
        # trades whose exit is before cutoff must be identical on truncated data
        cut = 200
        tr = run_backtest(full[:cut], S(), regime="X", max_holding_hours=6)
        tr = tr["trades"] if isinstance(tr, dict) else tr
        def key(t): return (t.get("entry_ts"), t.get("side"), round(t.get("entry_price", 0), 8))
        early_full = {key(t) for t in trades if t.get("exit_ts", 1e18) < (cut - 8) * HOUR_MS}
        early_trunc = {key(t) for t in tr if t.get("exit_ts", 1e18) < (cut - 8) * HOUR_MS}
        self.assertEqual(early_full, early_trunc)
        self.assertTrue(len(early_full) > 5)

    def test_entry_price_independent_of_entry_candle_turnover(self):
        a = mk(60); b = [list(c) for c in a]
        for c in b: c[7] = "1000000"
        # change turnover only from index 20 on, so prior-median history differs only for trades after 20; compare entries before that
        for i in range(20): b[i][7] = a[i][7]
        ta = run_backtest(a, S(), regime="X", max_holding_hours=2); tb = run_backtest(b, S(), regime="X", max_holding_hours=2)
        ta = ta["trades"] if isinstance(ta, dict) else ta
        tb = tb["trades"] if isinstance(tb, dict) else tb
        ea = {t["entry_ts"]: t["entry_price"] for t in ta if t["entry_ts"] <= 20 * HOUR_MS}
        eb = {t["entry_ts"]: t["entry_price"] for t in tb if t["entry_ts"] <= 20 * HOUR_MS}
        self.assertTrue(len(ea) >= 1)
        self.assertEqual(ea, eb)

    def test_no_overlapping_trades(self):
        tr = run_backtest(mk(300), S(), regime="X", max_holding_hours=6)
        tr = sorted(tr, key=lambda t: t["entry_ts"])
        for p, n in zip(tr, tr[1:]):
            self.assertGreaterEqual(n["entry_ts"], p["exit_ts"])

    def test_stop_exit_pays_slippage(self):
        c = mk(40)
        for x in c[20:]: x[2] = x[3] = x[1] = x[4] = "100"
        class T:
            def signal(self, v, regime):
                if len(v) == 15: return {"side": "long", "stop": 99.0, "targets": [150.0]}
        c[16][3] = "98"; c[16][4] = "99"
        tr = run_backtest(c, T(), regime="X", slippage_multiplier=1.0)
        stops = [t for t in tr if t["exit_reason"] == "stop"]
        self.assertTrue(stops)
        self.assertLess(stops[0]["exit_price"], 99.0)

    def test_cap_rejects_and_counts(self):
        c = mk(60)
        for x in c: x[7] = "1000"      # tiny turnover, impact huge
        st = {}
        tr = run_backtest(c, S(), regime="X", stats=st, trade_size_usd=1e6)
        self.assertEqual(tr, [])
        self.assertGreater(st["rejected_slippage_cap"], 0)

    def test_regime_callable_gets_only_visible(self):
        seen = []
        def reg(v):
            seen.append(int(v[-1][0])); return "TREND"
        run_backtest(mk(40), S(), regime=reg)
        self.assertTrue(seen)
        self.assertEqual(seen, sorted(seen))

class TestSharpe(unittest.TestCase):
    def test_sample_stdev_used(self):
        from backtest.runner import _sharpe_per_trade
        r = [0.01, 0.03, -0.01, 0.02]
        import statistics
        self.assertAlmostEqual(_sharpe_per_trade(r), statistics.mean(r) / statistics.stdev(r))
        self.assertLess(_sharpe_per_trade(r), statistics.mean(r) / statistics.pstdev(r))
if __name__ == "__main__": unittest.main()
