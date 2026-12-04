"""
scanner/filters_1h.py
فلتر 1H - الخمس شروط الرقمية
- الترند EMA 200
- الكسر Donchian 50
- قوة الكسر: حجم + جسم
- RSI
- Funding
"""

from typing import Dict, Any, Optional, Tuple

EMA_PERIOD = 200
DONCHIAN_PERIOD = 50
RSI_PERIOD = 14
ATR_PERIOD = 14
RSI_LONG_MIN = 50
RSI_LONG_MAX = 75
RSI_SHORT_MIN = 25
RSI_SHORT_MAX = 50
VOLUME_MULT = 1.2
BODY_MIN_RATIO = 0.4
EMA_DISTANCE_ATR = 0.5
FUNDING_MAX = 0.0005

def check_trend(close: float, ema200: float, atr: float) -> Optional[str]:
    if ema200 is None or atr is None:
        return None
    if close > ema200 and abs(close - ema200) > EMA_DISTANCE_ATR * atr:
        return "LONG"
    if close < ema200 and abs(close - ema200) > EMA_DISTANCE_ATR * atr:
        return "SHORT"
    return None

def check_breakout(close: float, prev_highs: list, prev_lows: list, direction: str) -> bool:
    if not prev_highs or not prev_lows:
        return False
    highest_50 = max(prev_highs)
    lowest_50 = min(prev_lows)
    if direction == "LONG":
        return close > highest_50
    if direction == "SHORT":
        return close < lowest_50
    return False

def check_strength(open_p: float, close: float, high: float, low: float, volume: float, vol_avg: float) -> Tuple[bool, str]:
    if vol_avg is None or vol_avg == 0:
        return False, "لا توجد بيانات حجم"
    if volume < VOLUME_MULT * vol_avg:
        return False, f"الحجم {volume:.0f} < {VOLUME_MULT}x المتوسط {vol_avg:.0f}"
    body = abs(close - open_p)
    rng = high - low
    if rng <= 0:
        return False, "نطاق الشمعة صفر"
    if body < BODY_MIN_RATIO * rng:
        return False, f"جسم الشمعة {body:.2f} < {BODY_MIN_RATIO*100}% من النطاق {rng:.2f}"
    return True, "قوة الكسر OK"

def check_rsi(rsi: float, direction: str) -> Tuple[bool, str]:
    if rsi is None:
        return False, "لا توجد RSI"
    if direction == "LONG":
        if RSI_LONG_MIN <= rsi <= RSI_LONG_MAX:
            return True, f"RSI {rsi:.1f} في نطاق LONG"
        return False, f"RSI {rsi:.1f} خارج نطاق LONG [{RSI_LONG_MIN}-{RSI_LONG_MAX}]"
    if direction == "SHORT":
        if RSI_SHORT_MIN <= rsi <= RSI_SHORT_MAX:
            return True, f"RSI {rsi:.1f} في نطاق SHORT"
        return False, f"RSI {rsi:.1f} خارج نطاق SHORT [{RSI_SHORT_MIN}-{RSI_SHORT_MAX}]"
    return False, "اتجاه غير معروف"

def check_funding(funding: float) -> Tuple[bool, str]:
    if abs(funding) > FUNDING_MAX:
        return False, f"Funding {funding*100:.4f}% > {FUNDING_MAX*100:.4f}%"
    return True, f"Funding {funding*100:.4f}% محايد"

def check_all_1h(candle: Dict[str, Any], prev_highs: list, prev_lows: list, ema200: float, rsi: float, atr: float, vol_avg: float, funding: float) -> Tuple[bool, Optional[str], Dict[str, Any]]:
    """
    ترجع (passed, direction, details)
    """
    close = candle["close"]
    open_p = candle["open"]
    high = candle["high"]
    low = candle["low"]
    volume = candle["volume"]
    details = {}

    # 1. الترند
    direction = check_trend(close, ema200, atr)
    if direction is None:
        return False, None, {"reason": "لا يوجد ترند واضح - السعر قريب من EMA 200"}
    details["trend"] = direction

    # 2. الكسر
    if not check_breakout(close, prev_highs, prev_lows, direction):
        return False, None, {"reason": f"لا يوجد كسر - {direction} لم يكسر قمة/قاع 50"}
    details["breakout"] = True

    # 3. قوة الكسر
    ok, msg = check_strength(open_p, close, high, low, volume, vol_avg)
    if not ok:
        return False, None, {"reason": msg}
    details["strength"] = msg

    # 4. RSI
    ok, msg = check_rsi(rsi, direction)
    if not ok:
        return False, None, {"reason": msg}
    details["rsi"] = msg

    # 5. Funding
    ok, msg = check_funding(funding)
    if not ok:
        return False, None, {"reason": msg}
    details["funding"] = msg

    return True, direction, details
