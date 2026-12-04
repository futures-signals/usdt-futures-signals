import math
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from backtest.deflated_sharpe import deflated_sharpe_ratio


class TestPaperExample(unittest.TestCase):
    """Bailey & Lopez de Prado (2014) worked example.

    Annualized SR 2.5, N = 100 trials, T = 1250 observations,
    skew -3, raw kurtosis 10, annualized variance of SR 0.5, 250 obs/year.
    Expected: SR0 ~ 0.113 per observation, DSR ~ 0.9004.
    """

    def setUp(self):
        self.obs_per_year = 250
        self.sr_per_obs = 2.5 / math.sqrt(self.obs_per_year)
        self.var_per_obs = 0.5 / self.obs_per_year

    def test_sr0_matches_paper(self):
        sr0, _ = deflated_sharpe_ratio(
            sr_per_obs=self.sr_per_obs,
            N=100,
            T=1250,
            var_sr=self.var_per_obs,
            skew=-3.0,
            kurt_raw=10.0,
        )
        self.assertAlmostEqual(sr0, 0.1133, delta=0.001)

    def test_dsr_matches_paper(self):
        _, dsr = deflated_sharpe_ratio(
            sr_per_obs=self.sr_per_obs,
            N=100,
            T=1250,
            var_sr=self.var_per_obs,
            skew=-3.0,
            kurt_raw=10.0,
        )
        self.assertAlmostEqual(dsr, 0.9004, delta=0.002)

    def test_dsr_is_probability(self):
        _, dsr = deflated_sharpe_ratio(
            sr_per_obs=self.sr_per_obs,
            N=100,
            T=1250,
            var_sr=self.var_per_obs,
            skew=-3.0,
            kurt_raw=10.0,
        )
        self.assertGreaterEqual(dsr, 0.0)
        self.assertLessEqual(dsr, 1.0)


class TestBehaviour(unittest.TestCase):
    def test_more_trials_raise_the_hurdle(self):
        sr0_small, _ = deflated_sharpe_ratio(0.15, 10, 1000, 0.002, 0.0, 3.0)
        sr0_big, _ = deflated_sharpe_ratio(0.15, 1000, 1000, 0.002, 0.0, 3.0)
        self.assertGreater(sr0_big, sr0_small)

    def test_higher_sharpe_gives_higher_dsr(self):
        _, low = deflated_sharpe_ratio(0.05, 100, 1250, 0.002, -1.0, 6.0)
        _, high = deflated_sharpe_ratio(0.25, 100, 1250, 0.002, -1.0, 6.0)
        self.assertGreater(high, low)

    def test_negative_sharpe_is_below_half(self):
        _, dsr = deflated_sharpe_ratio(-0.05, 100, 1250, 0.002, -1.0, 6.0)
        self.assertLess(dsr, 0.5)

    def test_rejects_bad_inputs(self):
        with self.assertRaises(ValueError):
            deflated_sharpe_ratio(0.1, 0, 1000, 0.002, 0.0, 3.0)
        with self.assertRaises(ValueError):
            deflated_sharpe_ratio(0.1, 100, 1, 0.002, 0.0, 3.0)
        with self.assertRaises(ValueError):
            deflated_sharpe_ratio(0.1, 100, 1000, 0.0, 0.0, 3.0)


if __name__ == "__main__":
    unittest.main()
