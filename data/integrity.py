"""Candle integrity checks. Candle = [ts,o,h,l,c,vol,volCcy,volCcyQuote,confirm] (strings). Returns a list of problem dicts."""
H = 3600 * 1000

def check_candles(candles, interval_ms=H, max_gap_bars=2):
    problems = []
    seen = set()
    prev = None
    for i, c in enumerate(candles):
        if len(c) != 9:
            problems.append({"i": i, "kind": "bad_length"}); continue
        try:
            ts = int(c[0]); o, h, l, cl = (float(c[k]) for k in (1, 2, 3, 4)); vol = float(c[5]); q = float(c[7])
        except (ValueError, TypeError):
            problems.append({"i": i, "kind": "unparsable"}); continue
        if ts % interval_ms != 0:
            problems.append({"i": i, "ts": ts, "kind": "misaligned"})
        if ts in seen:
            problems.append({"i": i, "ts": ts, "kind": "duplicate"})
        seen.add(ts)
        if min(o, h, l, cl) <= 0:
            problems.append({"i": i, "ts": ts, "kind": "non_positive_price"})
        if h < max(o, cl, l) or l > min(o, cl, h):
            problems.append({"i": i, "ts": ts, "kind": "impossible_ohlc"})
        if vol < 0 or q < 0:
            problems.append({"i": i, "ts": ts, "kind": "negative_volume"})
        if c[8] not in ("0", "1", 0, 1):
            problems.append({"i": i, "ts": ts, "kind": "bad_confirm"})
        if prev is not None:
            if ts < prev:
                problems.append({"i": i, "ts": ts, "kind": "out_of_order"})
            elif ts > prev and (ts - prev) // interval_ms - 1 > max_gap_bars:
                problems.append({"i": i, "ts": ts, "kind": "gap", "missing_bars": (ts - prev) // interval_ms - 1})
        prev = ts if prev is None or ts > prev else prev
    return problems
