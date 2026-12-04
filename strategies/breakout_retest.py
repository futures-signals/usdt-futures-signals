"""Strategy 1 (PREREGISTRATION): TREND_UP breakout + retest, 1H-only variant.
Deviation from the pre-registered text: the 15m bullish confirmation is NOT used here (separate side test);
the confirmation is the retest candle closing above the breakout level and above its own open.
Frozen params: lookback 20, retest tolerance 0.3 ATR, stop 0.5 ATR below retest low, target 1.5R, ATR 14 (Wilder).
"""
LOOKBACK = 20
RETEST_ATR = 0.3
STOP_ATR = 0.5
TARGET_R = 1.5
ATR_PERIOD = 14
MAX_BARS_AFTER_BREAKOUT = 12

def _f(c, i):
    return float(c[i])

def atr(candles, period=ATR_PERIOD):
    if len(candles) < period + 1:
        return None
    trs = []
    for i in range(1, len(candles)):
        h, l, pc = _f(candles[i], 2), _f(candles[i], 3), _f(candles[i - 1], 4)
        trs.append(max(h - l, abs(h - pc), abs(l - pc)))
    a = sum(trs[:period]) / period
    for tr in trs[period:]:
        a = (a * (period - 1) + tr) / period
    return a

class BreakoutRetestLong:
    def __init__(self, require_regime="TREND_UP", target_r=TARGET_R):
        self.require_regime = require_regime
        self.target_r = float(target_r)
        self._used = set()   # breakout bar timestamps already traded

    def signal(self, candles, regime):
        if self.require_regime is not None and regime != self.require_regime:
            return None
        n = len(candles)
        if n < LOOKBACK + ATR_PERIOD + 2:
            return None
        k = n - 1
        a = atr(candles)
        if not a or a <= 0:
            return None
        last = candles[k]
        for b in range(k - 1, max(k - 1 - MAX_BARS_AFTER_BREAKOUT, LOOKBACK - 1), -1):
            level = max(_f(candles[j], 2) for j in range(b - LOOKBACK, b))
            if _f(candles[b], 4) <= level:
                continue
            bts = int(candles[b][0])
            if bts in self._used:
                continue
            between = candles[b + 1:k + 1]
            if any(_f(c, 4) < level for c in between):
                continue
            low_k = _f(last, 3)
            tol = RETEST_ATR * a
            if not (level - tol <= low_k <= level + tol):
                continue
            if not (_f(last, 4) > level and _f(last, 4) > _f(last, 1)):
                continue
            retest_low = min(_f(c, 3) for c in between)
            stop = retest_low - STOP_ATR * a
            entry_ref = _f(last, 4)
            risk = entry_ref - stop
            if risk <= 0:
                continue
            self._used.add(bts)
            return {"side": "long", "stop": stop, "targets": [entry_ref + self.target_r * risk], "breakout_ts": bts, "level": level}
        return None
