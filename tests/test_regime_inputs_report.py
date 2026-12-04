import unittest, inspect
from tests.test_regime_series import series, H
from tests.test_regime_fast import data
from tools import regime_inputs_report as R
from backtest.regime_series import compute_regime_table
from regime import classifier as C

class T(unittest.TestCase):
    def test_regime_and_inputs_match_existing_pipeline(self):
        d = data(420); rows = R.collect(d)
        tbl = compute_regime_table(d, [r["ts"] for r in rows])["__market__"]
        for r in rows: self.assertEqual(tbl.get(r["ts"]), r["regime"], r["ts"])
        # slope equals classifier slope on the prefix
        r = rows[100]; j = (r["ts"] // H) - 1
        cs = d["BTCUSDT"][:j + 1]
        cl = [float(c[4]) for c in cs]; hi = [float(c[2]) for c in cs]; lo = [float(c[3]) for c in cs]
        e = C.ema_series(cl, 50); a = C.calc_atr_series(hi, lo, cl, 14)
        self.assertAlmostEqual(r["slope"], C.calc_ema_slope(e, a, 20, j), places=12)
    def test_report_contains_no_strategy_outputs_and_renders(self):
        rep = R.build_report(R.collect(data(420))); md = R.to_markdown(rep)
        for bad in ("pnl", "profit", "sharpe", "win rate", "drawdown", "entry", "stop"):
            self.assertNotIn(bad, md.lower())
        self.assertGreater(rep["hours"], 100); self.assertIn("share", md)
    def test_no_network_or_strategy_imports(self):
        src = inspect.getsource(R)
        for bad in ("okx_client", "strategies", "requests", "urllib", "pipeline", "runner"):
            self.assertNotIn("import " + bad, src); self.assertNotIn("from " + bad, src)
    def test_future_invariance(self):
        d = data(420); a = R.collect(d, end=380 * H)
        b = R.collect({k: v[:380] for k, v in d.items()}, end=380 * H)
        self.assertEqual(a, b)
    def test_percentile_basic(self):
        self.assertEqual(R.pct([1, 2, 3, 4, 5], 50), 3); self.assertIsNone(R.pct([], 50))
if __name__ == "__main__": unittest.main()
