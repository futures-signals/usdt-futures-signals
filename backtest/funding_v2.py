import math
import unittest

DAY_MS = 24 * 3600 * 1000
HOUR_MS = 3600 * 1000
SUPPORTED_INTERVAL_HOURS = (1, 2, 4, 8)

def _parse_settlement(item):
    if isinstance(item, dict):
        if "timestamp" in item and "rate" in item:
            return int(item["timestamp"]), float(item["rate"])
        if "fundingTime" in item and "fundingRate" in item:
            return int(item["fundingTime"]), float(item["fundingRate"])
        raise ValueError("Settlement dict must have (timestamp, rate) or (fundingTime, fundingRate)")
    ts, rate = item
    return int(ts), float(rate)

def generate_settlement_times(start_ts, end_ts, interval_hours, anchor_ts=0):
    if interval_hours not in SUPPORTED_INTERVAL_HOURS:
        raise ValueError("interval_hours must be one of %s" % (SUPPORTED_INTERVAL_HOURS,))
    if end_ts < start_ts:
        raise ValueError("end_ts must be >= start_ts")
    start_ts = int(start_ts)
    end_ts = int(end_ts)
    anchor_ts = int(anchor_ts)
    interval_ms = int(interval_hours * HOUR_MS)
    if start_ts <= anchor_ts:
        first = anchor_ts
    else:
        steps = math.ceil((start_ts - anchor_ts) / interval_ms)
        first = anchor_ts + steps * interval_ms
    times = []
    t = first
    while t <= end_ts:
        times.append(t)
        t += interval_ms
    return times

def funding_cost(side, entry_ts, exit_ts, settlements):
    if entry_ts is None or exit_ts is None:
        raise ValueError("entry_ts and exit_ts are required")
    entry_ts = int(entry_ts)
    exit_ts = int(exit_ts)
    if exit_ts < entry_ts:
        raise ValueError("exit_ts must be >= entry_ts")
    s = str(side).strip().lower()
    if s not in ("long", "short"):
        raise ValueError("side must be 'long' or 'short'")
    if settlements is None:
        raise ValueError("settlements is required: list of (timestamp_ms, rate_for_that_settlement)")
    parsed = sorted((_parse_settlement(x) for x in settlements), key=lambda p: p[0])
    total = 0.0
    used = []
    for ts, rate in parsed:
        if entry_ts < ts <= exit_ts:
            total += rate
            used.append((ts, rate))
    if s == "short":
        total = -total
    return total

def funding_cost_detailed(side, entry_ts, exit_ts, settlements):
    cost = funding_cost(side, entry_ts, exit_ts, settlements)
    parsed = sorted((_parse_settlement(x) for x in settlements), key=lambda p: p[0])
    used = [(ts, rate) for ts, rate in parsed if int(entry_ts) < ts <= int(exit_ts)]
    return {
        "cost": cost,
        "settlements_used": used,
        "settlements_count": len(used),
        "funding_source": "real",
    }

def fallback_funding_cost(side, entry_ts, exit_ts, assumed_rate_per_8h, interval_hours=8):
    if entry_ts is None or exit_ts is None:
        raise ValueError("entry_ts and exit_ts are required")
    entry_ts = int(entry_ts)
    exit_ts = int(exit_ts)
    if exit_ts < entry_ts:
        raise ValueError("exit_ts must be >= entry_ts")
    s = str(side).strip().lower()
    if s not in ("long", "short"):
        raise ValueError("side must be 'long' or 'short'")
    if interval_hours not in SUPPORTED_INTERVAL_HOURS:
        raise ValueError("interval_hours must be one of %s" % (SUPPORTED_INTERVAL_HOURS,))
    times = generate_settlement_times(entry_ts, exit_ts, interval_hours)
    count = sum(1 for t in times if entry_ts < t <= exit_ts)
    rate_per_period = float(assumed_rate_per_8h) * (interval_hours / 8.0)
    total = count * rate_per_period
    if s == "short":
        total = -total
    return total

def settlement_list_complete(entry_ts, exit_ts, settlements, tolerance=1.5, window_hours=48):
    """True only if the settlement list shows no hole around the trade. Method (a design choice, tested on synthetic cases only):
    take the last settlement at or before entry and the first at or after exit (both must exist), then every gap between consecutive settlements
    in between must be at most 1.5 x the smallest gap seen within 48 h around the trade, and that smallest gap must be at most 8 h.
    The interval is read from the data (1h, 2h, 4h or 8h, it differs per coin and over time), not hardcoded. Also catches a missing settlement
    inside a hold shorter than 8 h. Conservative: at a schedule change (for example 8h to 4h) or a short hold between two settlements of a coin
    with a hole elsewhere nearby, it may say 'not complete' and the trade is then labelled assumed."""
    ts = sorted({t for t, _ in (_parse_settlement(x) for x in (settlements or []))})
    if not ts:
        return False
    before = [t for t in ts if t <= entry_ts]; after = [t for t in ts if t >= exit_ts]
    if not before or not after:
        return False
    lo, hi = before[-1], after[0]
    w = window_hours * HOUR_MS
    near = [t for t in ts if lo - w <= t <= hi + w]
    local = [b - a for a, b in zip(near, near[1:])]
    seg = [t for t in ts if lo <= t <= hi]
    seg_gaps = [b - a for a, b in zip(seg, seg[1:])]
    if not local:
        return lo == hi   # one settlement exactly on both entry and exit
    m = min(local)
    if m > 8 * HOUR_MS:
        return False
    return all(g <= tolerance * m for g in seg_gaps)

def funding_cost_auto(
    side,
    entry_ts,
    exit_ts,
    settlements,
    assumed_rate_per_8h,
    interval_hours=8,
    coverage_start_ts=None,
    coverage_end_ts=None,
):
    entry_ts = int(entry_ts)
    exit_ts = int(exit_ts)
    if coverage_start_ts is not None and coverage_end_ts is not None:
        covered = entry_ts >= int(coverage_start_ts) and exit_ts <= int(coverage_end_ts)
    elif settlements:
        parsed = sorted((_parse_settlement(x) for x in settlements), key=lambda p: p[0])
        covered = entry_ts >= parsed[0][0] and exit_ts <= parsed[-1][0]
    else:
        covered = False
    if covered:
        covered = settlement_list_complete(entry_ts, exit_ts, settlements)   # a hole in the list is never counted as zero funding
    if covered:
        detail = funding_cost_detailed(side, entry_ts, exit_ts, settlements)
        detail["funding_source"] = "real"
        return detail
    cost = fallback_funding_cost(side, entry_ts, exit_ts, assumed_rate_per_8h, interval_hours=interval_hours)
    times = generate_settlement_times(entry_ts, exit_ts, interval_hours)
    used_count = sum(1 for t in times if entry_ts < t <= exit_ts)
    return {
        "cost": cost,
        "settlements_used": [],
        "settlements_count": used_count,
        "funding_source": "assumed",
    }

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

if __name__ == "__main__":
    unittest.main()
