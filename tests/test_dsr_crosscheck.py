import math, random, statistics, unittest
from backtest.deflated_sharpe import deflated_sharpe_ratio, _skew_kurtosis

def cdf(x): return 0.5 * (1 + math.erf(x / math.sqrt(2)))
def icdf(p):
    lo, hi = -10.0, 10.0
    for _ in range(200):
        m = (lo + hi) / 2
        if cdf(m) < p: lo = m
        else: hi = m
    return (lo + hi) / 2
def dsr2(sr, N, T, var, sk, ku):
    g = 0.5772156649015329
    sr0 = math.sqrt(var) * ((1 - g) * icdf(1 - 1 / N) + g * icdf(1 - 1 / (N * math.e)))
    se = math.sqrt((1 - sk * sr + (ku - 1) / 4 * sr * sr) / (T - 1))
    return sr0, cdf((sr - sr0) / se)

class T(unittest.TestCase):
    def test_grid_agrees(self):
        for N in (2, 10, 100, 1000):
            for Tn in (50, 250, 1250):
                for sr in (0.01, 0.05, 0.1, 0.2):
                    for sk, ku in ((0, 3), (-3, 10), (0.5, 5)):
                        a = deflated_sharpe_ratio(sr, N, Tn, 0.0004, sk, ku)
                        b = dsr2(sr, N, Tn, 0.0004, sk, ku)
                        self.assertAlmostEqual(a[0], b[0], places=9)
                        self.assertAlmostEqual(a[1], b[1], places=9)
    def test_sr0_vs_monte_carlo(self):
        # expected max of N iid N(0, var) Sharpe estimates should be near SR0 (formula is an approximation)
        N, var, rng = 50, 0.0004, random.Random(7)
        mx = [max(rng.gauss(0, math.sqrt(var)) for _ in range(N)) for _ in range(4000)]
        mc = statistics.mean(mx)
        sr0 = dsr2(0.1, N, 250, var, 0, 3)[0]
        self.assertLess(abs(mc - sr0) / mc, 0.05)
    def test_skew_kurt_vs_independent(self):
        r = random.Random(3); x = [r.expovariate(1) for _ in range(5000)]
        sk, ku = _skew_kurtosis(x)
        self.assertAlmostEqual(sk, 2.0, delta=0.25); self.assertAlmostEqual(ku, 9.0, delta=1.5)
if __name__ == "__main__": unittest.main()
