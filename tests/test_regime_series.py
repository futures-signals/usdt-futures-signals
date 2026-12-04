import random, unittest
from backtest.regime_series import compute_regime_table, make_regime_fn
H = 3600 * 1000

def series(n, seed, drift=0.0005):
    r = random.Random(seed); p = 100.0; out = []
    for i in range(n):
        o = p; cl = o * (1 + r.gauss(drift, 0.006))
        out.append([str(i * H), str(o), str(max(o, cl) * 1.002), str(min(o, cl) * 0.998), str(cl), "1", "1", str(4e6), "1"]); p = cl
    return out

class T(unittest.TestCase):
    def data(self, n=330):
        return {"BTCUSDT": series(n, 1), "ETHUSDT": series(n, 2), "SOLUSDT": series(n, 3)}
    def test_future_truncation_invariance(self):
        d = self.data(); times = [t * H for t in range(280, 320, 3)]
        full = compute_regime_table(d, times)
        cut = 300
        tr = compute_regime_table({k: v[:cut] for k, v in d.items()}, [t for t in times if t <= cut * H])
        for s in d:
            for t in times:
                if t <= cut * H:
                    self.assertEqual(full[s].get(t), tr[s].get(t), (s, t))
        self.assertTrue(any(v != "NO_TRADE" for v in full["ETHUSDT"].values()))
    def test_mutating_future_changes_nothing(self):
        d = self.data(); t = 300 * H
        base = compute_regime_table(d, [t])
        m = {k: [list(c) for c in v] for k, v in d.items()}
        for v in m.values():
            for c in v[300:]: c[4] = c[2] = c[3] = c[1] = "9999"
        self.assertEqual(base, compute_regime_table(m, [t]))
    def test_no_state_file_written_and_fn_unknown_is_no_trade(self):
        import os
        d = self.data(); tbl = compute_regime_table(d, [300 * H])
        self.assertFalse(os.path.exists("regime_state_scanner.json") or os.path.exists("regime_state_backtest.json"))
        self.assertEqual(make_regime_fn(tbl, "ETHUSDT")(d["ETHUSDT"][:10]), "NO_TRADE")
        self.assertIn(make_regime_fn(tbl, "ETHUSDT")(d["ETHUSDT"][:300]), ("TREND_UP", "TREND_DOWN", "RANGE", "NO_TRADE"))
if __name__ == "__main__": unittest.main()
