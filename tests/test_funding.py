import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from data.funding import (
    DAY_MS,
    HOUR_MS,
    funding_cost,
    funding_cost_for_interval,
    generate_settlement_times,
    to_rate_per_period,
)


class TestFundingCost(unittest.TestCase):
    DAY0 = 1704067200000
    H = HOUR_MS

    def test_8h_one_crossing(self):
        times = generate_settlement_times(self.DAY0, self.DAY0 + 24 * self.H, 8)
        self.assertEqual(times, [self.DAY0, self.DAY0 + 8 * self.H, self.DAY0 + 16 * self.H, self.DAY0 + 24 * self.H])
        cost = funding_cost("long", self.DAY0 + 7 * self.H, self.DAY0 + 9 * self.H, 0.0001, times)
        self.assertAlmostEqual(cost, 0.0001)

    def test_8h_three_crossings_in_24h(self):
        times = generate_settlement_times(self.DAY0, self.DAY0 + 25 * self.H, 8)
        cost = funding_cost("long", self.DAY0 + 1 * self.H, self.DAY0 + 25 * self.H, 0.0001, times)
        self.assertAlmostEqual(cost, 0.0003)

    def test_4h_crossings(self):
        times = generate_settlement_times(self.DAY0, self.DAY0 + 24 * self.H, 4)
        self.assertEqual(
            times,
            [self.DAY0 + i * 4 * self.H for i in range(7)],
        )
        cost = funding_cost("long", self.DAY0 + 1 * self.H, self.DAY0 + 9 * self.H, 0.0001, times)
        self.assertAlmostEqual(cost, 0.0002)

    def test_4h_full_day(self):
        times = generate_settlement_times(self.DAY0, self.DAY0 + 24 * self.H, 4)
        cost = funding_cost("long", self.DAY0 + 1 * self.H, self.DAY0 + 25 * self.H, 0.0001, times)
        self.assertAlmostEqual(cost, 0.0006)

    def test_4h_generator_via_interval_helper(self):
        cost = funding_cost_for_interval(
            "long", self.DAY0 + 1 * self.H, self.DAY0 + 9 * self.H, 0.0001, 4
        )
        self.assertAlmostEqual(cost, 0.0002)

    def test_8h_generator_via_interval_helper(self):
        cost = funding_cost_for_interval(
            "long", self.DAY0 + 7 * self.H, self.DAY0 + 9 * self.H, 0.0001, 8
        )
        self.assertAlmostEqual(cost, 0.0001)

    def test_entry_exactly_on_settlement_not_counted(self):
        times = generate_settlement_times(self.DAY0, self.DAY0 + 24 * self.H, 8)
        cost = funding_cost("long", self.DAY0 + 8 * self.H, self.DAY0 + 9 * self.H, 0.0001, times)
        self.assertEqual(cost, 0.0)

    def test_entry_exactly_on_settlement_4h_not_counted(self):
        times = generate_settlement_times(self.DAY0, self.DAY0 + 24 * self.H, 4)
        cost = funding_cost("long", self.DAY0 + 4 * self.H, self.DAY0 + 5 * self.H, 0.0001, times)
        self.assertEqual(cost, 0.0)

    def test_exit_exactly_on_settlement_counted(self):
        times = generate_settlement_times(self.DAY0, self.DAY0 + 24 * self.H, 8)
        cost = funding_cost("long", self.DAY0 + 7 * self.H, self.DAY0 + 8 * self.H, 0.0001, times)
        self.assertAlmostEqual(cost, 0.0001)

    def test_exit_exactly_on_settlement_4h_counted(self):
        times = generate_settlement_times(self.DAY0, self.DAY0 + 24 * self.H, 4)
        cost = funding_cost("long", self.DAY0 + 3 * self.H, self.DAY0 + 4 * self.H, 0.0001, times)
        self.assertAlmostEqual(cost, 0.0001)

    def test_entry_and_exit_both_on_same_settlement(self):
        times = generate_settlement_times(self.DAY0, self.DAY0 + 24 * self.H, 8)
        cost = funding_cost("long", self.DAY0 + 8 * self.H, self.DAY0 + 8 * self.H, 0.0001, times)
        self.assertEqual(cost, 0.0)

    def test_symmetry_long_short_8h(self):
        times = generate_settlement_times(self.DAY0, self.DAY0 + 24 * self.H, 8)
        long_cost = funding_cost("long", self.DAY0 + 7 * self.H, self.DAY0 + 9 * self.H, 0.0001, times)
        short_cost = funding_cost("short", self.DAY0 + 7 * self.H, self.DAY0 + 9 * self.H, 0.0001, times)
        self.assertAlmostEqual(long_cost, -short_cost)
        self.assertAlmostEqual(short_cost, -0.0001)

    def test_symmetry_long_short_4h(self):
        times = generate_settlement_times(self.DAY0, self.DAY0 + 24 * self.H, 4)
        long_cost = funding_cost("long", self.DAY0 + 1 * self.H, self.DAY0 + 9 * self.H, 0.0001, times)
        short_cost = funding_cost("short", self.DAY0 + 1 * self.H, self.DAY0 + 9 * self.H, 0.0001, times)
        self.assertAlmostEqual(long_cost, -short_cost)
        self.assertAlmostEqual(long_cost, 0.0002)

    def test_no_settlements(self):
        times = generate_settlement_times(self.DAY0, self.DAY0 + 24 * self.H, 8)
        self.assertEqual(
            funding_cost("long", self.DAY0 + 1 * self.H, self.DAY0 + 7 * self.H, 0.0001, times),
            0.0,
        )
        times4 = generate_settlement_times(self.DAY0, self.DAY0 + 24 * self.H, 4)
        self.assertEqual(
            funding_cost("short", self.DAY0 + 1 * self.H, self.DAY0 + 3 * self.H, 0.0001, times4),
            0.0,
        )

    def test_zero_length_trade(self):
        times = generate_settlement_times(self.DAY0, self.DAY0 + 24 * self.H, 8)
        self.assertEqual(
            funding_cost("long", self.DAY0 + 5 * self.H, self.DAY0 + 5 * self.H, 0.0001, times),
            0.0,
        )

    def test_week_crossing_8h(self):
        entry = self.DAY0 + 1 * self.H
        exit_ts = self.DAY0 + 7 * 24 * self.H + 1 * self.H
        times = generate_settlement_times(entry, exit_ts, 8)
        cost = funding_cost("long", entry, exit_ts, 0.0001, times)
        self.assertAlmostEqual(cost, 21 * 0.0001)

    def test_week_crossing_4h(self):
        entry = self.DAY0 + 1 * self.H
        exit_ts = self.DAY0 + 7 * 24 * self.H + 1 * self.H
        times = generate_settlement_times(entry, exit_ts, 4)
        cost = funding_cost("long", entry, exit_ts, 0.0001, times)
        self.assertAlmostEqual(cost, 42 * 0.0001)

    def test_week_crossing_symmetry(self):
        entry = self.DAY0 + 1 * self.H
        exit_ts = self.DAY0 + 7 * 24 * self.H + 1 * self.H
        times = generate_settlement_times(entry, exit_ts, 4)
        long_cost = funding_cost("long", entry, exit_ts, 0.0001, times)
        short_cost = funding_cost("short", entry, exit_ts, 0.0001, times)
        self.assertAlmostEqual(long_cost, -short_cost)

    def test_unsorted_settlement_times_still_work(self):
        times = [self.DAY0 + 16 * self.H, self.DAY0 + 8 * self.H, self.DAY0]
        cost = funding_cost("long", self.DAY0 + 7 * self.H, self.DAY0 + 9 * self.H, 0.0001, times)
        self.assertAlmostEqual(cost, 0.0001)

    def test_rate_conversion_hypothesis(self):
        self.assertAlmostEqual(to_rate_per_period(0.0001, 4, published_is_per_period=True), 0.0001)
        self.assertAlmostEqual(to_rate_per_period(0.0001, 8, published_is_per_period=True), 0.0001)
        self.assertAlmostEqual(to_rate_per_period(0.0001, 4, published_is_per_period=False), 0.00005)

    def test_invalid_side(self):
        times = generate_settlement_times(self.DAY0, self.DAY0 + 24 * self.H, 8)
        with self.assertRaises(ValueError):
            funding_cost("buy", self.DAY0, self.DAY0 + self.H, 0.0001, times)

    def test_exit_before_entry(self):
        times = generate_settlement_times(self.DAY0, self.DAY0 + 24 * self.H, 8)
        with self.assertRaises(ValueError):
            funding_cost("long", self.DAY0 + self.H, self.DAY0, 0.0001, times)

    def test_invalid_interval(self):
        with self.assertRaises(ValueError):
            generate_settlement_times(self.DAY0, self.DAY0 + 24 * self.H, 6)



class TestSettlementBoundaries(unittest.TestCase):
    """Boundary cases kept from the old okx_client.funding_cost tests."""

    # 2024-01-01 00:00:00 UTC = 1704067200000 ms
    DAY0 = 1704067200000
    H = HOUR_MS

    def test_midnight_boundary_8h(self):
        # Entry 23:00 day 0, exit 01:00 day 1: crosses 00:00 day 1 exactly once.
        times = generate_settlement_times(self.DAY0, self.DAY0 + 48 * self.H, 8)
        self.assertAlmostEqual(
            funding_cost("long", self.DAY0 + 23 * self.H, self.DAY0 + 25 * self.H, 0.0001, times),
            0.0001,
        )

    def test_entry_and_exit_on_same_settlement(self):
        times = generate_settlement_times(self.DAY0, self.DAY0 + 48 * self.H, 8)
        self.assertEqual(
            funding_cost("long", self.DAY0 + 8 * self.H, self.DAY0 + 8 * self.H, 0.0001, times),
            0.0,
        )

    def test_no_crossing_between_settlements(self):
        times = generate_settlement_times(self.DAY0, self.DAY0 + 48 * self.H, 8)
        self.assertEqual(
            funding_cost("long", self.DAY0 + 1 * self.H, self.DAY0 + 7 * self.H, 0.0001, times),
            0.0,
        )


if __name__ == "__main__":
    unittest.main()
