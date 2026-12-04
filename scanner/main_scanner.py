"""
scanner/main_scanner.py
المسح كل ساعة - المرحلة 1
1. يجيب كل USDT Perpetuals من Bybit
2. يفلتر Turnover 24h >= 60M (من بيانات الشموع وقتها، مش اليوم الحالي)
3. يطبق فلتر 1H
4. يحسب Score
5. يبني Watchlist
6. يكتب universe.json + watchlist.json + status.json
"""

import json
import time
import logging
import requests
from datetime import datetime, timezone
from typing import List, Dict, Any
import os
import sys
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from scanner.filters_1h import check_all_1h
from scanner.scoring import calc_total_score

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("scanner")

BYBIT_BASE = "https://api.bytick.com"
MIN_TURNOVER = 60_000_000
MAX_SPREAD = 0.0008

def fetch_tickers() -> List[Dict[str, Any]]:
    url = f"{BYBIT_BASE}/v5/market/tickers?category=linear"
    resp = requests.get(url, timeout=20, headers={"User-Agent": "Mozilla/5.0"})
    if resp.status_code != 200:
        raise Exception(f"Tickers HTTP {resp.status_code}")
    data = resp.json()
    if data.get("retCode") != 0:
        raise Exception(f"Tickers retCode {data.get('retMsg')}")
    return data["result"]["list"]

def fetch_klines(symbol: str, interval: str, limit: int = 300) -> List[Dict[str, Any]]:
    url = f"{BYBIT_BASE}/v5/market/kline?category=linear&symbol={symbol}&interval={interval}&limit={limit}"
    resp = requests.get(url, timeout=20, headers={"User-Agent": "Mozilla/5.0"})
    if resp.status_code != 200:
        return []
    data = resp.json()
    if data.get("retCode") != 0:
        return []
    lst = data["result"]["list"]
    lst = list(reversed(lst))
    out = []
    for c in lst:
        out.append({
            "start": int(c[0]),
            "open": float(c[1]),
            "high": float(c[2]),
            "low": float(c[3]),
            "close": float(c[4]),
            "volume": float(c[5]),
            "turnover": float(c[6]) if len(c) > 6 else 0,
        })
    return out

def fetch_funding(symbol: str) -> float:
    url = f"{BYBIT_BASE}/v5/market/funding/history?category=linear&symbol={symbol}&limit=1"
    try:
        resp = requests.get(url, timeout=15, headers={"User-Agent": "Mozilla/5.0"})
        if resp.status_code != 200:
            return 0.0
        data = resp.json()
        lst = data.get("result", {}).get("list", [])
        if not lst:
            return 0.0
        return float(lst[0].get("fundingRate", 0))
    except:
        return 0.0

def calc_ema(prices: List[float], period: int) -> Optional[float]:
    if len(prices) < period:
        return None
    k = 2 / (period + 1)
    sma = sum(prices[:period]) / period
    prev = sma
    for p in prices[period:]:
        prev = p * k + prev * (1 - k)
    return prev

def calc_rsi(prices: List[float], period: int = 14) -> Optional[float]:
    if len(prices) <= period:
        return None
    gains = []
    losses = []
    for i in range(1, period + 1):
        d = prices[i] - prices[i-1]
        gains.append(max(d, 0))
        losses.append(max(-d, 0))
    avg_g = sum(gains) / period
    avg_l = sum(losses) / period
    for i in range(period+1, len(prices)):
        d = prices[i] - prices[i-1]
        avg_g = (avg_g * (period-1) + max(d,0)) / period
        avg_l = (avg_l * (period-1) + max(-d,0)) / period
    if avg_l == 0:
        return 100.0
    rs = avg_g / avg_l
    return 100 - (100 / (1 + rs))

def calc_atr(candles: List[Dict], period: int = 14) -> Optional[float]:
    if len(candles) < period + 1:
        return None
    trs = []
    for i in range(1, len(candles)):
        tr = max(candles[i]["high"] - candles[i]["low"], abs(candles[i]["high"] - candles[i-1]["close"]), abs(candles[i]["low"] - candles[i-1]["close"]))
        trs.append(tr)
    atr = sum(trs[:period]) / period
    for tr in trs[period:]:
        atr = (atr * (period-1) + tr) / period
    return atr

def main():
    logger.info("Scanner started")
    now = datetime.now(timezone.utc)
    now_iso = now.isoformat()
    try:
        tickers = fetch_tickers()
    except Exception as e:
        logger.error(f"Failed tickers: {e}")
        # كتابة status.json FAILED
        os.makedirs("public", exist_ok=True)
        with open("public/status.json", "w") as f:
            json.dump({"health": "SOURCE_FAILED", "updated_at": now_iso, "reason": str(e)}, f, indent=2)
        return

    # فلتر أولي: USDT Perpetuals فقط
    usdt_perps = [t for t in tickers if t["symbol"].endswith("USDT")]
    logger.info(f"Total USDT perps: {len(usdt_perps)}")

    universe = []
    watchlist = []
    rejected = []

    for t in usdt_perps:
        symbol = t["symbol"]
        try:
            turnover_24h = float(t.get("turnover24h", 0))
            # فلتر Turnover - من Ticker الحالي (للمسح الحي، مش الباكتيست)
            # في الباكتيست، نستخدم Turnover من الشموع وقت الإشارة - هنا للمسح الحي نستخدم Ticker
            if turnover_24h < MIN_TURNOVER:
                rejected.append({"symbol": symbol, "reason": f"Turnover {turnover_24h/1e6:.1f}M < 60M"})
                continue
            # Spread
            bid = float(t.get("bid1Price", 0))
            ask = float(t.get("ask1Price", 0))
            if bid > 0 and ask > 0:
                spread = (ask - bid) / bid
                if spread > MAX_SPREAD:
                    rejected.append({"symbol": symbol, "reason": f"Spread {spread*100:.3f}% > 0.08%"})
                    continue
            else:
                spread = 0

            # جيب شموع 1H
            candles = fetch_klines(symbol, "60", 300)
            if len(candles) < 250:
                rejected.append({"symbol": symbol, "reason": "بيانات غير كافية < 250 شمعة"})
                continue
            closes = [c["close"] for c in candles]
            highs = [c["high"] for c in candles]
            lows = [c["low"] for c in candles]
            volumes = [c["volume"] for c in candles]
            last = candles[-1]
            ema200 = calc_ema(closes, 200)
            rsi = calc_rsi(closes, 14)
            atr = calc_atr(candles, 14)
            vol_avg = sum(volumes[-20:]) / 20 if len(volumes) >= 20 else 0
            funding = fetch_funding(symbol)

            # فلتر 1H
            prev_highs = highs[-51:-1]  # آخر 50 قبل الشمعة الحالية
            prev_lows = lows[-51:-1]
            passed, direction, details = check_all_1h(last, prev_highs, prev_lows, ema200, rsi, atr, vol_avg, funding)
            if not passed:
                rejected.append({"symbol": symbol, "reason": details.get("reason", "فلتر 1H")})
                continue

            # حساب Score - Turnover من Ticker، RR تقديري 2.5
            # في النسخة الكاملة، RR بيتحسب من trigger_15m
            vol_ratio = last["volume"] / vol_avg if vol_avg > 0 else 0
            body_ratio = abs(last["close"] - last["open"]) / (last["high"] - last["low"]) if last["high"] != last["low"] else 0
            scores = calc_total_score(turnover_24h, 2.5, vol_ratio, body_ratio, rsi, funding)

            item = {
                "symbol": symbol,
                "direction": direction,
                "score": scores["total"],
                "score_breakdown": scores,
                "breakout_price": last["close"],
                "turnover_24h": turnover_24h,
                "funding": funding,
                "rsi": rsi,
                "added_at": now_iso,
                "details": details,
                "evidences": [
                    f"إغلاق 1H {'فوق' if direction == 'LONG' else 'تحت'} قمة/قاع 50 شمعة عند {last['close']:.2f}",
                    f"حجم الكسر {vol_ratio:.1f}x المتوسط",
                    f"RSI {rsi:.1f}",
                    f"Funding {funding*100:.4f}% - محايد",
                ],
            }
            universe.append(item)
            watchlist.append(item)
            logger.info(f"{symbol} -> Watchlist {direction} Score {scores['total']}")
            time.sleep(0.3)
        except Exception as e:
            logger.warning(f"{symbol} error {e}")
            continue

    # ترتيب Watchlist بـ Score
    watchlist = sorted(watchlist, key=lambda x: x["score"], reverse=True)[:20]

    os.makedirs("public", exist_ok=True)
    with open("public/universe.json", "w") as f:
        json.dump({"total_scanned": len(usdt_perps), "passed": len(universe), "updated_at": now_iso, "items": universe, "rejected": rejected[:20]}, f, indent=2, ensure_ascii=False)
    with open("public/watchlist.json", "w") as f:
        json.dump({"count": len(watchlist), "updated_at": now_iso, "items": watchlist}, f, indent=2, ensure_ascii=False)
    with open("public/status.json", "w") as f:
        json.dump({"health": "OK", "updated_at": now_iso, "scanner": "OK", "scanned": len(usdt_perps), "watchlist": len(watchlist)}, f, indent=2)
    logger.info(f"Scanner done: {len(universe)} passed, {len(watchlist)} watchlist")

if __name__ == "__main__":
    main()
