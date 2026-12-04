import json, os, random, tempfile, unittest
from backtest.pipeline import run_pipeline, IntegrityError
H = 3600 * 1000

def series(n, seed, q=4e6, drift=0.0006, start=0):
    r = random.Random(seed); p = 100.0; out = []
    for i in range(n):
        o = p; cl = o * (1 + r.gauss(drift, 0.007))
        out.append([str((start + i) * H), str(o), str(max(o, cl) * 1.003), str(min(o, cl) * 0.997), str(cl), "1", "1", str(q), "1"]); p = cl
    return out

def data(n=900, k=22):
    # common market factor (strong up-trend phases) + idiosyncratic noise, so breadth and trend regimes can occur
    rm = random.Random(99)
    mkt = [(0.0030 if (i // 200) % 2 == 0 else -0.0005) + rm.gauss(0, 0.004) for i in range(n)]
    out = {}
    names = ["BTCUSDT"] + ["C%02dUSDT" % j for j in range(k - 1)]
    for j, s in enumerate(names):
        r = random.Random(100 + j); p = 100.0; cs = []
        for i in range(n):
            o = p; cl = o * (1 + mkt[i] + r.gauss(0, 0.012))
            cs.append([str(i * H), str(o), str(max(o, cl) * 1.003), str(min(o, cl) * 0.997), str(cl), "1", "1", str(4e6), "1"]); p = cl
        out[s] = cs
    return out

PER = {"tune": (300 * H, 500 * H), "validation": (500 * H, 700 * H), "judgment": (700 * H, 900 * H)}
TICK = {s: 1e-6 for s in ["BTCUSDT"] + ["C%02dUSDT" % j for j in range(21)]}

class T(unittest.TestCase):
    def test_refuses_without_permission(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(PermissionError):
                run_pipeline(data(300, 5), TICK, os.path.join(d, "log.json"), periods=PER)
    def test_integrity_blocks_run(self):
        d = data(300, 5); d["C01USDT"].append(list(d["C01USDT"][-1]))   # duplicate bar
        with tempfile.TemporaryDirectory() as t:
            with self.assertRaises(IntegrityError):
                run_pipeline(d, TICK, os.path.join(t, "log.json"), periods=PER, allow_real_run=True)
    def test_end_to_end_synthetic(self):
        with tempfile.TemporaryDirectory() as t:
            log = os.path.join(t, "log.json")
            out = run_pipeline(data(), TICK, log, periods=PER, allow_real_run=True, bootstrap_iter=200, n_prior_trials=2, warmup_hours=100, require_regime=None, random_draws=20)   # None: wiring test only, the regime gate is covered elsewhere
            with open(log) as f:
                entries = json.load(f)
            trial_entries = [e for e in entries if e.get("counts_as_trial", True) is not False]
            stress_entries = [e for e in entries if e.get("kind") == "funding_stress"]
            self.assertEqual(len(trial_entries), 3)                   # one logged trial per target R
            self.assertEqual(len(stress_entries), 3)                  # 3 targets x 1 stress multiplier
            self.assertTrue(all(e["counts_as_trial"] is False for e in stress_entries))
            self.assertEqual(out["n_trials"], 5)                      # 2 prior + 3; stress runs never add to N
            self.assertEqual(out["funding_stress"], [1.0, 3.0])
            self.assertEqual(set(out["targets"]), {1.5, 2.0, 3.0})
            for r, v in out["targets"].items():
                self.assertIn(v["evaluation"]["verdict"], ("PASS", "FAIL"))
                # PREREG 10.4 gate is wired: it reports a real p-value from the matched null, pass or fail
                self.assertIsNotNone(v["evaluation"]["gates"]["random_signal"]["value"])
                self.assertIn("p_value", v["random_test"])
                self.assertEqual(v["random_test"]["n_real_trades"], v["evaluation"]["n_trades"])
                # assumed-funding stress (PREREG 10.8): reported next to the base, never counted in N
                self.assertIn("3.0x", v["funding_stress"])
                self.assertFalse(v["funding_stress"]["3.0x"]["counts_as_trial"])
                self.assertLessEqual(v["funding_stress"]["3.0x"]["evaluation"]["total_net"], v["evaluation"]["total_net"] + 1e-12)
                self.assertIn(v["verdict_all_stress"], ("PASS", "FAIL"))
                self.assertEqual(len(v["blocks"]), 6)
            self.assertIn("R1.5", out["correlation"])
            self.assertTrue(out["wording"].startswith(("passed", "did not")))
            self.assertTrue(any(v["evaluation"]["n_trades"] > 0 for v in out["targets"].values()))
if __name__ == "__main__": unittest.main()
