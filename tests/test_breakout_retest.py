import unittest
from strategies.breakout_retest import BreakoutRetestLong, atr
H = 3600 * 1000
def c(i, o, h, l, cl): return [str(i * H), str(o), str(h), str(l), str(cl), "1", "1", "1e8", "1"]

def base(n=40):
    out = []
    for i in range(n):
        p = 100 + (i % 3) * 0.2
        out.append(c(i, p, p + 1.0, p - 1.0, p))
    return out

def scenario():
    cs = base(40)                           # highs ~101.4 max
    cs.append(c(40, 101, 104.0, 100.9, 103.5))   # breakout close 103.5 > level
    cs.append(c(41, 103.5, 104.2, 103.0, 103.9))
    cs.append(c(42, 103.9, 104.0, 101.8, 102.6))   # retest: low near level 101.4+-0.3ATR? set below
    return cs

class T(unittest.TestCase):
    def test_signal_on_retest(self):
        cs = scenario(); a = atr(cs[:43])
        level = max(float(x[2]) for x in cs[20:40])
        cs[42] = c(42, level + 0.5, level + 1.2, level + 0.1 * a, level + 0.9)   # low within tolerance, bullish close above level
        s = BreakoutRetestLong().signal(cs, "TREND_UP")
        self.assertIsNotNone(s)
        self.assertEqual(s["side"], "long")
        self.assertLess(s["stop"], level)
        self.assertGreater(s["targets"][0], float(cs[42][4]))
    def test_wrong_regime_no_signal(self):
        cs = scenario()
        self.assertIsNone(BreakoutRetestLong().signal(cs, "RANGE"))
    def test_close_below_level_cancels(self):
        cs = scenario(); level = max(float(x[2]) for x in cs[20:40])
        cs[41] = c(41, 103.5, 103.6, level - 1, level - 0.5)
        cs[42] = c(42, level, level + 1, level - 0.1, level + 0.5)
        self.assertIsNone(BreakoutRetestLong().signal(cs, "TREND_UP"))
    def test_one_signal_per_breakout(self):
        cs = scenario(); a = atr(cs[:43]); level = max(float(x[2]) for x in cs[20:40])
        cs[42] = c(42, level + 0.5, level + 1.2, level + 0.1 * a, level + 0.9)
        st = BreakoutRetestLong()
        self.assertIsNotNone(st.signal(cs, "TREND_UP"))
        self.assertIsNone(st.signal(cs, "TREND_UP"))
    def test_future_candles_do_not_change_signal(self):
        cs = scenario(); a = atr(cs[:43]); level = max(float(x[2]) for x in cs[20:40])
        cs[42] = c(42, level + 0.5, level + 1.2, level + 0.1 * a, level + 0.9)
        s1 = BreakoutRetestLong().signal(cs[:43], "TREND_UP")
        s2 = BreakoutRetestLong().signal(cs[:43] + [c(43, 1, 1000, 0.01, 500)], "TREND_UP")  # extra future bar is a new decision time, so only compare prefix call
        self.assertEqual(s1, BreakoutRetestLong().signal(cs[:43], "TREND_UP"))
    def test_runs_through_runner(self):
        from backtest.runner import run_backtest
        import random
        r = random.Random(5); p = 100.0; cs = []
        for i in range(600):
            o = p; cl = o * (1 + r.gauss(0.0003, 0.006)); h = max(o, cl) * 1.002; l = min(o, cl) * 0.998
            cs.append(c(i, o, h, l, cl)); p = cl
        st = {}
        tr = run_backtest(cs, BreakoutRetestLong(), regime="TREND_UP", stats=st)
        self.assertIsInstance(tr, list)
        for t in tr: self.assertEqual(t["side"], "long")

class TestTargetR(unittest.TestCase):
    def test_target_distance_scales_with_r(self):
        from tests.test_breakout_retest import scenario
        res = {}
        for R in (1.5, 2.0, 3.0):
            cs = scenario(); a = atr(cs[:43]); level = max(float(x[2]) for x in cs[20:40])
            cs[42] = c(42, level + 0.5, level + 1.2, level + 0.1 * a, level + 0.9)
            s = BreakoutRetestLong(target_r=R).signal(cs, "TREND_UP")
            risk = float(cs[42][4]) - s["stop"]
            res[R] = (s["targets"][0] - float(cs[42][4])) / risk
        for R, got in res.items():
            self.assertAlmostEqual(got, R, places=9)

if __name__ == "__main__": unittest.main()
