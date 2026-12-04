import math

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
        pts = [entry_ts] + sorted(ts for ts, _ in (_parse_settlement(x) for x in (settlements or [])) if entry_ts < ts <= exit_ts) + [exit_ts]
        if any(b - a > 8 * HOUR_MS for a, b in zip(pts, pts[1:])):
            covered = False   # gap in the settlement list: do not silently count it as zero funding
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
