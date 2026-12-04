import inspect, unittest
from tests.test_regime_series import series, H
from tests.test_regime_fast import data
from tools import coin_regime_share as K
from backtest.regime_fast import compute_regime_table_fast

class T(unittest.TestCase):
    def test_shares_sum_to_one_and_match_table(self):
        d = data(420); pc, yr = K.summarize(d, "v2_inputs_based")
        for s, v in pc.items(): self.assertAlmostEqual(sum(v[r] for r in K.REG), 1.0)
        for y, v in yr.items(): self.assertAlmostEqual(sum(v[r] for r in K.REG), 1.0)
        self.assertIn("coin-hours", K.md(pc, yr, "v2"))
    def test_episodes(self):
        self.assertEqual(K.episodes(["A", "T", "T", "A", "T"], "T"), 2)
    def test_no_strategy_imports(self):
        src = inspect.getsource(K)
        for bad in ("strategies", "runner", "pipeline", "okx_client", "urllib", "requests"):
            self.assertNotIn("import " + bad, src); self.assertNotIn("from " + bad, src)
if __name__ == "__main__": unittest.main()
