import unittest
from backtest.runner import run_backtest, HOUR_MS

DAY0 = 1704067200000

def flat(n):
    return [[str(DAY0 + i * HOUR_MS), "100", "100.5", "99.5", "100", "10", "1000", "100000", "1"] for i in range(n)]

def setbar(cs, i, o, h, l, c):
    cs[i][1], cs[i][2], cs[i][3], cs[i][4] = str(o), str(h), str(l), str(c)

class Once:
    def __init__(self, side, stop, target, at_ts):
        self.side, self.stop, self.target, self.at = side, stop, target, at_ts
    def signal(self, candles, regime):
        if int(candles[-1][0]) == self.at:
            return {"side": self.side, "stop": self.stop, "targets": [self.target]}
        return None

def run(cs, side, stop, target, **kw):
    t = run_backtest(cs, Once(side, stop, target, DAY0 + 30 * HOUR_MS), **kw)
    assert len(t) == 1, t
    return t[0]

class StopGap(unittest.TestCase):
    def slip_of(self, side):
        cs = flat(60)
        if side == "long": setbar(cs, 33, 100, 100.5, 97, 98)
        else: setbar(cs, 33, 100, 103, 99.5, 102)
        tr = run(cs, side, 98 if side == "long" else 102, 110 if side == "long" else 90)
        self.assertFalse(tr["gap_fill"]); self.assertEqual(tr["exit_reason"], "stop")
        return abs(1 - tr["exit_price"] / (98 if side == "long" else 102))
    def test_long_stop_no_gap_fills_at_stop(self):
        self.slip_of("long")
    def test_long_gap_down_fills_at_open(self):
        slip = self.slip_of("long")
        cs = flat(60); setbar(cs, 33, 95, 95.5, 94, 94.5)
        tr = run(cs, "long", 98, 110)
        self.assertTrue(tr["gap_fill"]); self.assertEqual(tr["exit_reason"], "stop")
        self.assertAlmostEqual(tr["exit_price"], 95 * (1 - slip), places=6)
        self.assertLess(tr["exit_price"], 98 * (1 - slip))
    def test_short_gap_up_fills_at_open(self):
        slip = self.slip_of("short")
        cs = flat(60); setbar(cs, 33, 105, 106, 104.5, 105.5)
        tr = run(cs, "short", 102, 90)
        self.assertTrue(tr["gap_fill"]); self.assertAlmostEqual(tr["exit_price"], 105 * (1 + slip), places=6)
        self.assertGreater(tr["exit_price"], 102 * (1 + slip))
    def test_gap_bar_that_also_touches_target_is_stop_first_at_open(self):
        cs = flat(60); setbar(cs, 33, 95, 111, 94, 100)
        tr = run(cs, "long", 98, 110)
        self.assertEqual(tr["exit_reason"], "stop_first"); self.assertTrue(tr["gap_fill"]); self.assertLess(tr["exit_price"], 96)
    def test_target_gap_up_still_fills_at_target_not_better(self):
        cs = flat(60); setbar(cs, 33, 112, 113, 111, 112)
        tr = run(cs, "long", 98, 110)
        self.assertEqual(tr["exit_reason"], "target"); self.assertEqual(tr["exit_price"], 110.0); self.assertFalse(tr["gap_fill"])

class ExitAndFunding(unittest.TestCase):
    def test_max_holding_exit_is_bar_close_and_last_hour_settlement_is_counted(self):
        cs = flat(60)
        # long, stop and target far away, holds 3 hours: entry bar hour 31 (index 31), last bar index 34, closes at DAY0 + 35h
        sett = [(DAY0 + int((2.5 + 8 * k) * HOUR_MS), 0.0002) for k in range(0, 10)]
        # settlements at 2.5, 10.5, 18.5, 26.5, 34.5, 42.5 ... hours; 34.5 is inside the LAST holding bar (index 34, 34h..35h)
        tr = run(cs, "long", 90, 120, max_holding_hours=3, settlements=sett, coverage_start_ts=DAY0, coverage_end_ts=DAY0 + 200 * HOUR_MS)
        self.assertEqual(tr["exit_reason"], "max_holding")
        self.assertEqual(tr["exit_ts"], DAY0 + 35 * HOUR_MS)          # reported at bar close, not bar open
        self.assertEqual(tr["funding_source"], "real"); self.assertAlmostEqual(tr["funding_cost"], 0.0002)   # the 34.5h settlement counts
    def test_settlement_after_the_exit_bar_is_not_counted(self):
        cs = flat(60)
        sett = [(DAY0 + int((35.5 + 8 * k) * HOUR_MS), 0.0002) for k in range(-6, 6)]   # one at 35.5h (after exit at 35h), previous at 27.5h
        tr = run(cs, "long", 90, 120, max_holding_hours=3, settlements=sett, coverage_start_ts=DAY0, coverage_end_ts=DAY0 + 200 * HOUR_MS)
        self.assertEqual(tr["funding_source"], "real")
        # entry at 31h, exit at 35h: settlement 27.5h is before entry, 35.5h is after exit
        self.assertAlmostEqual(tr["funding_cost"], 0.0)
if __name__ == "__main__": unittest.main()
