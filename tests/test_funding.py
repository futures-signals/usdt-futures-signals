import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from data.funding import *  # noqa
from data.funding import (
    DAY_MS,
    HOUR_MS,
    SUPPORTED_INTERVAL_HOURS,
    _parse_settlement,
    fallback_funding_cost,
    funding_cost,
    funding_cost_auto,
    funding_cost_detailed,
    generate_settlement_times,
    settlement_list_complete,
)

class TestFundingCost(unittest.TestCase):
    DAY0 = 1704067200000
    H = HOUR_MS

    def _settlements(self, interval_hours, start, end, rate):
        times = generate_settlement_times(start, end, interval_hours)
        return [(t, rate) for t in times]

    def test_8h_real_settlements(self):
        settlements = self._settlements(8, self.DAY0, self.DAY0 + 24 * self.H, 0.0001)
        cost = funding_cost("long", self.DAY0 + 1 * self.H, self.DAY0 + 25 * self.H, settlements)
        self.assertAlmostEqual(cost, 0.0003)

    def test_4h_real_settlements(self):
        settlements = self._settlements(4, self.DAY0, self.DAY0 + 24 * self.H, 0.0001)
        cost = funding_cost("long", self.DAY0 + 1 * self.H, self.DAY0 + 25 * self.H, settlements)
        self.assertAlmostEqual(cost, 0.0006)

    def test_2h_real_settlements(self):
        settlements = self._settlements(2, self.DAY0, self.DAY0 + 24 * self.H, 0.0001)
        cost = funding_cost("long", self.DAY0 + 1 * self.H, self.DAY0 + 25 * self.H, settlements)
        self.assertAlmostEqual(cost, 0.0012)

    def test_1h_real_settlements(self):
        settlements = self._settlements(1, self.DAY0, self.DAY0 + 25 * self.H, 0.0001)
        cost = funding_cost("long", self.DAY0 + 1 * self.H, self.DAY0 + 25 * self.H, settlements)
        self.assertAlmostEqual(cost, 0.0024)

    def test_each_settlement_uses_its_own_rate(self):
        settlements = [
            (self.DAY0 + 8 * self.H, 0.0001),
            (self.DAY0 + 16 * self.H, 0.0003),
            (self.DAY0 + 24 * self.H, -0.0002),
        ]
        cost = funding_cost("long", self.DAY0 + 1 * self.H, self.DAY0 + 25 * self.H, settlements)
        self.assertAlmostEqual(cost, 0.0001 + 0.0003 - 0.0002)

    def test_schedule_changes_mid_trade_8_to_4(self):
        settlements = [
            (self.DAY0 + 8 * self.H, 0.0001),
            (self.DAY0 + 16 * self.H, 0.0001),
            (self.DAY0 + 20 * self.H, 0.0002),
            (self.DAY0 + 24 * self.H, 0.0002),
            (self.DAY0 + 28 * self.H, 0.0002),
            (self.DAY0 + 32 * self.H, 0.0002),
        ]
        cost = funding_cost("long", self.DAY0 + 1 * self.H, self.DAY0 + 33 * self.H, settlements)
        self.assertAlmostEqual(cost, 0.0001 + 0.0001 + 0.0002 + 0.0002 + 0.0002 + 0.0002)

    def test_schedule_changes_mid_trade_does_not_use_fixed_interval(self):
        settlements = [
            (self.DAY0 + 8 * self.H, 0.0001),
            (self.DAY0 + 16 * self.H, 0.0001),
            (self.DAY0 + 20 * self.H, 0.0001),
            (self.DAY0 + 24 * self.H, 0.0001),
        ]
        cost = funding_cost("long", self.DAY0 + 1 * self.H, self.DAY0 + 25 * self.H, settlements)
        self.assertAlmostEqual(cost, 0.0004)

    def test_negative_rate_long_receives_short_pays(self):
        settlements = [(self.DAY0 + 8 * self.H, -0.0002)]
        long_cost = funding_cost("long", self.DAY0 + 1 * self.H, self.DAY0 + 9 * self.H, settlements)
        short_cost = funding_cost("short", self.DAY0 + 1 * self.H, self.DAY0 + 9 * self.H, settlements)
        self.assertAlmostEqual(long_cost, -0.0002)
        self.assertAlmostEqual(short_cost, 0.0002)

    def test_negative_rate_multiple_settlements(self):
        settlements = [
            (self.DAY0 + 8 * self.H, -0.0001),
            (self.DAY0 + 16 * self.H, 0.0003),
        ]
        long_cost = funding_cost("long", self.DAY0 + 1 * self.H, self.DAY0 + 17 * self.H, settlements)
        short_cost = funding_cost("short", self.DAY0 + 1 * self.H, self.DAY0 + 17 * self.H, settlements)
        self.assertAlmostEqual(long_cost, 0.0002)
        self.assertAlmostEqual(short_cost, -0.0002)

    def test_symmetry_long_short(self):
        settlements = self._settlements(4, self.DAY0, self.DAY0 + 48 * self.H, 0.0001)
        long_cost = funding_cost("long", self.DAY0 + 1 * self.H, self.DAY0 + 25 * self.H, settlements)
        short_cost = funding_cost("short", self.DAY0 + 1 * self.H, self.DAY0 + 25 * self.H, settlements)
        self.assertAlmostEqual(long_cost, -short_cost)

    def test_no_settlements(self):
        settlements = self._settlements(8, self.DAY0, self.DAY0 + 24 * self.H, 0.0001)
        cost = funding_cost("long", self.DAY0 + 1 * self.H, self.DAY0 + 7 * self.H, settlements)
        self.assertEqual(cost, 0.0)

    def test_no_settlements_empty_list(self):
        self.assertEqual(funding_cost("short", self.DAY0 + 1 * self.H, self.DAY0 + 7 * self.H, []), 0.0)

    def test_entry_exactly_on_settlement_not_counted(self):
        settlements = self._settlements(8, self.DAY0, self.DAY0 + 24 * self.H, 0.0001)
        cost = funding_cost("long", self.DAY0 + 8 * self.H, self.DAY0 + 9 * self.H, settlements)
        self.assertEqual(cost, 0.0)

    def test_exit_exactly_on_settlement_counted(self):
        settlements = self._settlements(8, self.DAY0, self.DAY0 + 24 * self.H, 0.0001)
        cost = funding_cost("long", self.DAY0 + 7 * self.H, self.DAY0 + 8 * self.H, settlements)
        self.assertAlmostEqual(cost, 0.0001)

    def test_entry_and_exit_both_on_same_settlement(self):
        settlements = self._settlements(8, self.DAY0, self.DAY0 + 24 * self.H, 0.0001)
        cost = funding_cost("long", self.DAY0 + 8 * self.H, self.DAY0 + 8 * self.H, settlements)
        self.assertEqual(cost, 0.0)

    def test_entry_exit_on_settlement_4h(self):
        settlements = self._settlements(4, self.DAY0, self.DAY0 + 24 * self.H, 0.0001)
        self.assertEqual(
            funding_cost("long", self.DAY0 + 4 * self.H, self.DAY0 + 5 * self.H, settlements),
            0.0,
        )
        self.assertAlmostEqual(
            funding_cost("long", self.DAY0 + 3 * self.H, self.DAY0 + 4 * self.H, settlements),
            0.0001,
        )

    def test_fallback_8h(self):
        cost = fallback_funding_cost("long", self.DAY0 + 1 * self.H, self.DAY0 + 25 * self.H, 0.0001, 8)
        self.assertAlmostEqual(cost, 0.0003)

    def test_fallback_4h_scales_rate(self):
        cost = fallback_funding_cost("long", self.DAY0 + 1 * self.H, self.DAY0 + 25 * self.H, 0.0001, 4)
        self.assertAlmostEqual(cost, 0.0003)

    def test_fallback_2h_scales_rate(self):
        cost = fallback_funding_cost("long", self.DAY0 + 1 * self.H, self.DAY0 + 25 * self.H, 0.0001, 2)
        self.assertAlmostEqual(cost, 0.0003)

    def test_fallback_1h_scales_rate(self):
        cost = fallback_funding_cost("long", self.DAY0 + 1 * self.H, self.DAY0 + 25 * self.H, 0.0001, 1)
        self.assertAlmostEqual(cost, 0.0003)

    def test_fallback_invalid_interval(self):
        with self.assertRaises(ValueError):
            fallback_funding_cost("long", self.DAY0, self.DAY0 + self.H, 0.0001, 6)

    def test_auto_uses_real_when_fully_covered(self):
        settlements = self._settlements(8, self.DAY0, self.DAY0 + 48 * self.H, 0.0002)
        result = funding_cost_auto(
            "long",
            self.DAY0 + 1 * self.H,
            self.DAY0 + 25 * self.H,
            settlements,
            0.0001,
            interval_hours=8,
            coverage_start_ts=self.DAY0,
            coverage_end_ts=self.DAY0 + 48 * self.H,
        )
        self.assertEqual(result["funding_source"], "real")
        self.assertAlmostEqual(result["cost"], 0.0006)
        self.assertEqual(result["settlements_count"], 3)

    def test_auto_uses_assumed_when_not_covered(self):
        settlements = self._settlements(8, self.DAY0 + 48 * self.H, self.DAY0 + 96 * self.H, 0.0002)
        result = funding_cost_auto(
            "long",
            self.DAY0 + 1 * self.H,
            self.DAY0 + 25 * self.H,
            settlements,
            0.0001,
            interval_hours=8,
            coverage_start_ts=self.DAY0 + 48 * self.H,
            coverage_end_ts=self.DAY0 + 96 * self.H,
        )
        self.assertEqual(result["funding_source"], "assumed")
        self.assertAlmostEqual(result["cost"], 0.0003)

    def test_auto_partly_covered_trade_is_fully_assumed(self):
        settlements = self._settlements(8, self.DAY0 + 12 * self.H, self.DAY0 + 48 * self.H, 0.0002)
        result = funding_cost_auto(
            "long",
            self.DAY0 + 1 * self.H,
            self.DAY0 + 25 * self.H,
            settlements,
            0.0001,
            interval_hours=8,
            coverage_start_ts=self.DAY0 + 12 * self.H,
            coverage_end_ts=self.DAY0 + 48 * self.H,
        )
        self.assertEqual(result["funding_source"], "assumed")
        self.assertAlmostEqual(result["cost"], 0.0003)
        self.assertEqual(result["settlements_used"], [])

    def test_auto_partly_covered_exit_beyond_coverage(self):
        settlements = self._settlements(8, self.DAY0, self.DAY0 + 48 * self.H, 0.0002)
        result = funding_cost_auto(
            "long",
            self.DAY0 + 1 * self.H,
            self.DAY0 + 72 * self.H,
            settlements,
            0.0001,
            interval_hours=8,
            coverage_start_ts=self.DAY0,
            coverage_end_ts=self.DAY0 + 48 * self.H,
        )
        self.assertEqual(result["funding_source"], "assumed")

    def test_auto_empty_settlements_is_assumed(self):
        result = funding_cost_auto(
            "long", self.DAY0 + 1 * self.H, self.DAY0 + 25 * self.H, [], 0.0001, interval_hours=8
        )
        self.assertEqual(result["funding_source"], "assumed")

    def test_dict_settlements(self):
        settlements = [
            {"timestamp": self.DAY0 + 8 * self.H, "rate": 0.0001},
            {"fundingTime": self.DAY0 + 16 * self.H, "fundingRate": 0.0002},
        ]
        cost = funding_cost("long", self.DAY0 + 1 * self.H, self.DAY0 + 17 * self.H, settlements)
        self.assertAlmostEqual(cost, 0.0003)

    def test_invalid_side(self):
        with self.assertRaises(ValueError):
            funding_cost("buy", self.DAY0, self.DAY0 + self.H, [])

    def test_exit_before_entry(self):
        with self.assertRaises(ValueError):
            funding_cost("long", self.DAY0 + self.H, self.DAY0, [])


class TestFundingGapDetection(unittest.TestCase):
    D = 1704067200000
    def test_gap_in_settlements_falls_back_to_assumed(self):
        H = HOUR_MS
        full = [(self.D + i * 8 * H, 0.0001) for i in range(10)]
        gappy = [x for i, x in enumerate(full) if i not in (3, 4)]
        r = funding_cost_auto("long", self.D + 1 * H, self.D + 70 * H, gappy, 0.0001, coverage_start_ts=self.D, coverage_end_ts=self.D + 80 * H)
        self.assertEqual(r["funding_source"], "assumed")
        ok = funding_cost_auto("long", self.D + 1 * H, self.D + 70 * H, full, 0.0001, coverage_start_ts=self.D, coverage_end_ts=self.D + 80 * H)
        self.assertEqual(ok["funding_source"], "real")
    def test_empty_list_with_declared_coverage_is_not_real(self):
        r = funding_cost_auto("long", self.D + 1, self.D + 30 * HOUR_MS, [], 0.0001, coverage_start_ts=self.D, coverage_end_ts=self.D + 40 * HOUR_MS)
        self.assertEqual(r["funding_source"], "assumed")

class TestSettlementHoles(unittest.TestCase):
    D = 1704067200000
    def auto(self, entry_h, exit_h, sett, cov=(0, 400)):
        return funding_cost_auto("long", self.D + entry_h * HOUR_MS, self.D + exit_h * HOUR_MS, sett, 0.0001, coverage_start_ts=self.D + cov[0] * HOUR_MS, coverage_end_ts=self.D + cov[1] * HOUR_MS)
    def grid(self, step, n, drop=()):
        return [(self.D + i * step * HOUR_MS, 0.0002) for i in range(n) if i not in drop]
    def test_short_hold_with_missing_settlement_is_not_real_zero(self):
        s = self.grid(8, 20, drop=(3,))           # settlement at hour 24 missing
        r = self.auto(22, 26, s)                   # 4h hold across the missing hour-24 settlement
        self.assertEqual(r["funding_source"], "assumed"); self.assertGreater(r["cost"], 0)
    def test_complete_8h_list_short_hold_is_real(self):
        s = self.grid(8, 20)
        r = self.auto(22, 26, s); self.assertEqual(r["funding_source"], "real"); self.assertAlmostEqual(r["cost"], 0.0002)
        r = self.auto(9, 12, s); self.assertEqual(r["funding_source"], "real"); self.assertAlmostEqual(r["cost"], 0.0)   # no settlement inside, none missing
    def test_4h_coin_missing_one_is_caught(self):
        # the old fixed 8h threshold missed this: 4h coin, one settlement missing gives an 8h gap, not more than 8h
        s = self.grid(4, 40, drop=(6,))
        r = self.auto(21, 30, s); self.assertEqual(r["funding_source"], "assumed")
        self.assertEqual(self.auto(21, 30, self.grid(4, 40))["funding_source"], "real")
    def test_1h_and_2h_coin_holes_caught(self):
        for step in (1, 2):
            n = 400 // step
            self.assertEqual(self.auto(50, 60, self.grid(step, n))["funding_source"], "real")
            self.assertEqual(self.auto(50, 60, self.grid(step, n, drop=(55 // step,)))["funding_source"], "assumed")
    def test_no_bracketing_settlement_is_assumed(self):
        s = self.grid(8, 5)                        # list ends at hour 32
        self.assertEqual(self.auto(30, 40, s)["funding_source"], "assumed")
        self.assertEqual(self.auto(-5, 3, s, cov=(-10, 400))["funding_source"], "assumed")
    def test_helper_single_point_and_big_interval(self):
        self.assertFalse(settlement_list_complete(1, 2, []))
        s = [(self.D, 0.1), (self.D + 16 * HOUR_MS, 0.1)]
        self.assertFalse(settlement_list_complete(self.D + 1, self.D + 5, s))   # 16h gap is not a valid interval


class TestSettlementSpacing(unittest.TestCase):
    """Every gap between consecutive real settlements must be 1, 2, 4 or 8 hours."""

    DAY0 = 1704067200000
    H = HOUR_MS
    ALLOWED_GAPS_MS = tuple(h * HOUR_MS for h in SUPPORTED_INTERVAL_HOURS)

    def _gaps(self, times):
        times = sorted(int(t) for t in times)
        return [b - a for a, b in zip(times, times[1:])]

    def _assert_allowed(self, times):
        gaps = self._gaps(times)
        self.assertTrue(gaps, "need at least two settlements to check spacing")
        for gap in gaps:
            self.assertIn(gap, self.ALLOWED_GAPS_MS,
                          "gap of %s ms (%s h) is not 1, 2, 4 or 8 hours" % (gap, gap / float(HOUR_MS)))
        return gaps

    def test_generated_schedules_are_uniform_and_allowed(self):
        for interval_hours in SUPPORTED_INTERVAL_HOURS:
            times = generate_settlement_times(self.DAY0, self.DAY0 + 72 * self.H, interval_hours)
            self.assertEqual(set(self._assert_allowed(times)), {interval_hours * self.H})

    def test_mixed_8h_then_4h_schedule_is_allowed(self):
        settlements = [(self.DAY0 + 8 * self.H, 0.0001), (self.DAY0 + 16 * self.H, 0.0001),
                       (self.DAY0 + 20 * self.H, 0.0002), (self.DAY0 + 24 * self.H, 0.0002),
                       (self.DAY0 + 28 * self.H, 0.0002)]
        self.assertEqual(self._assert_allowed([ts for ts, _ in settlements]),
                         [8 * self.H, 4 * self.H, 4 * self.H, 4 * self.H])

    def test_escalating_8h_4h_2h_1h_schedule_is_allowed(self):
        times = [self.DAY0, self.DAY0 + 8 * self.H, self.DAY0 + 12 * self.H,
                 self.DAY0 + 14 * self.H, self.DAY0 + 15 * self.H, self.DAY0 + 16 * self.H]
        self.assertEqual(self._assert_allowed(times), [8 * self.H, 4 * self.H, 2 * self.H, 1 * self.H, 1 * self.H])

    def test_a_three_hour_gap_is_rejected(self):
        gaps = self._gaps([self.DAY0, self.DAY0 + 8 * self.H, self.DAY0 + 11 * self.H])
        self.assertEqual(gaps, [8 * self.H, 3 * self.H])
        self.assertFalse(all(g in self.ALLOWED_GAPS_MS for g in gaps))

    def test_duplicate_settlement_is_rejected(self):
        self.assertIn(0, self._gaps([self.DAY0, self.DAY0 + 8 * self.H, self.DAY0 + 8 * self.H]))


class TestMidnightBoundary(unittest.TestCase):
    DAY0 = 1704067200000
    H = HOUR_MS

    def test_8h_crossing_midnight_pays_once(self):
        settlements = [(t, 0.0001) for t in generate_settlement_times(self.DAY0, self.DAY0 + 48 * self.H, 8)]
        self.assertAlmostEqual(funding_cost("long", self.DAY0 + 23 * self.H, self.DAY0 + 25 * self.H, settlements), 0.0001)


if __name__ == "__main__":
    unittest.main()
