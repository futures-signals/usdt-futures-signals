"""
scanner/correlation.py
منع التركيز في عملات مرتبطة
- لو عملتين ارتباطهم > 0.85 في آخر 30 يوم، ناخد الأعلى Score بس
- الهدف: تنويع حقيقي، مش 3 إشارات على نفس الحركة
"""

import math
from typing import List, Dict, Any

def calc_correlation(prices_a: List[float], prices_b: List[float]) -> float:
    if len(prices_a) != len(prices_b) or len(prices_a) < 10:
        return 0.0
    n = len(prices_a)
    mean_a = sum(prices_a) / n
    mean_b = sum(prices_b) / n
    num = sum((a - mean_a) * (b - mean_b) for a, b in zip(prices_a, prices_b))
    den_a = sum((a - mean_a) ** 2 for a in prices_a)
    den_b = sum((b - mean_b) ** 2 for b in prices_b)
    if den_a == 0 or den_b == 0:
        return 0.0
    return num / math.sqrt(den_a * den_b)

def filter_correlated_signals(signals: List[Dict[str, Any]], price_history: Dict[str, List[float]], max_corr: float = 0.85) -> List[Dict[str, Any]]:
    """
    signals: مرتبة بـ Score تنازلي
    price_history: {symbol: [closes آخر 30 يوم]}
    """
    # نرتب بـ Score
    sorted_signals = sorted(signals, key=lambda x: x.get("score", 0), reverse=True)
    kept = []
    for sig in sorted_signals:
        sym = sig["symbol"]
        keep = True
        for kept_sig in kept:
            kept_sym = kept_sig["symbol"]
            if sym in price_history and kept_sym in price_history:
                corr = calc_correlation(price_history[sym], price_history[kept_sym])
                if abs(corr) > max_corr:
                    # ارتباط عالي - نرفض الأقل Score
                    keep = False
                    sig["rejected_reason"] = f"ارتباط عالي {corr:.2f} مع {kept_sym}"
                    break
        if keep:
            kept.append(sig)
        # الحد الأقصى 3 إشارات نشطة
        if len(kept) >= 3:
            break
    return kept
