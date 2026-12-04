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

class TestUniverseGate(unittest.TestCase):
    def _two(self):
        a = mk(300, 1); b = mk(300, 2)
        for c in a: c[7] = str(5e6)            # ~120M/day
        for c in b: c[7] = str(5e6)
        for c in b[:150]: c[7] = "1000"          # B illiquid first half, liquid later
        return {"A": a, "B": b}

    def test_gate_blocks_illiquid_then_allows_without_future_peek(self):
        from backtest.runner import make_universe_gate
        d = self._two()
        gb = make_universe_gate(d, "B")
        self.assertFalse(gb(100 * HOUR_MS))      # illiquid in the past, liquid only in the future
        self.assertTrue(gb(200 * HOUR_MS))
        self.assertTrue(make_universe_gate(d, "A")(100 * HOUR_MS))

    def test_trades_only_when_in_universe_and_counted(self):
        from backtest.runner import make_universe_gate
        d = self._two(); st = {}
        tr = run_backtest(d["B"], S(), regime="X", max_holding_hours=2, stats=st,
                          universe_gate=make_universe_gate(d, "B"))
        self.assertTrue(tr)
        self.assertGreater(st["rejected_not_in_universe"], 0)
        self.assertTrue(all(t["entry_ts"] >= 150 * HOUR_MS for t in tr))

class TestTickFloor(unittest.TestCase):
    def test_floor_matches_measured_ada_and_btc(self):
        from backtest.runner import tick_floor_rate
        self.assertAlmostEqual(tick_floor_rate(0.0001, 0.13755) * 1e4, 3.635, places=2)   # measured ADA 3.635 bp
        self.assertAlmostEqual(tick_floor_rate(0.1, 51006.4) * 1e4, 0.0098, places=3)       # measured BTC 0.010 bp
    def test_floor_never_lowers_and_raises_when_larger(self):
        from backtest.runner import _slippage_rate
        c = ["0", "1", "1", "1", "1", "1", "1", "62000000", "1"]
        base = _slippage_rate(c, 0.0)
        self.assertEqual(_slippage_rate(c, 0.0, tick_floor=0.00001), base)
        self.assertAlmostEqual(_slippage_rate(c, 0.0, tick_floor=0.00036), 0.00036)
    def test_floor_applied_in_backtest(self):
        a = run_backtest(mk(60), S(), regime="X", max_holding_hours=2)
        b = run_backtest(mk(60), S(), regime="X", max_holding_hours=2, tick_size=0.05)  # 5bp half-spread at price 100
        self.assertTrue(a and b)
        self.assertGreater(b[0]["entry_price"], a[0]["entry_price"])


class TestWarmup(unittest.TestCase):
    def test_warmup_gives_history_but_no_early_trades(self):
        c = mk(120); seen = []
        class W:
            def signal(self, v, regime):
                seen.append(len(v)); return None
        run_backtest(c, W(), regime="X", start_ts=60 * HOUR_MS, warmup_hours=48)
        self.assertEqual(seen[0], 49)   # candles 12..60 inclusive: 48h warm-up + decision candle
        class S2(S): pass
        tr = run_backtest(c, S2(), regime="X", start_ts=60 * HOUR_MS, warmup_hours=48, max_holding_hours=2)
        self.assertTrue(tr)
        self.assertTrue(all(t["entry_ts"] > 60 * HOUR_MS for t in tr))


class TestEvaluateFixes(unittest.TestCase):
    def test_dsr_is_computed_not_none(self):
        from backtest.runner import _deflated_sharpe_value
        import random
        r = random.Random(1); x = [r.gauss(0.004, 0.02) for _ in range(300)]
        sr = sum(x) / len(x) / (sum((v - sum(x)/len(x))**2 for v in x) / (len(x) - 1)) ** 0.5
        p1 = _deflated_sharpe_value(sr, len(x), 1, returns=x)
        self.assertIsNotNone(p1); self.assertTrue(0 < p1 < 1)
        self.assertIsNone(_deflated_sharpe_value(sr, len(x), 10, returns=x))          # var_sr unknown: no guessing
        p10 = _deflated_sharpe_value(sr, len(x), 10, returns=x, var_sr=0.01)
        self.assertLess(p10, p1)                                                       # more trials deflate
    def test_drawdown_is_ordered_by_time_not_by_symbol(self):
        from backtest.runner import evaluate
        # symbol A trades are early losses then gains; symbol B opposite. Time order: the big losses are NOT consecutive
        tr = [
            {"net_return": -0.20, "entry_ts": 1, "exit_ts": 2, "period": "judgment"},
            {"net_return": 0.25, "entry_ts": 3, "exit_ts": 4, "period": "judgment"},
            {"net_return": -0.20, "entry_ts": 5, "exit_ts": 6, "period": "judgment"},
            {"net_return": 0.25, "entry_ts": 7, "exit_ts": 8, "period": "judgment"},
        ]
        shuffled = [tr[0], tr[2], tr[1], tr[3]]   # per-symbol order would put both losses first
        a = evaluate(tr); b = evaluate(shuffled)
        key = lambda r: (r.get("gate_results") or r.get("gates"))["max_drawdown"]["value"]
        self.assertAlmostEqual(key(a), key(b), places=9)


class TestRandomAndWindowDD(unittest.TestCase):
    def test_random_test_uses_same_run_settings_and_matched_stops(self):
        from backtest.runner import random_signal_test
        c = mk(400)
        res = random_signal_test(c, S(), n_random=10, max_holding_hours=4, run_kwargs={"tick_size": 0.05})
        self.assertGreater(res["n_real_trades"], 5)
        self.assertGreater(res["matched_stop_pct"], 0.005)     # real strategy stop is about 1%, not the old fixed 1% by accident
        self.assertAlmostEqual(res["matched_stop_pct"], 0.01, delta=0.003)
        self.assertGreater(res["median_random_trades"], 0)
        self.assertLess(res["median_random_trades"], 3 * res["n_real_trades"])
    def test_run_kwargs_reach_the_random_arm(self):
        from backtest.runner import random_signal_test
        c = mk(400)
        a = random_signal_test(c, S(), n_random=5, max_holding_hours=4)
        b = random_signal_test(c, S(), n_random=5, max_holding_hours=4, run_kwargs={"tick_size": 5.0})   # huge floor: entries rejected over cap
        self.assertEqual(b["n_real_trades"], 0)
        self.assertGreater(a["n_real_trades"], 0)
    def test_drawdown_is_per_window_max(self):
        from backtest.runner import evaluate
        tr = [{"net_return": -0.10, "entry_ts": i, "exit_ts": i + 1, "period": "tune"} for i in range(1, 4)]
        tr += [{"net_return": 0.01, "entry_ts": 100 + i, "exit_ts": 101 + i, "period": "judgment"} for i in range(5)]
        dd = evaluate(tr)["gate_results"]["max_drawdown"]["value"] if "gate_results" in evaluate(tr) else evaluate(tr)["gates"]["max_drawdown"]["value"]
        self.assertAlmostEqual(dd, 1 - 0.9 ** 3, places=9)


class TestRegimeTag(unittest.TestCase):
    def test_trades_carry_regime(self):
        tr = run_backtest(mk(200), S(), regime=lambda v: "TREND_UP", max_holding_hours=2)
        self.assertTrue(tr); self.assertTrue(all(t["regime"] == "TREND_UP" for t in tr))

if __name__ == "__main__": unittest.main()
