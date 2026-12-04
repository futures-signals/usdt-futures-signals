"""Point-in-time regime table for the backtest. Uses the user's classifier in-memory (never writes state files).
Breadth definition (HYPOTHESIS, not documented in the original files): share of the top 20 universe coins by turnover (turnover >= 60M at t, PREREG section 7: top 20)
whose last closed 1H close is above their EMA50. Funding inputs are passed as unknown (None), so the funding-extreme rule is inactive.
The classifier expects the last candle to be the forming one (at_index <= len-2). We append a COPY of the last closed candle as the
placeholder, so no future candle is ever passed.
"""
import copy
from regime import classifier as C

HOUR_MS = 3600 * 1000
WINDOW = 600
BREADTH_TOP_N = 20

def _to_dict(c):
    return {"start": int(c[0]), "open": float(c[1]), "high": float(c[2]), "low": float(c[3]), "close": float(c[4])}

def _closed(candles, decision_ts):
    return [c for c in candles if (c[8] == "1" or c[8] == 1) and int(c[0]) + HOUR_MS <= decision_ts]

def compute_regime_table(candles_by_symbol, decision_times, btc_symbol="BTCUSDT", min_turnover=60_000_000, window=WINDOW):
    """Returns {symbol: {decision_ts: regime}} and {'__market__': {decision_ts: regime}}. Must be called in time order."""
    state = {"market_regime": "RANGE", "market_regime_pending": None, "market_regime_pending_count": 0,
             "coin_regimes": {}, "updated_at": None, "mode": "backtest"}
    by_sym = {s: sorted(cs, key=lambda c: int(c[0])) for s, cs in candles_by_symbol.items()}
    out = {s: {} for s in by_sym}
    out["__market__"] = {}
    for dts in sorted(decision_times):
        C.clear_adx_cache()   # cache key is last ts/close/len; never reuse across times
        vis = {}
        for s, cs in by_sym.items():
            v = _closed(cs[-(window + 50):] if False else [c for c in cs if int(c[0]) < dts][-(window + 30):], dts)[-window:]
            if v:
                vis[s] = v
        if btc_symbol not in vis:
            continue
        def dl(v):
            d = [_to_dict(c) for c in v]
            return d + [copy.deepcopy(d[-1])]
        turnover = {}
        for s, v in vis.items():
            last24 = v[-24:]
            turnover[s] = sum(float(c[7]) for c in last24) if len(last24) == 24 else 0.0
        universe = sorted([s for s, t in turnover.items() if t >= min_turnover], key=lambda s: -turnover[s])[:BREADTH_TOP_N]
        above = 0; tot = 0
        for s in universe:
            d = [_to_dict(c) for c in vis[s]]
            closes = [x["close"] for x in d]
            e = C.ema_series(closes, 50)[-1]
            if e is not None:
                tot += 1; above += 1 if closes[-1] > e else 0
        breadth = 100.0 * above / tot if tot else None
        btc = dl(vis[btc_symbol]); at = len(btc) - 2
        mreg, _ = C.classify_market(btc, breadth, at if breadth is not None else None, None, [], at, state)
        out["__market__"][dts] = mreg
        for s in vis:
            d = dl(vis[s]); a = len(d) - 2
            r, _ = C.classify_coin(s, d, mreg, a, state, turnover.get(s), turnover_at_index=a)
            out[s][dts] = r
    return out

def make_regime_fn(table, symbol):
    """regime(visible) -> regime at decision time = last visible candle start + 1h. Unknown -> NO_TRADE."""
    tbl = table.get(symbol, {})
    def fn(visible):
        if not visible:
            return "NO_TRADE"
        return tbl.get(int(visible[-1][0]) + HOUR_MS, "NO_TRADE")
    return fn
