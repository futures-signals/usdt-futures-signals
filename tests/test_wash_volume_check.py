import math, random, unittest, inspect
from tools import wash_volume_check as W
H = 3600 * 1000

def pair(n, seed, wash=False):
    r = random.Random(seed); p = 100.0; ok = []; bi = []
    for i in range(n):
        ret = r.gauss(0, 0.01); o = p; c = o * (1 + ret); p = c
        real = 1e6 * (1 + 40 * abs(ret)) * r.uniform(0.8, 1.2)
        b_q = real * r.uniform(0.9, 1.1)
        o_q = real * r.uniform(0.9, 1.1) * 1.2
        if wash: o_q = 30e6 * r.uniform(0.5, 1.5)   # independent of price movement and of Binance
        row = lambda q: [str(i * H), str(o), str(max(o, c)), str(min(o, c)), str(c), "1", "1", str(q), "1"]
        ok.append(row(o_q)); bi.append(row(b_q))
    return ok, bi

class T(unittest.TestCase):
    def test_stats_helpers(self):
        self.assertAlmostEqual(W.pearson([1, 2, 3, 4], [2, 4, 6, 8]), 1.0); self.assertAlmostEqual(W.spearman([1, 2, 3, 4], [1, 8, 27, 64]), 1.0)
        self.assertAlmostEqual(W.spearman([1, 2, 3], [3, 2, 1]), -1.0); self.assertIsNone(W.pearson([1, 1, 1], [1, 2, 3]))
        self.assertEqual(W.ranks([5, 5, 1]), [2.5, 2.5, 1.0])
    def test_honest_pair_vs_wash_pair(self):
        okx = {}; bin_ = {}
        for k in range(5): okx["H%d" % k], bin_["H%d" % k] = pair(24 * 40, k)
        okx["WASH"], bin_["WASH"] = pair(24 * 40, 99, wash=True)
        res = W.run(okx, bin_)
        self.assertGreater(res["H0"]["vol_corr"], 0.8); self.assertLess(res["WASH"]["vol_corr"], 0.3)
        self.assertGreater(res["H0"]["rho_okx"], 0.5); self.assertLess(abs(res["WASH"]["rho_okx"]), 0.2)
        self.assertGreater(res["WASH"]["ratio_med"], 10 * res["H0"]["ratio_med"])
        self.assertEqual(res["WASH"]["ratio_med_rank"], 100.0); self.assertEqual(res["WASH"]["rho_gap_rank"], 100.0)
        self.assertIn("WASH", W.md(res))
    def test_no_strategy_or_network_imports(self):
        src = inspect.getsource(W)
        for bad in ("strategies", "runner", "pipeline", "okx_client", "urllib", "requests"):
            self.assertNotIn("import " + bad, src); self.assertNotIn("from " + bad, src)
if __name__ == "__main__": unittest.main()
