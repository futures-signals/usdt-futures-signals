"""
scanner/scoring.py
حساب Score من 0 لـ 100 - أوزان ثابتة على Validation
- سيولة: 30
- RR: 30
- قوة الكسر التاريخية: 25
- حياد Funding: 15
"""

def calc_liquidity_score(turnover_24h: float) -> int:
    # 60M = 10 نقاط، 200M = 20، 500M+ = 30
    if turnover_24h < 60_000_000:
        return 0
    if turnover_24h < 100_000_000:
        return 12
    if turnover_24h < 200_000_000:
        return 18
    if turnover_24h < 500_000_000:
        return 24
    return 30

def calc_rr_score(rr: float) -> int:
    if rr < 1.5:
        return 0
    if rr < 2.0:
        return 18
    if rr < 2.5:
        return 24
    return 30

def calc_breakout_score(volume_ratio: float, body_ratio: float, rsi: float) -> int:
    score = 0
    # حجم
    if volume_ratio >= 1.5:
        score += 10
    elif volume_ratio >= 1.2:
        score += 7
    else:
        score += 3
    # جسم
    if body_ratio >= 0.6:
        score += 8
    elif body_ratio >= 0.4:
        score += 5
    else:
        score += 2
    # RSI في المنتصف = أفضل
    if 55 <= rsi <= 65 or 35 <= rsi <= 45:
        score += 7
    elif 50 <= rsi <= 75 or 25 <= rsi <= 50:
        score += 4
    return min(score, 25)

def calc_funding_score(funding: float) -> int:
    abs_f = abs(funding)
    if abs_f <= 0.0001:
        return 15
    if abs_f <= 0.0003:
        return 10
    if abs_f <= 0.0005:
        return 5
    return 0

def calc_total_score(turnover_24h: float, rr: float, volume_ratio: float, body_ratio: float, rsi: float, funding: float) -> Dict[str, int]:
    liq = calc_liquidity_score(turnover_24h)
    rr_s = calc_rr_score(rr)
    br = calc_breakout_score(volume_ratio, body_ratio, rsi)
    fund = calc_funding_score(funding)
    total = liq + rr_s + br + fund
    return {
        "total": total,
        "liquidity": liq,
        "rr": rr_s,
        "breakout": br,
        "funding": fund,
    }

def calc_confidence(win_rate_backtest: float, score: int) -> int:
    # ثقة = Win Rate في الباكتيست * Score / 100
    # لو Win Rate 44% و Score 80، الثقة = 35%؟ لا - نستخدم معادلة مختلفة
    # الثقة = 50 + (Score - 50) * 0.3 + (Win Rate - 40) * 0.5
    # نحددها بين 30 و 75 - ممنوع نعطي ثقة > 75% لأن السوق غير مؤكد
    conf = 50 + (score - 50) * 0.3 + (win_rate_backtest - 40) * 0.5
    return max(30, min(75, int(conf)))
