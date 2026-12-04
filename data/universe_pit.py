CANDLE_INTERVAL_MS = 3600 * 1000

CANDLE_FIELDS = [
    "ts",
    "open",
    "high",
    "low",
    "close",
    "vol",
    "volCcy",
    "volCcyQuote",
    "confirm",
]

CANDLE_TS = 0
CANDLE_OPEN = 1
CANDLE_HIGH = 2
CANDLE_LOW = 3
CANDLE_CLOSE = 4
CANDLE_VOL = 5
CANDLE_VOLCCY = 6
CANDLE_VOLCCYQUOTE = 7
CANDLE_CONFIRM = 8

MAX_MISSING_ALLOWED = 2

def _require_hour_aligned(ts, name):
    ts = int(ts)
    if ts % CANDLE_INTERVAL_MS != 0:
        raise ValueError(
            "%s must be aligned to the start of a 1H candle, got %d" % (name, ts)
        )
    return ts

def _is_closed_confirmed_candle(candle, decision_ts):
    if candle is None:
        return False
    if len(candle) != 9:
        return False
    confirm = candle[CANDLE_CONFIRM]
    if confirm != "1" and confirm != 1:
        return False
    try:
        ts = int(candle[CANDLE_TS])
    except (ValueError, TypeError):
        return False
    if ts + CANDLE_INTERVAL_MS > decision_ts:
        return False
    return True

def build_universe(
    candles_by_symbol,
    decision_ts,
    min_turnover_usd=60_000_000,
    lookback_hours=24,
):
    decision_ts = _require_hour_aligned(decision_ts, "decision_ts")
    lookback_hours = int(lookback_hours)
    if lookback_hours <= 0:
        raise ValueError("lookback_hours must be > 0")
    last_closed_start = decision_ts - CANDLE_INTERVAL_MS
    expected = [
        last_closed_start - (lookback_hours - 1 - i) * CANDLE_INTERVAL_MS
        for i in range(lookback_hours)
    ]
    expected_set = set(expected)
    included = []
    excluded = []
    for symbol in sorted(candles_by_symbol.keys()):
        raw_list = candles_by_symbol.get(symbol) or []
        by_ts = {}
        for candle in raw_list:
            if len(candle) != 9:
                continue
            if candle[CANDLE_CONFIRM] != "1" and candle[CANDLE_CONFIRM] != 1:
                continue
            try:
                ts = int(candle[CANDLE_TS])
            except (ValueError, TypeError):
                continue
            if ts + CANDLE_INTERVAL_MS > decision_ts:
                continue
            if ts not in expected_set:
                continue
            if ts not in by_ts:
                by_ts[ts] = candle
        missing_ts = [ts for ts in expected if ts not in by_ts]
        missing_count = len(missing_ts)
        turnover = 0.0
        used = 0
        for ts in expected:
            candle = by_ts.get(ts)
            if candle is None:
                continue
            try:
                turnover += float(candle[CANDLE_VOLCCYQUOTE])
            except (ValueError, TypeError, IndexError):
                missing_count += 1
                continue
            used += 1
        if missing_count > MAX_MISSING_ALLOWED:
            excluded.append(
                {
                    "symbol": symbol,
                    "turnover_usd": turnover,
                    "candles_used": used,
                    "missing": missing_count,
                    "reason": "missing_candles:%d>2" % missing_count,
                }
            )
            continue
        if turnover < float(min_turnover_usd):
            excluded.append(
                {
                    "symbol": symbol,
                    "turnover_usd": turnover,
                    "candles_used": used,
                    "missing": missing_count,
                    "reason": "turnover_below_threshold",
                }
            )
            continue
        included.append(
            {
                "symbol": symbol,
                "turnover_usd": turnover,
                "candles_used": used,
                "missing": missing_count,
                "reason": "included",
            }
        )
    included.sort(key=lambda x: x["turnover_usd"], reverse=True)
    excluded.sort(key=lambda x: x["symbol"])
    return {
        "decision_ts": decision_ts,
        "min_turnover_usd": float(min_turnover_usd),
        "lookback_hours": lookback_hours,
        "included": included,
        "excluded": excluded,
    }

def build_universe_history(
    candles_by_symbol,
    start_ts,
    end_ts,
    min_turnover_usd=60_000_000,
    lookback_hours=24,
):
    start_ts = _require_hour_aligned(start_ts, "start_ts")
    end_ts = _require_hour_aligned(end_ts, "end_ts")
    if end_ts < start_ts:
        raise ValueError("end_ts must be >= start_ts")
    history = {}
    decision_ts = start_ts
    while decision_ts <= end_ts:
        history[decision_ts] = build_universe(
            candles_by_symbol,
            decision_ts,
            min_turnover_usd=min_turnover_usd,
            lookback_hours=lookback_hours,
        )
        decision_ts += CANDLE_INTERVAL_MS
    listing = []
    ended = []
    for symbol in sorted(candles_by_symbol.keys()):
        raw_list = candles_by_symbol.get(symbol) or []
        confirmed_ts_list = []
        for candle in raw_list:
            if len(candle) != 9:
                continue
            if candle[CANDLE_CONFIRM] != "1" and candle[CANDLE_CONFIRM] != 1:
                continue
            try:
                confirmed_ts_list.append(int(candle[CANDLE_TS]))
            except (ValueError, TypeError):
                continue
        if not confirmed_ts_list:
            listing.append(
                {
                    "symbol": symbol,
                    "first_candle_ts": None,
                    "note": "no_confirmed_candles",
                }
            )
            ended.append(
                {
                    "symbol": symbol,
                    "last_candle_ts": None,
                    "note": "no_confirmed_candles",
                }
            )
            continue
        first_ts = min(confirmed_ts_list)
        last_ts = max(confirmed_ts_list)
        if first_ts > start_ts:
            listing.append(
                {
                    "symbol": symbol,
                    "first_candle_ts": first_ts,
                    "note": "listed_after_history_start",
                }
            )
        else:
            listing.append(
                {
                    "symbol": symbol,
                    "first_candle_ts": first_ts,
                    "note": "present_at_history_start",
                }
            )
        if last_ts + CANDLE_INTERVAL_MS < end_ts:
            ended.append(
                {
                    "symbol": symbol,
                    "last_candle_ts": last_ts,
                    "note": "data_ended_before_history_end",
                }
            )
        else:
            ended.append(
                {
                    "symbol": symbol,
                    "last_candle_ts": last_ts,
                    "note": "present_at_history_end",
                }
            )
    survivorship_log = {
        "history_start_ts": start_ts,
        "history_end_ts": end_ts,
        "listing": listing,
        "ended": ended,
        "warning": "Coins with no candles in current OKX instruments (for example delisted FTT, SRM returning 51001) are absent from candles_by_symbol and cannot be recovered. Survivorship bias remains.",
    }
    return {
        "history": history,
        "survivorship_log": survivorship_log,
    }
