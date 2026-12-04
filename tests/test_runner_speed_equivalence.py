import json, os, random, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from backtest.runner import run_backtest, _closed_candles_up_to, _candle_ts, HOUR_MS
from strategies.breakout_retest import BreakoutRetestLong, atr
HERE = os.path.dirname(__file__)

def mk(seed, n=1200):
    r = random.Random(seed); p = 100.0; cs = []
    for i in range(n):
        o = p; c = o * (1 + r.gauss(0.0003, 0.007)); p = c
        cs.append([str(i * HOUR_MS), str(o), str(max(o, c) * (1 + abs(r.gauss(0, 0.002)))), str(min(o, c) * (1 - abs(r.gauss(0, 0.002)))), str(c), "1", "1", str(5e6 * (1 + r.random())), "1"])
    return cs

class T(unittest.TestCase):
    def test_trades_identical_to_pre_optimisation_golden_file(self):
        gold = json.load(open(os.path.join(HERE, "golden_runner_trades.json")))   # produced by the slow O(n^2) version before the change
        for seed in (1, 2, 3):
            for tr in (1.5, 3.0):
                t = run_backtest(mk(seed), BreakoutRetestLong(require_regime=None, target_r=tr), tick_size=1e-6, warmup_hours=240, start_ts=240 * HOUR_MS)
                self.assertEqual(json.loads(json.dumps(t, sort_keys=True)), gold["%d_%s" % (seed, tr)])
    def test_visible_slice_equals_old_filter_including_unconfirmed_rows(self):
        cs = mk(5, 300); cs[100][8] = "0"; cs[200][8] = "0"
        sc = sorted([c for c in cs if c[8] == "1"], key=_candle_ts)
        for idx in range(0, len(sc), 7):
            t = _candle_ts(sc[idx])
            old = [c for c in _closed_candles_up_to(sc, t + HOUR_MS) if _candle_ts(c) <= t]
            self.assertEqual(old, sc[:idx + 1])
    def test_incremental_atr_is_bit_identical_and_resets_on_other_series(self):
        s = BreakoutRetestLong(require_regime=None); a = mk(7, 400); b = mk(8, 400)
        for n in list(range(16, 400, 3)) + [399, 399]:
            self.assertEqual(s._atr_inc(a[:n]), atr(a[:n]))
        for n in (20, 50, 399):
            self.assertEqual(s._atr_inc(b[:n]), atr(b[:n]))   # different series: cache must not be reused
        self.assertEqual(s._atr_inc(a[10:200]), atr(a[10:200]))   # different first candle
        self.assertIsNone(s._atr_inc(a[:10]))
    def test_nine_thousand_candles_run_in_seconds(self):
        import time
        t0 = time.time(); run_backtest(mk(9, 9000), BreakoutRetestLong(require_regime=None), tick_size=1e-6)
        self.assertLess(time.time() - t0, 30)
if __name__ == "__main__": unittest.main()
