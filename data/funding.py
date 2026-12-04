import math

DAY_MS = 24 * 3600 * 1000
HOUR_MS = 3600 * 1000

def generate_settlement_times(start_ts, end_ts, interval_hours, anchor_ts=0):
    if interval_hours not in (4, 8):
        raise ValueError("interval_hours must be 4 or 8")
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

def to_rate_per_period(published_rate, interval_hours, published_is_per_period=True):
    if interval_hours not in (4, 8):
        raise ValueError("interval_hours must be 4 or 8")
    rate = float(published_rate)
    if published_is_per_period:
        return rate
    return rate * (interval_hours / 8.0)

def funding_cost(side, entry_ts, exit_ts, rate_per_period, settlement_times):
    if entry_ts is None or exit_ts is None:
        raise ValueError("entry_ts and exit_ts are required")
    entry_ts = int(entry_ts)
    exit_ts = int(exit_ts)
    if exit_ts < entry_ts:
        raise ValueError("exit_ts must be >= entry_ts")
    s = str(side).strip().lower()
    if s not in ("long", "short"):
        raise ValueError("side must be 'long' or 'short'")
    if settlement_times is None:
        raise ValueError("settlement_times is required: a sorted list of real settlement timestamps in ms")
    times = sorted(int(t) for t in settlement_times)
    count = 0
    for t in times:
        if entry_ts < t <= exit_ts:
            count += 1
    signed = count * float(rate_per_period)
    if s == "short":
        signed = -signed
    return signed

def funding_cost_for_interval(
    side, entry_ts, exit_ts, rate_per_period, interval_hours, anchor_ts=0
):
    times = generate_settlement_times(int(entry_ts), int(exit_ts), interval_hours, anchor_ts=anchor_ts)
    return funding_cost(side, entry_ts, exit_ts, rate_per_period, times)
