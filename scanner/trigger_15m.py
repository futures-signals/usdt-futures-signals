"""
scanner/trigger_15m.py
تأكيد 15m - إعادة الاختبار
- منطقة إعادة الاختبار: ATR * 1.0
- شمعة تأكيد: إغلاق جوه المنطقة، جسم في اتجاه الصفقة، ذيل < 30%
- EMA 50 على 15m
- الستوب: إعادة اختبار +/- ATR * 0.5
- الأهداف: 1.5R و 2.5R
"""

from typing import Dict, Any, Optional, Tuple

RETEST_ATR_MULT = 1.0
STOP_ATR_MULT = 0.5
TARGET1_R = 1.5
TARGET2_R = 2.5
MIN_RR = 1.5
EMA_15M_PERIOD = 50
WATCHLIST_HOURS = 4  # 16 شمعة 15m

def check_retest_zone(m15_candle: Dict[str, Any], breakout_price: float, atr15: float, direction: str) -> bool:
    low = m15_candle["low"]
    high = m15_candle["high"]
    close = m15_candle["close"]
    if direction == "LONG":
        zone_low = breakout_price - RETEST_ATR_MULT * atr15
        zone_high = breakout_price
        return low <= zone_high and close >= zone_low
    else:
        zone_low = breakout_price
        zone_high = breakout_price + RETEST_ATR_MULT * atr15
        return high >= zone_low and close <= zone_high

def check_confirmation_candle(m15_candle: Dict[str, Any], atr15: float, ema50_15: float, direction: str, breakout_price: float) -> Tuple[bool, str]:
    open_p = m15_candle["open"]
    close = m15_candle["close"]
    high = m15_candle["high"]
    low = m15_candle["low"]
    rng = high - low
    if rng <= 0:
        return False, "نطاق الشمعة صفر"
    if direction == "LONG":
        zone_low = breakout_price - RETEST_ATR_MULT * atr15
        if close < zone_low:
            return False, "كسر فشل - أغلق تحت منطقة إعادة الاختبار"
        if close <= open_p:
            return False, "شمعة هابطة - مش تأكيد LONG"
        lower_wick = open_p - low if close >= open_p else close - low
        if lower_wick > 0.3 * rng:
            return False, f"ذيل سفلي كبير {lower_wick:.2f} > 30% من النطاق"
        if close < ema50_15:
            return False, f"أغلق تحت EMA 50 على 15m {ema50_15:.2f}"
        return True, "تأكيد LONG OK"
    else:
        zone_high = breakout_price + RETEST_ATR_MULT * atr15
        if close > zone_high:
            return False, "كسر فشل - أغلق فوق منطقة إعادة الاختبار"
        if close >= open_p:
            return False, "شمعة صاعدة - مش تأكيد SHORT"
        upper_wick = high - open_p if close <= open_p else high - close
        if upper_wick > 0.3 * rng:
            return False, f"ذيل علوي كبير {upper_wick:.2f} > 30% من النطاق"
        if close > ema50_15:
            return False, f"أغلق فوق EMA 50 على 15m {ema50_15:.2f}"
        return True, "تأكيد SHORT OK"

def calc_entry_stop_targets(entry_price: float, retest_low_or_high: float, atr15: float, direction: str) -> Dict[str, Any]:
    if direction == "LONG":
        stop = retest_low_or_high - STOP_ATR_MULT * atr15
        R = entry_price - stop
        if R <= 0:
            return {"valid": False, "reason": "R <= 0"}
        target1 = entry_price + TARGET1_R * R
        target2 = entry_price + TARGET2_R * R
        rr = TARGET2_R
    else:
        stop = retest_low_or_high + STOP_ATR_MULT * atr15
        R = stop - entry_price
        if R <= 0:
            return {"valid": False, "reason": "R <= 0"}
        target1 = entry_price - TARGET1_R * R
        target2 = entry_price - TARGET2_R * R
        rr = TARGET2_R
    if rr < MIN_RR:
        return {"valid": False, "reason": f"RR {rr} < {MIN_RR}"}
    return {
        "valid": True,
        "entry": entry_price,
        "stop": stop,
        "target1": target1,
        "target2": target2,
        "R": R,
        "rr": rr,
        "entry_zone": [entry_price - 0.2 * R, entry_price + 0.2 * R] if direction == "LONG" else [entry_price - 0.2 * R, entry_price + 0.2 * R],
    }
