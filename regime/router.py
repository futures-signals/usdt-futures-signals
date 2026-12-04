# regime/router.py
# Strategy Router - النسخة النهائية المعتمدة
# قاعدة: أي كود لا يمكن اختباره بدون lookahead مرفوض
# standard library فقط، لا ثوابت خارج config، لا اختلاق قيم - unknown بدل التخمين
# الدالة الوحيدة: route(market_regime, coin_regime, features) -> dict جاهز لـ signals.json
# نفس الكود في الباكتيست والماسح الحي - لا نسختين

import json
import os
import tempfile
from typing import Dict, Any, Optional, List

# كل الثوابت من config واحد - لا نعرف أي رقم هنا
# لو CONFIG ناقص، نستخدم unknown ولا نختلق
try:
    from regime.classifier import CONFIG
except ImportError:
    # لو شغلنا الملف standalone للاختبار
    CONFIG = {}

# أسماء الاستراتيجيات - ثوابت اسمية، مش أرقام، مسموح بها لأنها ليست قيم ضبط
STRATEGY_BREAKOUT_RETEST = "BREAKOUT_RETEST"
STRATEGY_MEAN_REVERSION = "MEAN_REVERSION"
STRATEGY_NONE = "NO_TRADE"

# أولوية التعارض - [قاعدة ثابتة] مش بارامتر ضبط
# 1. NO_TRADE يتغلب على الكل
# 2. اختلاف market و coin -> نثق في market (السوق كله أقوى من عملة واحدة)
# 3. TREND يتغلب على RANGE لو الاتنين متحققين
PRIORITY_ORDER = ["NO_TRADE", "TREND_UP", "TREND_DOWN", "RANGE"]

# ملف الرفضات - لشاشة الماسح
REJECTED_FILE = "rejected.json"

# ============================================================================
# واجهة الاستراتيجيات - strategies/base.py مختصرة
# أي استراتيجية جديدة لازم تنفذ نفس الواجهة، وإلا Router يرفضها
# ============================================================================
# File: strategies/base.py (الواجهة فقط، التنفيذ في ملفات منفصلة)
# class BaseStrategy:
#     name: str  # اسم الاستراتيجية، مثل "BREAKOUT_RETEST"
#     def check_1h(self, features: Dict[str, Any]) -> tuple[bool, str]:
#         # features من الشمعة المغلقة i-1 فقط
#         # ترجع (passed, reason) - reason يشرح الرفض لو failed
#         ...
#     def check_15m(self, features_15m: Dict[str, Any]) -> tuple[bool, Dict[str, Any]]:
#         # تأكيد 15m، ترجع (confirmed, {entry, stop, target1, target2})
#         ...
#     def calc_score(self, features: Dict[str, Any]) -> int:
#         # Score من 0 لـ 100، من CONFIG فقط
#         ...

class BaseStrategy:
    """واجهة مرجعية - لا تُستخدم مباشرة، الاستراتيجيات الحقيقية ترث منها."""
    name: str = "BASE"

    def check_1h(self, features: Dict[str, Any]) -> tuple:
        raise NotImplementedError("check_1h must be implemented")

    def check_15m(self, features_15m: Dict[str, Any]) -> tuple:
        raise NotImplementedError("check_15m must be implemented")

    def calc_score(self, features: Dict[str, Any]) -> int:
        raise NotImplementedError("calc_score must be implemented")

# ============================================================================
# أدوات مساعدة - كتابة ذرية لـ rejected.json
# ============================================================================

def _atomic_write_json(path: str, data: Any) -> None:
    """كتابة ذرية: نكتب في ملف مؤقت ثم rename، عشان لو عمليتين كتبوا مع بعض، واحد ينجح والتاني يعيد."""
    dir_name = os.path.dirname(path) or "."
    os.makedirs(dir_name, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(dir=dir_name, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        os.replace(tmp_path, path)
    except Exception:
        try:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
        except Exception:
            pass
        raise

def _load_rejected(path: str = REJECTED_FILE) -> List[Dict[str, Any]]:
    if not os.path.exists(path):
        return []
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, list):
            return data
        return []
    except Exception:
        return []

def log_rejection(symbol: str, market_regime: str, coin_regime: str, strategy: str, reason: str, evidences: Dict[str, Any], path: str = REJECTED_FILE) -> None:
    """تسجيل سبب كل رفض في rejected.json لشاشة الماسح - لا نخفي أي رفض."""
    entry = {
        "symbol": symbol,
        "market_regime": market_regime,
        "coin_regime": coin_regime,
        "strategy_attempted": strategy,
        "reason": reason,
        "evidences": evidences,
        "rejected_at": evidences.get("at_index", "unknown"),
    }
    existing = _load_rejected(path)
    existing.append(entry)
    # نحتفظ بآخر 200 رفض فقط عشان الملف ما يكبرش
    existing = existing[-200:]
    _atomic_write_json(path, existing)

def _get_config(key: str, default: Any = "unknown") -> Any:
    """كل الثوابت من CONFIG - لو ناقصة، نرجع unknown ولا نختلق."""
    return CONFIG.get(key, default)

def _guard_features(features: Dict[str, Any]) -> tuple:
    """
    حارس at_index - يرفض الشمعة الحالية.
    features لازم فيها: at_index, candles_len
    لو at_index >= candles_len - 1، يعني الشمعة لسه ماقفلتش -> Lookahead مرفوض.
    """
    at_index = features.get("at_index", "unknown")
    candles_len = features.get("candles_len", "unknown")
    if at_index == "unknown" or candles_len == "unknown":
        return False, "at_index أو candles_len unknown - لا يمكن التأكد من إغلاق الشمعة"
    if not isinstance(at_index, int) or not isinstance(candles_len, int):
        return False, "at_index أو candles_len مش رقم"
    if at_index >= candles_len - 1:
        return False, f"at_index {at_index} يشير لشمعة غير مغلقة (len={candles_len}) - Lookahead مرفوض"
    if at_index < 0:
        return False, "at_index سالب"
    return True, "OK"

def _resolve_regime(market_regime: str, coin_regime: str) -> str:
    """
    أولوية التعارض:
    - لو market = NO_TRADE -> NO_TRADE فوراً، مهما كانت العملة
    - لو coin = NO_TRADE -> NO_TRADE
    - لو market و coin مختلفين وكلاهما TREND -> نثق في market
    - لو market = RANGE و coin = TREND -> نثق في coin؟ لا، نثق في market لأن السوق كله أقوى
      القاعدة المعتمدة: market يتغلب على coin عند الاختلاف، إلا لو market = RANGE و coin = TREND_UP/DOWN
      في الحالة دي، coin ممكن تكون متفوقة على السوق، فنسمح بـ coin TREND لو evidences قوية.
      للتبسيط والأمان: لو market = RANGE و coin = TREND، نستخدم coin TREND (العملة أقوى من السوق الجانبي)
      لو market = TREND_UP و coin = TREND_DOWN، ده تعارض خطير -> NO_TRADE
    """
    if market_regime == "NO_TRADE" or coin_regime == "NO_TRADE":
        return "NO_TRADE"
    if market_regime == coin_regime:
        return market_regime
    # تعارض اتجاهين عكسيين = خطر
    if (market_regime == "TREND_UP" and coin_regime == "TREND_DOWN") or (market_regime == "TREND_DOWN" and coin_regime == "TREND_UP"):
        return "NO_TRADE"
    # السوق جانبي والعملة في اتجاه -> نسمح باتجاه العملة
    if market_regime == "RANGE" and coin_regime in ("TREND_UP", "TREND_DOWN"):
        return coin_regime
    # السوق في اتجاه والعملة جانبية -> نثق في السوق؟ لا، العملة الجانبية لا تتبع السوق، فنرجع RANGE
    if market_regime in ("TREND_UP", "TREND_DOWN") and coin_regime == "RANGE":
        return "RANGE"
    # باقي الحالات: نرجع market
    return market_regime

def _choose_strategy(resolved_regime: str) -> str:
    """اختيار الاستراتيجية من الحالة المحلولة - لا ثوابت رقمية هنا."""
    if resolved_regime == "TREND_UP" or resolved_regime == "TREND_DOWN":
        return STRATEGY_BREAKOUT_RETEST
    if resolved_regime == "RANGE":
        return STRATEGY_MEAN_REVERSION
    return STRATEGY_NONE

def _calc_regime_confidence(market_regime: str, coin_regime: str, resolved: str, evidences: Dict[str, Any]) -> str:
    """
    ثقة الحالة: HIGH / MEDIUM / LOW / unknown
    لا نختلق نسبة مئوية - نستخدم 3 مستويات فقط.
    HIGH: market و coin متفقين
    MEDIUM: market = RANGE و coin = TREND (العملة أقوى)
    LOW: أي مقياس unknown
    """
    # لو أي دليل unknown، الثقة LOW
    for k in ("adx", "ema_slope", "atr_percentile"):
        if evidences.get(k, "unknown") == "unknown":
            return "LOW"
    if market_regime == coin_regime == resolved:
        return "HIGH"
    if market_regime == "RANGE" and coin_regime in ("TREND_UP", "TREND_DOWN"):
        return "MEDIUM"
    return "MEDIUM"

# ============================================================================
# الدالة الرئيسية - route
# ============================================================================

def route(
    market_regime: str,
    coin_regime: str,
    features: Dict[str, Any],
    prev_regime: Optional[str] = None,
    rejected_path: str = REJECTED_FILE,
) -> Dict[str, Any]:
    """
    route(market_regime, coin_regime, features) -> dict جاهز لـ signals.json

    features المطلوبة:
    - symbol: str
    - at_index: int (i-1)
    - candles_len: int
    - evidences: dict من classifier (adx, ema_slope, atr_percentile, ...)
    - direction_hint: "LONG" | "SHORT" | "unknown" (من classifier، مش من السعر الحالي)
    - turnover_24h_at_signal: float أو "unknown"
    - prev_coin_regime: str | None (لإلغاء الإشارة لو تغير Regime)

    ترجع:
    {
      "symbol": ...,
      "market_regime": ...,
      "coin_regime": ...,
      "resolved_regime": ...,
      "strategy": "BREAKOUT_RETEST" | "MEAN_REVERSION" | "NO_TRADE",
      "strategy_name_ar": ...,
      "regime_evidence": [...],
      "regime_confidence": "HIGH"|"MEDIUM"|"LOW",
      "status": "ACTIVE" | "NO_TRADE" | "CANCELLED_REGIME_CHANGED",
      "reason": ...,
      "direction": "LONG"|"SHORT"|"unknown",
      "at_index": ...,
    }
    """
    symbol = features.get("symbol", "unknown")
    evidences = features.get("evidences", {})
    if not isinstance(evidences, dict):
        evidences = {}

    # 1. حارس Lookahead - قبل أي قرار
    ok, guard_msg = _guard_features(features)
    if not ok:
        result = {
            "symbol": symbol,
            "market_regime": market_regime,
            "coin_regime": coin_regime,
            "resolved_regime": "NO_TRADE",
            "strategy": STRATEGY_NONE,
            "strategy_name_ar": "لا تداول",
            "regime_evidence": [guard_msg],
            "regime_confidence": "LOW",
            "status": "NO_TRADE",
            "reason": guard_msg,
            "direction": "unknown",
            "at_index": features.get("at_index", "unknown"),
        }
        log_rejection(symbol, market_regime, coin_regime, STRATEGY_NONE, guard_msg, evidences, rejected_path)
        return result

    # 2. إلغاء الإشارة لو تغير Regime
    # prev_regime = الحالة اللي كانت عليها الإشارة لما اتولدت
    # لو الحالة الحالية مختلفة، نلغي الإشارة فوراً
    if prev_regime is not None and prev_regime != coin_regime and prev_regime != "unknown":
        reason = f"إلغاء - تغير Regime من {prev_regime} لـ {coin_regime}"
        result = {
            "symbol": symbol,
            "market_regime": market_regime,
            "coin_regime": coin_regime,
            "resolved_regime": coin_regime,
            "strategy": STRATEGY_NONE,
            "strategy_name_ar": "لا تداول",
            "regime_evidence": [reason],
            "regime_confidence": "LOW",
            "status": "CANCELLED_REGIME_CHANGED",
            "reason": reason,
            "direction": "unknown",
            "at_index": features.get("at_index", "unknown"),
            "prev_regime": prev_regime,
        }
        log_rejection(symbol, market_regime, coin_regime, STRATEGY_NONE, reason, evidences, rejected_path)
        return result

    # 3. حل التعارض
    resolved = _resolve_regime(market_regime, coin_regime)
    strategy = _choose_strategy(resolved)

    # 4. NO_TRADE - لا إشارات
    if strategy == STRATEGY_NONE:
        reason = f"NO_TRADE - market={market_regime} coin={coin_regime} resolved={resolved}"
        # نبني evidences كقائمة نصية من evidences dict
        ev_list = _evidences_to_list(evidences, market_regime, coin_regime)
        result = {
            "symbol": symbol,
            "market_regime": market_regime,
            "coin_regime": coin_regime,
            "resolved_regime": resolved,
            "strategy": STRATEGY_NONE,
            "strategy_name_ar": "لا تداول",
            "regime_evidence": ev_list,
            "regime_confidence": _calc_regime_confidence(market_regime, coin_regime, resolved, evidences),
            "status": "NO_TRADE",
            "reason": reason,
            "direction": "unknown",
            "at_index": features.get("at_index", "unknown"),
        }
        log_rejection(symbol, market_regime, coin_regime, STRATEGY_NONE, reason, evidences, rejected_path)
        return result

    # 5. اختيار الاتجاه - من coin_regime فقط، مش من السعر الحالي
    # TREND_UP -> LONG، TREND_DOWN -> SHORT، RANGE -> من direction_hint في features
    direction = features.get("direction_hint", "unknown")
    if resolved == "TREND_UP":
        direction = "LONG"
    elif resolved == "TREND_DOWN":
        direction = "SHORT"
    elif resolved == "RANGE":
        # في RANGE، الاتجاه من direction_hint اللي جاي من Mean Reversion (RSI)
        # لو hint unknown، نرفض بدل ما نختلق اتجاه
        if direction not in ("LONG", "SHORT"):
            reason = "RANGE لكن direction_hint unknown - لا يمكن تحديد LONG/SHORT بدون تخمين"
            result = {
                "symbol": symbol,
                "market_regime": market_regime,
                "coin_regime": coin_regime,
                "resolved_regime": resolved,
                "strategy": STRATEGY_NONE,
                "strategy_name_ar": "لا تداول",
                "regime_evidence": _evidences_to_list(evidences, market_regime, coin_regime),
                "regime_confidence": "LOW",
                "status": "NO_TRADE",
                "reason": reason,
                "direction": "unknown",
                "at_index": features.get("at_index", "unknown"),
            }
            log_rejection(symbol, market_regime, coin_regime, strategy, reason, evidences, rejected_path)
            return result

    # 6. بناء النتيجة الجاهزة لـ signals.json
    ev_list = _evidences_to_list(evidences, market_regime, coin_regime)
    strategy_name_ar = "كسر + إعادة اختبار" if strategy == STRATEGY_BREAKOUT_RETEST else "عودة للمتوسط"
    result = {
        "symbol": symbol,
        "market_regime": market_regime,
        "coin_regime": coin_regime,
        "resolved_regime": resolved,
        "strategy": strategy,
        "strategy_name_ar": strategy_name_ar,
        "regime_evidence": ev_list,
        "regime_confidence": _calc_regime_confidence(market_regime, coin_regime, resolved, evidences),
        "status": "ACTIVE",
        "reason": f"تم اختيار {strategy} لـ {resolved}",
        "direction": direction,
        "at_index": features.get("at_index", "unknown"),
        "turnover_24h_at_signal": features.get("turnover_24h_at_signal", "unknown"),
    }
    return result

def _evidences_to_list(evidences: Dict[str, Any], market_regime: str, coin_regime: str) -> List[str]:
    """تحويل evidences dict لقائمة نصية للعرض في التطبيق."""
    out: List[str] = []
    adx = evidences.get("adx", "unknown")
    slope = evidences.get("ema_slope", "unknown")
    atr_pct = evidences.get("atr_percentile", "unknown")
    boll_pct = evidences.get("bollinger_pct", "unknown")
    if adx != "unknown":
        out.append(f"ADX {adx:.1f}" if isinstance(adx, (int, float)) else f"ADX {adx}")
    else:
        out.append("ADX unknown")
    if slope != "unknown":
        out.append(f"ميل EMA50 {slope:.2f} ATR" if isinstance(slope, (int, float)) else f"ميل {slope}")
    else:
        out.append("ميل EMA50 unknown")
    if atr_pct != "unknown":
        out.append(f"ATR Percentile {atr_pct:.1f}%" if isinstance(atr_pct, (int, float)) else f"ATR {atr_pct}")
    else:
        out.append("ATR Percentile unknown")
    if boll_pct != "unknown":
        out.append(f"Bollinger Percentile {boll_pct:.1f}%" if isinstance(boll_pct, (int, float)) else f"Bollinger {boll_pct}")
    out.append(f"السوق: {market_regime} - العملة: {coin_regime}")
    reason = evidences.get("reason", "")
    if reason:
        out.append(str(reason))
    return out

# ============================================================================
# تشغيل تجريبي
# ============================================================================

if __name__ == "__main__":
    # نظف rejected للتجربة
    if os.path.exists("rejected_test.json"):
        os.remove("rejected_test.json")
    # 1. TREND_UP
    r1 = route("TREND_UP", "TREND_UP", {"symbol": "SOLUSDT", "at_index": 298, "candles_len": 300, "evidences": {"adx": 32.0, "ema_slope": 1.2, "atr_percentile": 50.0, "reason": "ADX قوي"}, "turnover_24h_at_signal": 120_000_000}, rejected_path="rejected_test.json")
    print("1 TREND_UP:", r1["strategy"], r1["direction"], r1["status"])
    # 2. RANGE
    r2 = route("RANGE", "RANGE", {"symbol": "ADAUSDT", "at_index": 298, "candles_len": 300, "evidences": {"adx": 15.0, "ema_slope": 0.1, "atr_percentile": 40.0}, "direction_hint": "LONG", "turnover_24h_at_signal": 80_000_000}, rejected_path="rejected_test.json")
    print("2 RANGE:", r2["strategy"], r2["direction"], r2["status"])
    # 3. NO_TRADE
    r3 = route("NO_TRADE", "TREND_UP", {"symbol": "BTCUSDT", "at_index": 298, "candles_len": 300, "evidences": {"adx": 30.0, "ema_slope": 1.0, "atr_percentile": 90.0, "reason": "Funding تطرف"}}, rejected_path="rejected_test.json")
    print("3 NO_TRADE:", r3["strategy"], r3["status"], r3["reason"])
    # 4. إلغاء لتغير Regime
    r4 = route("TREND_UP", "RANGE", {"symbol": "SOLUSDT", "at_index": 298, "candles_len": 300, "evidences": {"adx": 18.0, "ema_slope": 0.2, "atr_percentile": 40.0}}, prev_regime="TREND_UP", rejected_path="rejected_test.json")
    print("4 CANCELLED:", r4["status"], r4["reason"])
    print("rejected.json entries:", len(_load_rejected("rejected_test.json")))
