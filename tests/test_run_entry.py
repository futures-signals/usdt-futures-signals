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
        with tempfile.TemporaryDirectory() as d:
            subprocess.check_call(["git", "init", "-q"], cwd=d)
            subprocess.check_call(["git", "-c", "user.email=a@b", "-c", "user.name=t", "commit", "--allow-empty", "-q", "-m", "x"], cwd=d)
            head = subprocess.check_output(["git", "-C", d, "rev-parse", "HEAD"]).decode().strip()
            with open(os.path.join(d, "dirty.txt"), "w") as f:
                f.write("x")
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

if __name__ == "__main__":
    unittest.main()
