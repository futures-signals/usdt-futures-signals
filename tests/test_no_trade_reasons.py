import inspect, unittest
from tests.test_regime_series import series, H
from tests.test_regime_fast import data
from tools import no_trade_reasons as K
from backtest.regime_fast import compute_regime_table_fast

class T(unittest.TestCase):
    def test_reasons_do_not_change_labels_and_cover_every_no_trade(self):
        d = data(420); times = [t * H for t in range(100, 415)]
        why = {}
        a = compute_regime_table_fast(d, times, variant="v2_inputs_based", reasons_out=why)
        b = compute_regime_table_fast(d, times, variant="v2_inputs_based")
        self.assertEqual(a, b)
        for s, m in a.items():
            for t, lab in m.items():
                c = K.cause(lab, why[s][t])
                self.assertEqual(c is None, lab != "NO_TRADE")
                if c: self.assertIn(c, K.CAUSES if s != "__market__" else K.MARKET_CAUSES, (s, t, why[s][t]))
    def test_counts_add_up(self):
        d = data(420); pc, py, mk, mn = K.summarize(d, "v2_inputs_based")
        for s, v in pc.items(): self.assertEqual(v["no_trade"], sum(v[c] for c in K.CAUSES))
        self.assertEqual(mn, sum(mk.values()))
        self.assertIn("NO_TRADE causes", K.md(pc, py, mk, mn, "v2"))
    def test_turnover_floor_cause_when_turnover_tiny(self):
        d = data(420)
        thin = [list(c) for c in d["C0USDT"]]
        for c in thin: c[7] = "1000.0"
        d["C0USDT"] = thin
        pc, _, _, _ = K.summarize(d, "v2_inputs_based")
        self.assertGreater(pc["C0USDT"]["turnover_below_floor"], 0)
    def test_no_strategy_imports(self):
        src = inspect.getsource(K)
        for bad in ("strategies", "runner", "pipeline", "okx_client", "urllib", "requests"):
            self.assertNotIn("import " + bad, src); self.assertNotIn("from " + bad, src)
if __name__ == "__main__": unittest.main()
