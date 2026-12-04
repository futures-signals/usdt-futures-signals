"""Gap policy (Appendix A A.17) and the fetch/commit fixes that broke the first dispatch."""
import json, os, random, subprocess, tempfile, unittest
from backtest.pipeline import run_pipeline, IntegrityError
import tools.run_okx_run as E
H = 3600 * 1000

def series(n, seed, q=4e6, start=0):
    r = random.Random(seed); p = 100.0; out = []
    for i in range(n):
        o = p; cl = o * (1 + r.gauss(0.0006, 0.007))
        out.append([str((start + i) * H), str(o), str(max(o, cl) * 1.003), str(min(o, cl) * 0.997), str(cl), "1", "1", str(q), "1"]); p = cl
    return out

def book(n=900, k=8):
    return dict([("BTCUSDT", series(n, 1))] + [("C%02dUSDT" % j, series(n, 10 + j)) for j in range(k)])

PER = {"tune": (300 * H, 500 * H), "validation": (500 * H, 700 * H), "judgment": (700 * H, 900 * H)}

class TestGapPolicy(unittest.TestCase):
    def _run(self, data):
        d = tempfile.mkdtemp()
        return run_pipeline(data, {s: 1e-6 for s in data}, os.path.join(d, "log.json"), periods=PER,
                            allow_real_run=True, bootstrap_iter=50, n_prior_trials=0, warmup_hours=100,
                            require_regime=None, random_draws=5)

    def test_a_hole_above_the_limit_blocks(self):
        data = book()
        del data["C00USDT"][400:400 + 200]
        with self.assertRaises(IntegrityError):
            self._run(data)

    def test_structural_problems_still_block(self):
        data = book()
        data["C01USDT"].append(list(data["C01USDT"][-1]))     # duplicate
        with self.assertRaises(IntegrityError):
            self._run(data)

class TestShortHistorySymbols(unittest.TestCase):
    """BTWUSDT listed 2026-10-22: inside the run window it has no candles at all. No rule may refuse it."""

    def test_empty_and_out_of_window_symbols_do_not_stop_the_run(self):
        H = 3600 * 1000
        data = book()
        data["BTWUSDT"] = series(200, 77, start=int(1767225600000 / H))   # first candle after the window ends
        data["OLDUSDT"] = series(200, 78, start=-5000)                    # everything before the window
        data["EMPTYUSDT"] = []
        d = tempfile.mkdtemp()
        out = run_pipeline(data, {s: 1e-6 for s in data}, os.path.join(d, "log.json"), periods=PER,
                           allow_real_run=True, bootstrap_iter=50, warmup_hours=100, require_regime=None, random_draws=5)
        notes = {x["symbol"]: x["note"] for x in out["survivorship"]["listing"]}
        self.assertEqual(notes["BTWUSDT"], "listed_after_history_start")
        self.assertEqual(notes["EMPTYUSDT"], "no_confirmed_candles")
        self.assertEqual(out["coverage"]["BTWUSDT"]["per_period"]["judgment"], 0)
        self.assertGreater(out["targets"][1.5]["evaluation"]["n_trades"], 0)

class TestFetchFixes(unittest.TestCase):
    def test_tick_map_accepts_the_list_the_api_actually_returns(self):
        items = [{"instId": "BTC-USDT-SWAP", "tickSz": "0.1"}, {"instId": "ETH-USDT-SWAP", "tickSz": "0.01"},
                 {"instId": "SPOT-ONLY", "tickSz": "1"}, "garbage"]
        tick = E.tick_map_from_instruments(items)
        self.assertEqual(tick, {"BTCUSDT": 0.1, "ETHUSDT": 0.01})

    def test_tick_map_accepts_a_wrapped_dict_too(self):
        tick = E.tick_map_from_instruments({"data": [{"instId": "BTC-USDT-SWAP", "tickSz": "0.1"}]})
        self.assertEqual(tick, {"BTCUSDT": 0.1})

    def test_symbols_are_canonicalised_to_one_spelling(self):
        got = E.canonical_symbols(["BTCUSDT", "btc-usdt-swap", "BTC-USDT-SWAP", "ETHUSDT"])
        self.assertEqual(got, ["BTCUSDT", "ETHUSDT"])

    def test_a_bad_symbol_is_refused_before_any_download(self):
        with self.assertRaises(E.GuardError):
            E.canonical_symbols(["BTCUSDT", "NOTACOIN"])

    def test_untracked_data_files_are_not_a_dirty_tree(self):
        with tempfile.TemporaryDirectory() as d:
            subprocess.check_call(["git", "init", "-q"], cwd=d)
            subprocess.check_call(["git", "-c", "user.email=a@b", "-c", "user.name=t", "commit", "--allow-empty", "-q", "-m", "x"], cwd=d)
            head = subprocess.check_output(["git", "-C", d, "rev-parse", "HEAD"]).decode().strip()
            os.makedirs(os.path.join(d, "data", "okx"))
            with open(os.path.join(d, "data", "okx", "candles.json"), "w") as f:
                f.write("{}")
            info = E.check_commit(head, repo_dir=d)
            self.assertTrue(info["clean"])

    def test_a_modified_tracked_file_is_still_dirty(self):
        with tempfile.TemporaryDirectory() as d:
            subprocess.check_call(["git", "init", "-q"], cwd=d)
            with open(os.path.join(d, "code.py"), "w") as f:
                f.write("x = 1\n")
            subprocess.check_call(["git", "-C", d, "add", "code.py"], cwd=d)
            subprocess.check_call(["git", "-c", "user.email=a@b", "-c", "user.name=t", "commit", "-q", "-m", "x"], cwd=d)
            head = subprocess.check_output(["git", "-C", d, "rev-parse", "HEAD"]).decode().strip()
            with open(os.path.join(d, "code.py"), "a") as f:
                f.write("y = 2\n")
            with self.assertRaises(E.GuardError):
                E.check_commit(head, repo_dir=d)

    def test_input_files_are_hashed_into_the_meta(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "candles.json")
            with open(p, "w") as f:
                f.write('{"BTCUSDT": []}')
            h = E.file_hashes({"candles": p})
            self.assertEqual(len(h["candles"]["sha256"]), 64)
            self.assertEqual(h["candles"]["bytes"], len('{"BTCUSDT": []}'))

if __name__ == "__main__":
    unittest.main()

class TestPreflight(unittest.TestCase):
    def test_preflight_passes_on_clean_data(self):
        from tools.preflight import preflight
        data = book()
        ok, lines = preflight(data, {s: 1e-6 for s in data})
        self.assertTrue(ok, "\n".join(lines))

    def test_preflight_fails_on_a_blocking_problem(self):
        from tools.preflight import preflight
        data = book()
        data["C01USDT"].append(list(data["C01USDT"][-1]))     # duplicate bar
        ok, lines = preflight(data, {s: 1e-6 for s in data})
        self.assertFalse(ok)
        self.assertTrue(any(l.startswith("BLOCK C01USDT") for l in lines))

    def test_preflight_fails_on_a_gap_because_18_9_blocks_it(self):
        from tools.preflight import preflight
        data = book()
        del data["C00USDT"][400:406]
        ok, lines = preflight(data, {s: 1e-6 for s in data})
        self.assertFalse(ok)
        self.assertTrue(any(l.startswith("BLOCK C00USDT") for l in lines))

    def test_preflight_fails_without_btcusdt_or_a_tick_size(self):
        from tools.preflight import preflight
        data = book()
        ok, _ = preflight({k: v for k, v in data.items() if k != "BTCUSDT"}, {s: 1e-6 for s in data})
        self.assertFalse(ok)
        ok2, _ = preflight(data, {})
        self.assertFalse(ok2)
