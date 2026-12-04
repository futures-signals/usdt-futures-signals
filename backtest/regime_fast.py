"""Incremental point-in-time regime table. Same rules, same output as backtest.regime_series.compute_regime_table,
but indicators (EMA50/200, ATR, ADX, Bollinger width) are computed ONCE per coin over its full closed history and then looked up by index.
All indicators are causal (value at i uses candles <= i only), so a lookup at i equals a computation on candles[:i+1]. Tested:
(1) exact equality with regime_series when history < 600 candles, (2) equality with the real classifier on each full prefix,
(3) truncating the future changes nothing.
DIFFERENCE vs regime_series (documented, small): regime_series recomputes on the last 600 candles, so the EMA seed is the SMA of the window start;
here the seed is the SMA of the coin's first candles. EMA50 and Wilder ADX/ATR forget the seed within about 300 bars (error below 1e-9 relative).
EMA200 forgets it slower: after 600 candles the seed weight is (1-2/201)^400 = about 1.8%, so values may differ in the 3rd to 4th digit.
Cost: O(candles) per coin once, then O(coins) per decision time plus an O(100) percentile, instead of O(600 x coins) with a full indicator rebuild.
"""
from bisect import bisect_right
from regime import classifier as C
from backtest.regime_series import BREADTH_TOP_N, HOUR_MS

CF = C.CONFIG
# Pre-registered variants. Only the keys listed override the classifier CONFIG. [CHOICE] values, not verified.
VARIANTS = {
    "v1_draft": {},   # original thresholds, kept only so the old result can be reproduced
    "v2_inputs_based": {"EMA_SLOPE_TREND": 0.10, "BREADTH_EXTREME_HIGH": None, "MIN_BREADTH_UNIVERSE": 15},
}

def _cfg(variant):
    c = dict(CF); c.update({"MIN_BREADTH_UNIVERSE": 0})
    c.update(VARIANTS[variant] if isinstance(variant, str) else variant)
    return c

class CoinSeries:
    def __init__(self, candles):
        cs = sorted([c for c in candles if (c[8] == "1" or c[8] == 1)], key=lambda c: int(c[0]))
        self.ends = [int(c[0]) + HOUR_MS for c in cs]          # close time of each closed candle
        self.close = [float(c[4]) for c in cs]
        high = [float(c[2]) for c in cs]; low = [float(c[3]) for c in cs]
        self.quote = [float(c[7]) for c in cs]
        self.ema50 = C.ema_series(self.close, CF["EMA_FAST"])
        self.ema200 = C.ema_series(self.close, CF["EMA_SLOW"])
        self.atr = C.calc_atr_series(high, low, self.close, CF["ATR_PERIOD"])
        self.adx = C.calc_adx(high, low, self.close, CF["ADX_PERIOD"])
        self.boll = C.calc_bollinger_width(self.close, CF["BOLLINGER_PERIOD"], CF["BOLLINGER_STD"])
        # running 24-candle quote sum (same definition as regime_series: last 24 closed candles by count)
        self.t24 = [0.0] * len(cs); run = 0.0
        for i, q in enumerate(self.quote):
            run += q
            if i >= 24: run -= self.quote[i - 24]
            self.t24[i] = run if i >= 23 else 0.0
    def idx_at(self, dts):
        return bisect_right(self.ends, dts) - 1       # last candle with start+1h <= dts, -1 if none
    def slope(self, i):
        return C.calc_ema_slope(self.ema50, self.atr, CF["EMA_SLOPE_LOOKBACK"], i)

def features(s, i):
    """Classifier inputs for coin series s at closed-candle index i."""
    return {"adx": s.adx[i], "slope": s.slope(i), "atr_pct": C.calc_atr_percentile(s.atr, i, CF["ATR_PERCENTILE_LOOKBACK"]),
            "boll_pct": C.calc_bollinger_width_percentile(s.boll, i, CF["BOLLINGER_PERCENTILE_LOOKBACK"]),
            "e200": s.ema200[i], "close": s.close[i], "e50": s.ema50[i]}

def _market(btc, i, breadth, state, cf=CF, why=None):
    w = why if why is not None else {}
    if i < CF["MIN_CANDLES"]:
        w["r"] = "warmup"
        return "NO_TRADE"
    ev = {}
    if i >= 24:
        b0 = btc.close[i - 24]
        if b0 != 0 and (btc.close[i] - b0) / b0 * 100.0 < -CF["BTC_CRASH_24H_PCT"]:
            w["r"] = "btc_crash_24h"
            return C._apply_market_hysteresis("NO_TRADE", ev, state, True)[0]
    hi = cf["BREADTH_EXTREME_HIGH"]
    if breadth is not None and (breadth < cf["BREADTH_EXTREME_LOW"] or (hi is not None and breadth > hi)):
        w["r"] = "breadth_extreme"
        return C._apply_market_hysteresis("NO_TRADE", ev, state, True)[0]
    f = features(btc, i)
    adx, slope, ap = f["adx"], f["slope"], f["atr_pct"]
    if ap is not None and adx is not None and ap > CF["ATR_PCT_HIGH_VOL"] and adx < CF["ADX_TREND_ENTER"]:
        w["r"] = "high_vol_no_trend"
        return C._apply_market_hysteresis("NO_TRADE", ev, state, True)[0]
    w["r"] = "candidate_not_no_trade"
    cand = "RANGE"
    if adx is not None and slope is not None and breadth is not None:
        if adx > CF["ADX_TREND_ENTER"] and slope > cf["EMA_SLOPE_TREND"] and breadth > CF["BREADTH_TREND_UP_MIN"]:
            cand = "TREND_UP"
        elif adx > CF["ADX_TREND_ENTER"] and slope < -cf["EMA_SLOPE_TREND"] and breadth < CF["BREADTH_TREND_DOWN_MAX"]:
            cand = "TREND_DOWN"
    return C._apply_market_hysteresis(cand, ev, state, False)[0]

def _coin(sym, s, i, mreg, turnover, state, cf=CF, why=None):
    w = why if why is not None else {}
    if mreg == "NO_TRADE" or i < CF["MIN_CANDLES"]:
        w["r"] = "market_no_trade" if mreg == "NO_TRADE" else "warmup"
        return "NO_TRADE"
    ev = {}
    if turnover < CF["MIN_TURNOVER_24H"]:
        w["r"] = "turnover_below_floor"
        return C._apply_coin_hysteresis(sym, "NO_TRADE", ev, state)[0]
    f = features(s, i)
    adx, slope, e200, close = f["adx"], f["slope"], f["e200"], f["close"]
    if f["atr_pct"] is not None and adx is not None and f["atr_pct"] > CF["ATR_PCT_HIGH_VOL"] and adx < CF["ADX_TREND_ENTER"]:
        w["r"] = "high_vol_no_trend"
        return C._apply_coin_hysteresis(sym, "NO_TRADE", ev, state)[0]
    w["r"] = "candidate_not_no_trade"
    cand = "RANGE"
    if not (adx is None or slope is None or e200 is None):
        if adx > CF["ADX_TREND_ENTER"] and slope > cf["EMA_SLOPE_TREND"] and close > e200:
            cand = "TREND_UP"
        elif adx > CF["ADX_TREND_ENTER"] and slope < -cf["EMA_SLOPE_TREND"] and close < e200:
            cand = "TREND_DOWN"
    return C._apply_coin_hysteresis(sym, cand, ev, state)[0]

def universe_and_breadth(series, idxs, dts, min_turnover, min_universe=0):
    turnover = {s: series[s].t24[i] for s, i in idxs.items()}
    uni = sorted([s for s, t in turnover.items() if t >= min_turnover], key=lambda s: -turnover[s])[:BREADTH_TOP_N]
    above = tot = 0
    for s in uni:
        e = series[s].ema50[idxs[s]]
        if e is not None:
            tot += 1; above += 1 if series[s].close[idxs[s]] > e else 0
    return turnover, (100.0 * above / tot if tot and tot >= min_universe else None)

def compute_regime_table_fast(candles_by_symbol, decision_times, btc_symbol="BTCUSDT", min_turnover=60_000_000, variant="v1_draft", reasons_out=None):
    """Same return shape as regime_series.compute_regime_table. Must be called with the decision times in the set; processed in time order."""
    cf = _cfg(variant)
    series = {s: CoinSeries(cs) for s, cs in candles_by_symbol.items()}
    state = {"market_regime": "RANGE", "market_regime_pending": None, "market_regime_pending_count": 0,
             "coin_regimes": {}, "updated_at": None, "mode": "backtest"}
    out = {s: {} for s in series}; out["__market__"] = {}
    for dts in sorted(decision_times):
        idxs = {s: ser.idx_at(dts) for s, ser in series.items()}
        idxs = {s: i for s, i in idxs.items() if i >= 0}
        if btc_symbol not in idxs:
            continue
        turnover, breadth = universe_and_breadth(series, idxs, dts, min_turnover, cf["MIN_BREADTH_UNIVERSE"])
        mw = {}
        mreg = _market(series[btc_symbol], idxs[btc_symbol], breadth, state, cf, mw)
        out["__market__"][dts] = mreg
        if reasons_out is not None: reasons_out.setdefault("__market__", {})[dts] = mw.get("r", "?")
        for s, i in idxs.items():
            cw = {}
            out[s][dts] = _coin(s, series[s], i, mreg, turnover[s], state, cf, cw)
            if reasons_out is not None: reasons_out.setdefault(s, {})[dts] = cw.get("r", "?")
    return out
