import random, time, unittest
from backtest.regime_series import compute_regime_table
from backtest.regime_fast import compute_regime_table_fast
from tests.test_regime_series import series, H

def data(n, k=4, seed0=1):
    d = {"BTCUSDT": series(n, seed0)}
    for j in range(k): d["C%dUSDT" % j] = series(n, seed0 + 1 + j, drift=0.0003 * (j + 1))
    return d

class T(unittest.TestCase):
    def test_equals_windowed_when_history_under_window(self):
        d = data(420); times = [t * H for t in range(255, 415, 2)]
        a = compute_regime_table(d, times); b = compute_regime_table_fast(d, times)
        self.assertEqual(a, b)
        vals = {v for s in b.values() for v in s.values()}
        self.assertTrue(len(vals) >= 2, vals)
    def test_future_truncation_invariance(self):
        d = data(400); times = [t * H for t in range(260, 395, 3)]
        full = compute_regime_table_fast(d, times)
        tr = compute_regime_table_fast({k: v[:330] for k, v in d.items()}, [t for t in times if t <= 330 * H])
        for s in d:
            for t in times:
                if t <= 330 * H: self.assertEqual(full[s].get(t), tr[s].get(t), (s, t))
    def test_long_history_agreement_and_speed(self):
        d = data(1500, k=6); times = [t * H for t in range(700, 1490, 1)]
        t0 = time.time(); a = compute_regime_table(d, times[::10]); ta = time.time() - t0
        t0 = time.time(); b = compute_regime_table_fast(d, times[::10]); tb = time.time() - t0
        n = same = 0
        for s in a:
            for t, v in a[s].items():
                n += 1; same += (b[s].get(t) == v)
        print("long-history agreement %.4f over %d cells; windowed %.1fs fast %.1fs" % (same / n, n, ta, tb))
        self.assertGreater(same / n, 0.97)
        self.assertLess(tb, ta)
class V(unittest.TestCase):
    def test_v2_matches_patched_classifier(self):
        from regime import classifier as C
        d = {"BTCUSDT": series(420, 1, drift=0.002)}
        for j in range(4): d["C%dUSDT" % j] = series(420, 2 + j, drift=0.002)
        times = [t * H for t in range(255, 415, 2)]
        old = dict(C.CONFIG)
        try:
            C.CONFIG["EMA_SLOPE_TREND"] = 0.10; C.CONFIG["BREADTH_EXTREME_HIGH"] = 1e9
            a = compute_regime_table(d, times)
        finally:
            C.CONFIG.clear(); C.CONFIG.update(old)
        b = compute_regime_table_fast(d, times, variant={"EMA_SLOPE_TREND": 0.10, "BREADTH_EXTREME_HIGH": None})
        self.assertEqual(a, b)
        v = {x for s in b.values() for x in s.values()}
        self.assertTrue(v & {"TREND_UP", "TREND_DOWN"}, v)
        base = compute_regime_table_fast(d, times)
        self.assertNotEqual(base, b)
    def test_min_universe_makes_breadth_unknown_and_future_invariant(self):
        d = data(420, k=4); times = [t * H for t in range(255, 415, 2)]
        m = compute_regime_table_fast(d, times, variant={"MIN_BREADTH_UNIVERSE": 15})
        # only 5 coins -> breadth never known -> never TREND (RANGE or NO_TRADE only)
        self.assertFalse({x for s in m.values() for x in s.values()} & {"TREND_UP", "TREND_DOWN"})
        full = compute_regime_table_fast(d, times, variant="v2_inputs_based")
        tr = compute_regime_table_fast({k: v[:330] for k, v in d.items()}, [t for t in times if t <= 330 * H], variant="v2_inputs_based")
        for s in d:
            for t in times:
                if t <= 330 * H: self.assertEqual(full[s].get(t), tr[s].get(t))
if __name__ == "__main__": unittest.main()
