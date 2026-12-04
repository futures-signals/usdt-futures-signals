import argparse
import json
import os
import random
import subprocess
import tempfile
import unittest

import tools.run_okx_run as E

H = 3600 * 1000
P0 = 1735689600000          # 2025-01-01T00:00:00Z, the frozen judgment year
PERIODS = {"tune": (P0, P0 + 400 * H), "validation": (P0 + 400 * H, P0 + 600 * H), "judgment": (P0 + 600 * H, P0 + 800 * H)}

def series(n, seed, start=P0 - 60 * 24 * H):
    rng = random.Random(seed)
    price = 100.0
    out = []
    for i in range(n):
        o = price
        c = o * (1 + rng.gauss(0.0004, 0.006))
        out.append([str(start + i * H), str(o), str(max(o, c) * 1.002), str(min(o, c) * 0.998), str(c), "1", "1", str(4e6), "1"])
        price = c
    return out

def book(n=1600, k=5):
    out = {"BTCUSDT": series(n, 1)}
    for j in range(k):
        out["C%02dUSDT" % j] = series(n, 10 + j)
    return out

def write_json(path, obj):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f)
    return path

class TestGuards(unittest.TestCase):
    def test_refuses_without_the_owners_go(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(E.GuardError):
                E.run_real(book(50, 1), {"BTCUSDT": 1e-6}, d, "abc123", confirm=False)

    def test_refuses_without_a_commit(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(E.GuardError):
                E.run_real(book(50, 1), {"BTCUSDT": 1e-6}, d, "", confirm=True)

    def test_refuses_a_wrong_judgment_year(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(E.GuardError):
                E.run_real(book(50, 1), {"BTCUSDT": 1e-6}, d, "abc123", judgment_year=2024, confirm=True)

    def test_ledger_blocks_a_second_completed_judgment_run(self):
        with tempfile.TemporaryDirectory() as d:
            ledger = os.path.join(d, "ledger.json")
            E.append_ledger(ledger, {"run_id": "r1", "status": "completed", "commit": "abc", "judgment_year": 2025})
            with self.assertRaises(E.GuardError):
                E.ledger_guard(ledger, 2025)

    def test_ledger_ignores_a_failed_run(self):
        with tempfile.TemporaryDirectory() as d:
            ledger = os.path.join(d, "ledger.json")
            E.append_ledger(ledger, {"run_id": "r1", "status": "failed", "commit": "abc", "judgment_year": 2025})
            self.assertEqual(len(E.ledger_guard(ledger, 2025)), 1)

    def test_unreadable_ledger_is_refused_not_ignored(self):
        with tempfile.TemporaryDirectory() as d:
            ledger = os.path.join(d, "ledger.json")
            with open(ledger, "w") as f:
                f.write("{not json")
            with self.assertRaises(E.GuardError):
                E.ledger_guard(ledger, 2025)

    def test_dirty_tree_is_refused(self):
        # untracked files are inputs (data/okx), not dirt: the tree is dirty only when a TRACKED file changed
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

    def test_commit_must_match_git_head(self):
        with tempfile.TemporaryDirectory() as d:
            subprocess.check_call(["git", "init", "-q"], cwd=d)
            subprocess.check_call(["git", "-c", "user.email=a@b", "-c", "user.name=t", "commit", "--allow-empty", "-q", "-m", "x"], cwd=d)
            with self.assertRaises(E.GuardError):
                E.check_commit("0000000000000000000000000000000000000000", repo_dir=d)

    def test_clean_tree_with_matching_commit_passes(self):
        with tempfile.TemporaryDirectory() as d:
            subprocess.check_call(["git", "init", "-q"], cwd=d)
            subprocess.check_call(["git", "-c", "user.email=a@b", "-c", "user.name=t", "commit", "--allow-empty", "-q", "-m", "x"], cwd=d)
            head = subprocess.check_output(["git", "-C", d, "rev-parse", "HEAD"]).decode().strip()
            info = E.check_commit(head, repo_dir=d)
            self.assertTrue(info["checked"])
            self.assertTrue(info["clean"])

class TestEndToEnd(unittest.TestCase):
    def test_writes_results_summary_and_ledger_then_refuses_a_second_run(self):
        data = book()
        tick = {s: 1e-6 for s in data}
        old = E.PERIODS
        E.PERIODS = PERIODS
        try:
            with tempfile.TemporaryDirectory() as d:
                out_dir = os.path.join(d, "run")
                ledger = os.path.join(d, "ledger.json")
                out, meta = E.run_real(data, tick, out_dir, "abc123", trial_log_path=os.path.join(d, "trials.json"),
                                       ledger_path=ledger, repo_dir=os.path.join(d, "not-a-repo"),
                                       bootstrap_iter=50, random_draws=5, confirm=True)
                self.assertTrue(os.path.exists(os.path.join(out_dir, "results.json")))
                with open(os.path.join(out_dir, "summary.md"), encoding="utf-8") as f:
                    summary = f.read()
                self.assertIn("Commit: `abc123`", summary)
                self.assertIn("verdict 3x", summary)
                self.assertIn("not yet proven", summary)
                with open(ledger, encoding="utf-8") as f:
                    entries = json.load(f)
                self.assertEqual(len(entries), 1)
                self.assertEqual(entries[0]["status"], "completed")
                self.assertEqual(entries[0]["commit"], "abc123")
                self.assertEqual(entries[0]["judgment_year"], 2025)
                with open(os.path.join(out_dir, "results.json"), encoding="utf-8") as f:
                    payload = json.load(f)
                self.assertEqual(payload["meta"]["commit"], "abc123")
                self.assertIn("funding_stress", payload["result"])
                # one run only on the judgment year
                with self.assertRaises(E.GuardError):
                    E.run_real(data, tick, out_dir, "abc123", trial_log_path=os.path.join(d, "trials.json"),
                               ledger_path=ledger, repo_dir=os.path.join(d, "not-a-repo"),
                               bootstrap_iter=50, random_draws=5, confirm=True)
        finally:
            E.PERIODS = old

    def test_integrity_failure_aborts_before_evaluation(self):
        data = book()
        data["C00USDT"].append(list(data["C00USDT"][-1]))   # duplicate bar
        tick = {s: 1e-6 for s in data}
        old = E.PERIODS
        E.PERIODS = PERIODS
        try:
            with tempfile.TemporaryDirectory() as d:
                with self.assertRaises(Exception):
                    E.run_real(data, tick, os.path.join(d, "run"), "abc123", trial_log_path=os.path.join(d, "t.json"),
                               ledger_path=os.path.join(d, "ledger.json"), repo_dir=os.path.join(d, "not-a-repo"),
                               bootstrap_iter=50, random_draws=5, confirm=True)
        finally:
            E.PERIODS = old

class TestSurvivorshipLog(unittest.TestCase):
    def test_run_writes_survivorship_and_coverage_for_a_late_listing(self):
        data = book()
        data["NEWUSDT"] = series(400, 99, start=P0 + 600 * H)   # first candle inside the judgment year
        tick = {s: 1e-6 for s in data}
        old = E.PERIODS
        E.PERIODS = PERIODS
        try:
            with tempfile.TemporaryDirectory() as d:
                out_dir = os.path.join(d, "run")
                E.run_real(data, tick, out_dir, "abc123", trial_log_path=os.path.join(d, "trials.json"),
                           ledger_path=os.path.join(d, "ledger.json"), repo_dir=os.path.join(d, "not-a-repo"),
                           bootstrap_iter=50, random_draws=5, confirm=True)
                with open(os.path.join(out_dir, "survivorship.json"), encoding="utf-8") as f:
                    surv = json.load(f)
                notes = {x["symbol"]: x["note"] for x in surv["survivorship"]["listing"]}
                self.assertEqual(notes["NEWUSDT"], "listed_after_history_start")
                self.assertEqual(notes["BTCUSDT"], "present_at_history_start")
                cov = surv["coverage"]["NEWUSDT"]
                self.assertEqual(cov["per_period"]["judgment"], 201)   # judgment window is 200 hours, both ends inclusive
                self.assertEqual(cov["per_period"]["tune"], 0)
                with open(os.path.join(out_dir, "summary.md"), encoding="utf-8") as f:
                    summary = f.read()
                self.assertIn("NEWUSDT", summary)
                self.assertIn("Universe coverage", summary)
        finally:
            E.PERIODS = old

class TestFetchOutputFeedsRun(unittest.TestCase):
    """The files cmd_fetch writes must be readable by cmd_run.

    The stubs return the shapes the real okx_client returns: get_instruments gives the data LIST
    (`return data.get("data", [])`), and candles_history gives a dict. An earlier stub returned
    {"data": [...]} from get_instruments, which agreed with a bug in cmd_fetch and hid it: the real
    run then died on `instruments.get("data", [])` with AttributeError: 'list' object has no attribute 'get'."""

    def _symbols_path(self):
        return os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "okx", "symbols.txt")

    def _symbols(self):
        with open(self._symbols_path(), encoding="utf-8") as f:
            return [line.strip() for line in f if line.strip()]

    def _fetch(self, d):
        from data import okx_client
        symbols = self._symbols()
        start = P0 - 60 * 24 * H

        def fake_history(inst, bar, s_ts, e_ts, data_dir=None):
            sym = okx_client.from_okx_symbol(inst)
            seed = symbols.index(sym) + 7 if sym in symbols else 1
            return {"candles": series(2400, seed, start=start), "gaps": [], "complete": True, "skipped": False}

        orig_hist, orig_inst = okx_client.candles_history, okx_client.get_instruments
        okx_client.candles_history = fake_history
        okx_client.get_instruments = lambda inst_type="SWAP": [
            {"instId": okx_client.to_okx_symbol(s), "tickSz": "0.1"} for s in symbols
        ]
        try:
            args = argparse.Namespace(symbols=self._symbols_path(), data_dir=d,
                                      start=str(start), end=str(P0 + 40 * 24 * H))
            self.assertEqual(E.cmd_fetch(args), 0)
        finally:
            okx_client.candles_history, okx_client.get_instruments = orig_hist, orig_inst
        return symbols

    def test_fetch_accepts_the_real_get_instruments_shape(self):
        with tempfile.TemporaryDirectory() as d:
            symbols = self._fetch(d)
            with open(os.path.join(d, "tick_sizes.json"), encoding="utf-8") as f:
                tick = json.load(f)
            with open(os.path.join(d, "candles.json"), encoding="utf-8") as f:
                candles = json.load(f)
            self.assertEqual(len(symbols), 30)
            self.assertEqual(sorted(tick), sorted(symbols))
            self.assertEqual(sorted(candles), sorted(symbols))
            self.assertEqual(len(candles["BTCUSDT"][0]), 9)

    def test_cmd_run_reads_what_cmd_fetch_wrote(self):
        with tempfile.TemporaryDirectory() as d:
            self._fetch(d)
            out_dir = os.path.join(d, "run")
            ledger = os.path.join(d, "ledger.json")
            old = E.PERIODS
            E.PERIODS = PERIODS
            try:
                rc = E.main(["run",
                             "--candles", os.path.join(d, "candles.json"),
                             "--tick-sizes", os.path.join(d, "tick_sizes.json"),
                             "--commit", "abc123",
                             "--confirm-owner-go",
                             "--out", out_dir,
                             "--ledger", ledger,
                             "--repo-dir", os.path.join(d, "not-a-repo"),
                             "--bootstrap-iter", "20",
                             "--random-draws", "3"])
            finally:
                E.PERIODS = old
            self.assertEqual(rc, 0)
            for name in ("results.json", "summary.md", "survivorship.json", "trial_log.json"):
                self.assertTrue(os.path.exists(os.path.join(out_dir, name)), name)
            with open(os.path.join(out_dir, "results.json"), encoding="utf-8") as f:
                payload = json.load(f)
            self.assertEqual(payload["meta"]["commit"], "abc123")
            self.assertEqual(payload["meta"]["n_symbols"], 30)
            for v in payload["result"]["targets"].values():
                self.assertIn("per_period", v)
                self.assertEqual(set(v["per_period"]), {"tune", "validation", "judgment"})
                self.assertIn("max_drawdown", v["per_period"]["judgment"])
            with open(os.path.join(out_dir, "summary.md"), encoding="utf-8") as f:
                summary = f.read()
            self.assertIn("Drawdown by walk-forward window", summary)
            self.assertIn("Universe coverage", summary)
            with open(ledger, encoding="utf-8") as f:
                entries = json.load(f)
            self.assertEqual(len(entries), 1)
            self.assertEqual(entries[0]["status"], "completed")
            self.assertEqual(entries[0]["judgment_year"], 2025)

if __name__ == "__main__":
    unittest.main()
