import random, unittest
from data.universe_pit import build_universe
H = 3600 * 1000
def series(n, q, seed):
    r = random.Random(seed)
    return [[str(i * H), "1", "1", "1", "1", "1", "1", str(q * (0.5 + r.random())), "1"] for i in range(n)]

class T(unittest.TestCase):
    def test_future_candles_never_change_membership(self):
        data = {"A": series(200, 4e6, 1), "B": series(200, 1e6, 2)}
        for d in range(30, 150, 7):
            ts = d * H
            full = build_universe(data, ts)
            trunc = build_universe({k: v[:d] for k, v in data.items()}, ts)
            self.assertEqual(full, trunc)
    def test_mutating_future_changes_nothing(self):
        data = {"A": series(100, 4e6, 1)}
        base = build_universe(data, 50 * H)
        mut = {"A": [list(c) for c in data["A"]]}
        for c in mut["A"][50:]: c[7] = "1e12"
        self.assertEqual(base, build_universe(mut, 50 * H))
    def test_decision_candle_in_progress_excluded(self):
        data = {"A": series(60, 4e6, 1)}
        data["A"][49][7] = "1e12"   # candle starting at 49h closes at 50h: included at decision 50h
        data["A"][50][7] = "1e12"   # starts at 50h: must NOT count at decision 50h
        u = build_universe(data, 50 * H)["included"][0]["turnover_usd"]
        self.assertGreater(u, 9e11); self.assertLess(u, 1.9e12)
    def test_unconfirmed_ignored_and_survivor_handling(self):
        data = {"A": series(60, 4e6, 1)}
        data["A"][49][8] = "0"
        r = build_universe(data, 50 * H)
        self.assertEqual(r["included"][0]["missing"], 1)
if __name__ == "__main__": unittest.main()
