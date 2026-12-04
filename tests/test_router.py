# test_router.py - اختبارين
import sys
sys.path.insert(0, ".")
from regime.router import route
import os

# نظف ملف الاختبار
if os.path.exists("rejected_unit.json"):
    os.remove("rejected_unit.json")

# اختبار 1: TREND_UP + TREND_UP لازم يرجع BREAKOUT_RETEST + LONG، مش NO_TRADE
r1 = route("TREND_UP", "TREND_UP",
    {"symbol": "TEST1", "at_index": 98, "candles_len": 100,
     "evidences": {"adx": 30.0, "ema_slope": 1.0, "atr_percentile": 50.0},
     "turnover_24h_at_signal": 100_000_000},
    rejected_path="rejected_unit.json")
assert r1["strategy"] == "BREAKOUT_RETEST", f"Test1 strategy {r1['strategy']}"
assert r1["direction"] == "LONG", f"Test1 direction {r1['direction']}"
assert r1["status"] == "ACTIVE", f"Test1 status {r1['status']}"
assert r1["regime_confidence"] == "HIGH", f"Test1 confidence {r1['regime_confidence']}"
print("Test 1 PASS - TREND_UP -> BREAKOUT_RETEST LONG HIGH")

# اختبار 2: at_index يشير للشمعة الحالية لازم يترفض - Lookahead مرفوض
# candles_len=100، at_index=99 يعني آخر شمعة، لازم NO_TRADE
r2 = route("TREND_UP", "TREND_UP",
    {"symbol": "TEST2", "at_index": 99, "candles_len": 100,
     "evidences": {"adx": 30.0, "ema_slope": 1.0, "atr_percentile": 50.0}},
    rejected_path="rejected_unit.json")
assert r2["strategy"] == "NO_TRADE", f"Test2 strategy {r2['strategy']} - Lookahead لم يُرفض"
assert r2["status"] == "NO_TRADE", f"Test2 status {r2['status']}"
assert "Lookahead" in r2["reason"] or "غير مغلقة" in r2["reason"], f"Test2 reason {r2['reason']}"
print("Test 2 PASS - Lookahead مرفوض، at_index=99 مع len=100 -> NO_TRADE")

# اختبار إضافي: تعارض TREND_UP ضد TREND_DOWN لازم NO_TRADE
r3 = route("TREND_UP", "TREND_DOWN",
    {"symbol": "TEST3", "at_index": 98, "candles_len": 100,
     "evidences": {"adx": 30.0, "ema_slope": 1.0, "atr_percentile": 50.0}},
    rejected_path="rejected_unit.json")
assert r3["strategy"] == "NO_TRADE", f"Test3 conflict {r3['strategy']}"
print("Test 3 PASS - تعارض اتجاهين عكسيين -> NO_TRADE")

print("ALL ROUTER TESTS PASS")
