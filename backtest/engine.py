"""
backtest/engine.py
محرك الباكتيست الكامل - بدون Lookahead Bias
- يحمل شموع 1H و 15m من Bybit
- يطبق الاستراتيجية بالشروط الرقمية المتفق عليها
- يحسب Fees + Slippage + Funding
- يقسم: 2021-2023 ضبط (Tuning) - 2024 تحقق (Validation) - 2025 حكم (Judgment)
- Coin Holdout: 30% من العملات للحكم فقط
- يطلع metrics.json + PASS / FAIL تلقائياً
"""

import json
import time
import logging
import random
import math
from datetime import datetime, timezone, timedelta
from typing import List, Dict, Any, Optional
import requests
import os

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)

# ============ الإعدادات الثابتة - ممنوع تتغير بعد التثبيت ============
FEE_RATE = 0.00055  # 0.055% دخول + 0.055% خروج
SLIPPAGE_BTC = 0.0005  # 0.05% لـ BTC / ETH
SLIPPAGE_ALT = 0.0015  # 0.15% لباقي العملات
MAX_SPREAD = 0.0008

# استراتيجية 1H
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
FUNDING_MAX = 0.0005  # 0.05%

# تأكيد 15m
RETEST_ATR_MULT = 1.0
STOP_ATR_MULT = 0.5
TARGET1_R = 1.5
TARGET2_R = 2.5
MIN_RR = 1.5
WATCHLIST_HOURS = 4
EMA_15M_PERIOD = 50

# تقسيم البيانات
TUNING_START = "2021-01-01"
TUNING_END = "2023-12-31"
VALIDATION_START = "2024-01-01"
VALIDATION_END = "2024-12-31"
JUDGMENT_START = "2025-01-01"
JUDGMENT_END = "2025-12-31"

# معايير الفشل - Judgment
FAIL_PF = 1.2
FAIL_LOSING_COINS_PCT = 60.0
FAIL_MAX_DD = 35.0
FAIL_DROP_PCT = 40.0  # لو الأداء وقع أكتر من 40% من Validation لـ Judgment = Overfit

# ============ أدوات المؤشرات - بدون مكتبات خارجية ============
def ema(prices: List[float], period: int) -> List[Optional[float]]:
    out: List[Optional[float]] = [None] * len(prices)
    if len(prices) < period:
        return out
    k = 2 / (period + 1)
    # أول EMA = متوسط أول period
    sma = sum(prices[:period]) / period
    out[period - 1] = sma
    prev = sma
    for i in range(period, len(prices)):
        cur = prices[i] * k + prev * (1 - k)
        out[i] = cur
        prev = cur
    return out

def rsi(prices: List[float], period: int = 14) -> List[Optional[float]]:
    out: List[Optional[float]] = [None] * len(prices)
    if len(prices) <= period:
        return out
    gains = []
    losses = []
    for i in range(1, period + 1):
        diff = prices[i] - prices[i - 1]
        gains.append(max(diff, 0))
        losses.append(max(-diff, 0))
    avg_gain = sum(gains) / period
    avg_loss = sum(losses) / period
    if avg_loss == 0:
        out[period] = 100.0
    else:
        rs = avg_gain / avg_loss
        out[period] = 100 - (100 / (1 + rs))
    for i in range(period + 1, len(prices)):
        diff = prices[i] - prices[i - 1]
        gain = max(diff, 0)
        loss = max(-diff, 0)
        avg_gain = (avg_gain * (period - 1) + gain) / period
        avg_loss = (avg_loss * (period - 1) + loss) / period
        if avg_loss == 0:
            out[i] = 100.0
        else:
            rs = avg_gain / avg_loss
            out[i] = 100 - (100 / (1 + rs))
    return out

def atr(highs: List[float], lows: List[float], closes: List[float], period: int = 14) -> List[Optional[float]]:
    out: List[Optional[float]] = [None] * len(closes)
    if len(closes) < period + 1:
        return out
    trs = []
    for i in range(1, len(closes)):
        tr = max(highs[i] - lows[i], abs(highs[i] - closes[i - 1]), abs(lows[i] - closes[i - 1]))
        trs.append(tr)
    # أول ATR = متوسط أول period TR
    atr_val = sum(trs[:period]) / period
    out[period] = atr_val
    for i in range(period + 1, len(closes)):
        # trs index = i-1
        atr_val = (atr_val * (period - 1) + trs[i - 1]) / period
        out[i] = atr_val
    return out

def sma_volumes(volumes: List[float], period: int) -> List[Optional[float]]:
    out: List[Optional[float]] = [None] * len(volumes)
    for i in range(period - 1, len(volumes)):
        out[i] = sum(volumes[i - period + 1:i + 1]) / period
    return out

# ============ تحميل البيانات من Bybit ============
def fetch_klines(symbol: str, interval: str, start_ms: int, end_ms: int, base_url: str = "https://api.bytick.com") -> List[Dict[str, Any]]:
    """
    يجيب شموع من Bybit. interval: 60 أو 15
    يتعامل مع Pagination - Bybit بيرجع 1000 شمعة كحد أقصى
    """
    all_candles = []
    cur_end = end_ms
    # نحاول لحد ما نغطي الفترة أو نوصل لـ 10 صفحات
    for _ in range(10):
        url = f"{base_url}/v5/market/kline?category=linear&symbol={symbol}&interval={interval}&start={start_ms}&end={cur_end}&limit=1000"
        try:
            resp = requests.get(url, timeout=20, headers={"User-Agent": "Mozilla/5.0"})
            if resp.status_code != 200:
                logger.warning(f"Klines {symbol} {interval} HTTP {resp.status_code}")
                break
            data = resp.json()
            if data.get("retCode") != 0:
                logger.warning(f"Klines {symbol} retCode {data.get('retMsg')}")
                break
            lst = data.get("result", {}).get("list", [])
            if not lst:
                break
            # Bybit بيرجع من الأحدث للأقدم - نقلبها
            lst = list(reversed(lst))
            # كل شمعة: [start, open, high, low, close, volume, turnover]
            for c in lst:
                all_candles.append({
                    "start": int(c[0]),
                    "open": float(c[1]),
                    "high": float(c[2]),
                    "low": float(c[3]),
                    "close": float(c[4]),
                    "volume": float(c[5]),
                    "turnover": float(c[6]) if len(c) > 6 else 0,
                })
            # لو أقدم شمعة وصلت للبداية، وقف
            if all_candles and all_candles[0]["start"] <= start_ms:
                break
            # وإلا كمل من قبل أقدم شمعة
            cur_end = all_candles[0]["start"] - 1
            time.sleep(0.6)
            if len(all_candles) >= 5000:
                break
        except Exception as e:
            logger.warning(f"fetch klines error {symbol} {e}")
            break
    # رتب تصاعدي وفلتر الفترة
    all_candles = sorted(all_candles, key=lambda x: x["start"])
    all_candles = [c for c in all_candles if start_ms <= c["start"] <= end_ms]
    # إزالة التكرار
    seen = set()
    uniq = []
    for c in all_candles:
        if c["start"] not in seen:
            seen.add(c["start"])
            uniq.append(c)
    return uniq

def fetch_funding_history(symbol: str, start_ms: int, end_ms: int) -> Dict[int, float]:
    """
    يجيب Funding History - بيرجع dict: timestamp -> fundingRate
    """
    result = {}
    cur_end = end_ms
    for _ in range(5):
        url = f"https://api.bytick.com/v5/market/funding/history?category=linear&symbol={symbol}&start={start_ms}&end={cur_end}&limit=200"
        try:
            resp = requests.get(url, timeout=20, headers={"User-Agent": "Mozilla/5.0"})
            if resp.status_code != 200:
                break
            data = resp.json()
            if data.get("retCode") != 0:
                break
            lst = data.get("result", {}).get("list", [])
            if not lst:
                break
            for f in lst:
                try:
                    ts = int(f.get("fundingRateTimestamp", 0))
                    result[ts] = float(f.get("fundingRate", 0))
                except:
                    continue
            if lst:
                cur_end = min([int(x.get("fundingRateTimestamp", 0)) for x in lst]) - 1
            time.sleep(0.5)
        except Exception as e:
            logger.warning(f"funding error {symbol} {e}")
            break
    return result

# ============ محرك الباكتيست لعملة واحدة ============
def backtest_symbol(symbol: str, candles_1h: List[Dict], candles_15m: List[Dict], funding_map: Dict[int, float], start_ms: int, end_ms: int) -> List[Dict[str, Any]]:
    """
    يطبق الاستراتيجية على عملة واحدة.
    منع Lookahead: كل قرار بيستخدم بيانات الشمعة الحالية والماضية فقط، مش المستقبل.
    """
    trades = []
    if len(candles_1h) < 250:
        return trades

    closes = [c["close"] for c in candles_1h]
    highs = [c["high"] for c in candles_1h]
    lows = [c["low"] for c in candles_1h]
    volumes = [c["volume"] for c in candles_1h]
    opens = [c["open"] for c in candles_1h]

    ema200 = ema(closes, EMA_PERIOD)
    rsi_list = rsi(closes, RSI_PERIOD)
    atr_1h = atr(highs, lows, closes, ATR_PERIOD)
    vol_avg = sma_volumes(volumes, 20)

    # تحويل شموع 15m لـ dict للبحث السريع: start -> index
    # للسرعة، هنبني index
    m15_by_time = {c["start"]: c for c in candles_15m}
    m15_starts = sorted(m15_by_time.keys())
    m15_closes = [m15_by_time[s]["close"] for s in m15_starts]
    m15_highs = [m15_by_time[s]["high"] for s in m15_starts]
    m15_lows = [m15_by_time[s]["low"] for s in m15_starts]
    m15_opens = [m15_by_time[s]["open"] for s in m15_starts]
    m15_atr = atr(m15_highs, m15_lows, m15_closes, ATR_PERIOD)
    m15_ema50 = ema(m15_closes, EMA_15M_PERIOD)

    # مؤشر م15: start -> idx
    m15_idx_map = {s: i for i, s in enumerate(m15_starts)}

    is_btc_eth = symbol in ("BTCUSDT", "ETHUSDT")
    slippage = SLIPPAGE_BTC if is_btc_eth else SLIPPAGE_ALT

    # نلف على شموع 1H من 250 لحد آخر شمعة - 10 (عشان نسيب مساحة للخروج)
    for i in range(250, len(candles_1h) - 10):
        c = candles_1h[i]
        ts = c["start"]
        if not (start_ms <= ts <= end_ms):
            continue
        # لو الشمعة دي بعد فترة الحكم، وقف - مش هنستخدم بيانات المستقبل
        close = c["close"]
        open_p = c["open"]
        high = c["high"]
        low = c["low"]
        vol = c["volume"]

        e200 = ema200[i]
        r = rsi_list[i]
        a = atr_1h[i]
        v_avg = vol_avg[i]
        if e200 is None or r is None or a is None or v_avg is None:
            continue

        # --- فلتر 1H: 5 شروط ---
        direction = None
        # 1. الترند
        is_long_trend = close > e200 and abs(close - e200) > EMA_DISTANCE_ATR * a
        is_short_trend = close < e200 and abs(close - e200) > EMA_DISTANCE_ATR * a
        if not (is_long_trend or is_short_trend):
            continue

        # 2. الكسر - Donchian 50 - نستخدم آخر 50 شمعة قبل الشمعة الحالية فقط (بدون Lookahead)
        prev_highs = highs[i - DONCHIAN_PERIOD:i]
        prev_lows = lows[i - DONCHIAN_PERIOD:i]
        highest_50 = max(prev_highs)
        lowest_50 = min(prev_lows)
        is_break_long = close > highest_50
        is_break_short = close < lowest_50
        if is_long_trend and not is_break_long:
            continue
        if is_short_trend and not is_break_short:
            continue
        if is_long_trend:
            direction = "LONG"
        elif is_short_trend:
            direction = "SHORT"
        else:
            continue

        # 3. قوة الكسر - الحجم + الجسم
        if vol < VOLUME_MULT * v_avg:
            continue
        body = abs(close - open_p)
        candle_range = high - low
        if candle_range <= 0 or body < BODY_MIN_RATIO * candle_range:
            continue

        # 4. RSI
        if direction == "LONG" and not (RSI_LONG_MIN <= r <= RSI_LONG_MAX):
            continue
        if direction == "SHORT" and not (RSI_SHORT_MIN <= r <= RSI_SHORT_MAX):
            continue

        # 5. Funding - نجيب آخر Funding قبل وقت الشمعة (مش بعده - منع Lookahead)
        # نلاقي أقرب Funding timestamp <= ts
        funding = 0.0
        # funding_map مفاتيحها timestamps - نبحث عن الأقرب
        # لتحسين السرعة، نستخدم أقرب قيمة
        closest_ts = None
        for fts in funding_map.keys():
            if fts <= ts and (closest_ts is None or fts > closest_ts):
                closest_ts = fts
        if closest_ts is not None:
            funding = funding_map[closest_ts]
        if abs(funding) > FUNDING_MAX:
            continue

        breakout_price = close

        # --- تأكيد 15m: نبحث في 4 ساعات بعد شمعة 1H ---
        # شمعة 1H بتبدأ في ts، والـ 15m اللي بعدها بتبدأ من ts
        # هنلف على شموع 15m اللي بعد ts لحد ts + 4 ساعات
        found = None
        # نلاقي أول شمعة 15m بعد ts
        # نستخدم البحث الثنائي البسيط
        start_idx = None
        for idx, s in enumerate(m15_starts):
            if s >= ts:
                start_idx = idx
                break
        if start_idx is None:
            continue
        # 4 ساعات = 16 شمعة 15m
        for j in range(start_idx, min(start_idx + 16, len(m15_starts))):
            m15 = m15_by_time[m15_starts[j]]
            m15_close = m15["close"]
            m15_open = m15["open"]
            m15_low = m15["low"]
            m15_high = m15["high"]
            a15 = m15_atr[j]
            e50_15 = m15_ema50[j]
            if a15 is None or e50_15 is None:
                continue
            # منطقة إعادة الاختبار
            if direction == "LONG":
                zone_low = breakout_price - RETEST_ATR_MULT * a15
                zone_high = breakout_price
                # هل الشمعة لمست المنطقة؟
                if not (m15_low <= zone_high and m15_close >= zone_low):
                    continue
                # شمعة تأكيد: إغلاق جوه المنطقة أو فوقها، جسم صاعد، ذيل سفلي < 30%
                if m15_close < zone_low:
                    continue  # كسر فشل
                if m15_close <= m15_open:
                    continue
                candle_range_15 = m15_high - m15_low
                if candle_range_15 <= 0:
                    continue
                lower_wick = m15_open - m15_low if m15_close >= m15_open else m15_close - m15_low
                if lower_wick > 0.3 * candle_range_15:
                    continue
                # EMA 50 على 15m
                if m15_close < e50_15:
                    continue
                # تأكيد - الدخول بعد إغلاق الشمعة، مش في نصها (منع Lookahead)
                entry_price = m15_close  # ندخل على إغلاق شمعة التأكيد
                retest_low = m15_low
                stop = retest_low - STOP_ATR_MULT * a15
                R = entry_price - stop
                if R <= 0:
                    continue
                target1 = entry_price + TARGET1_R * R
                target2 = entry_price + TARGET2_R * R
                rr = TARGET2_R  # RR للهدف 2
                if rr < MIN_RR:
                    continue
                found = {
                    "entry": entry_price,
                    "stop": stop,
                    "target1": target1,
                    "target2": target2,
                    "R": R,
                    "entry_time": m15["start"],
                    "atr15": a15,
                    "direction": direction,
                    "breakout_price": breakout_price,
                    "funding_at_entry": funding,
                }
                break
            else:  # SHORT
                zone_low = breakout_price
                zone_high = breakout_price + RETEST_ATR_MULT * a15
                if not (m15_high >= zone_low and m15_close <= zone_high):
                    continue
                if m15_close > zone_high:
                    continue
                if m15_close >= m15_open:
                    continue
                candle_range_15 = m15_high - m15_low
                if candle_range_15 <= 0:
                    continue
                upper_wick = m15_high - m15_open if m15_close <= m15_open else m15_high - m15_close
                if upper_wick > 0.3 * candle_range_15:
                    continue
                if m15_close > e50_15:
                    continue
                entry_price = m15_close
                retest_high = m15_high
                stop = retest_high + STOP_ATR_MULT * a15
                R = stop - entry_price
                if R <= 0:
                    continue
                target1 = entry_price - TARGET1_R * R
                target2 = entry_price - TARGET2_R * R
                rr = TARGET2_R
                if rr < MIN_RR:
                    continue
                found = {
                    "entry": entry_price,
                    "stop": stop,
                    "target1": target1,
                    "target2": target2,
                    "R": R,
                    "entry_time": m15["start"],
                    "atr15": a15,
                    "direction": direction,
                    "breakout_price": breakout_price,
                    "funding_at_entry": funding,
                }
                break

        if found is None:
            continue  # انتهى الوقت من غير تأكيد

        # --- محاكاة الخروج: نلف على شموع 15m بعد الدخول ---
        # نبحث عن أول لمسة للستوب أو الهدف
        # منع Lookahead: بنبدأ من الشمعة اللي بعد شمعة الدخول
        exit_price = None
        exit_reason = None
        exit_time = None
        entry_idx = m15_idx_map.get(found["entry_time"], None)
        if entry_idx is None:
            continue
        # نلف لحد 200 شمعة 15m بعد الدخول (حوالي 50 ساعة)
        for k in range(entry_idx + 1, min(entry_idx + 200, len(m15_starts))):
            ck = m15_by_time[m15_starts[k]]
            # للـ LONG: لو Low <= Stop -> ستوب. لو High >= Target2 -> هدف 2. لو High >= Target1 ولسه مفيش خروج، نسجل هدف 1 بس نكمل للهدف 2 أو الستوب
            # للتبسيط: الخروج إما ستوب أو هدف 2 أو هدف 1 لو ضرب ستوب بعد هدف 1 (نحسب ربح هدف 1)
            # نطبق أولوية: لو الشمعة ضربت الستوب والهدف في نفس الشمعة، نعتبرها ستوب (أسوأ حالة)
            if direction == "LONG":
                hit_stop = ck["low"] <= found["stop"]
                hit_t2 = ck["high"] >= found["target2"]
                hit_t1 = ck["high"] >= found["target1"]
                if hit_stop and hit_t2:
                    exit_price = found["stop"]
                    exit_reason = "STOP"
                    exit_time = ck["start"]
                    break
                if hit_stop:
                    # لو كنا عدينا هدف 1 قبل كده، هنحسب ربح هدف 1 - للتبسيط هنعتبرها ستوب كامل لو مفيش تتبع
                    # هنا هنطبق: لو وصلنا هدف 1 قبل كده، نخرج على هدف 1
                    # للتبسيط في النسخة دي: نخرج ستوب
                    exit_price = found["stop"]
                    exit_reason = "STOP"
                    exit_time = ck["start"]
                    break
                if hit_t2:
                    exit_price = found["target2"]
                    exit_reason = "TARGET2"
                    exit_time = ck["start"]
                    break
                if hit_t1:
                    # نكمل للهدف 2 أو الستوب، بس نسجل إننا عدينا هدف 1
                    # للتبسيط، هنكمل اللوب
                    pass
            else:  # SHORT
                hit_stop = ck["high"] >= found["stop"]
                hit_t2 = ck["low"] <= found["target2"]
                hit_t1 = ck["low"] <= found["target1"]
                if hit_stop and hit_t2:
                    exit_price = found["stop"]
                    exit_reason = "STOP"
                    exit_time = ck["start"]
                    break
                if hit_stop:
                    exit_price = found["stop"]
                    exit_reason = "STOP"
                    exit_time = ck["start"]
                    break
                if hit_t2:
                    exit_price = found["target2"]
                    exit_reason = "TARGET2"
                    exit_time = ck["start"]
                    break
                if hit_t1:
                    pass
        # لو مفيش خروج، نخرج على آخر سعر متاح
        if exit_price is None:
            # نخرج على إغلاق آخر شمعة متاحة
            last_c = candles_15m[-1]
            exit_price = last_c["close"]
            exit_reason = "TIMEOUT"
            exit_time = last_c["start"]

        # --- حساب الربح بعد التكاليف ---
        entry = found["entry"]
        # Slippage: دخول أسوأ بنسبة slippage، خروج أسوأ بنسبة slippage
        if direction == "LONG":
            entry_exec = entry * (1 + slippage)
            exit_exec = exit_price * (1 - slippage)
            gross_pct = (exit_exec - entry_exec) / entry_exec
        else:
            entry_exec = entry * (1 - slippage)
            exit_exec = exit_price * (1 + slippage)
            gross_pct = (entry_exec - exit_exec) / entry_exec
        # Fees: دخول + خروج
        fees_pct = FEE_RATE * 2
        # Funding: كل 8 ساعات، نحسب عدد مرات Funding بين الدخول والخروج
        # للتبسيط: عدد الفترات = (exit_time - entry_time) / 8h
        hours_held = (exit_time - found["entry_time"]) / (1000 * 3600)
        funding_periods = int(hours_held // 8)
        # Funding تكلفة: لو LONG و Funding موجب، بتدفع. لو SHORT و Funding موجب، بتاخد.
        # نستخدم funding_at_entry كتقدير
        funding_cost_pct = 0.0
        if funding_periods > 0:
            if direction == "LONG":
                funding_cost_pct = funding * funding_periods
            else:
                funding_cost_pct = -funding * funding_periods
        net_pct = gross_pct - fees_pct - funding_cost_pct

        trades.append({
            "symbol": symbol,
            "direction": direction,
            "entry_time": found["entry_time"],
            "exit_time": exit_time,
            "entry": entry,
            "entry_exec": entry_exec,
            "exit": exit_price,
            "exit_exec": exit_exec,
            "stop": found["stop"],
            "target1": found["target1"],
            "target2": found["target2"],
            "exit_reason": exit_reason,
            "gross_pct": gross_pct,
            "fees_pct": fees_pct,
            "funding_cost_pct": funding_cost_pct,
            "net_pct": net_pct,
            "win": net_pct > 0,
            "R_multiple": net_pct / (found["R"] / entry) if entry != 0 else 0,
        })

    return trades

# ============ حساب المقاييس ============
def calc_metrics(trades: List[Dict]) -> Dict[str, Any]:
    if not trades:
        return {"trades": 0, "win_rate": 0, "profit_factor": 0, "total_return": 0, "max_drawdown": 0, "avg_win": 0, "avg_loss": 0}
    wins = [t for t in trades if t["win"]]
    losses = [t for t in trades if not t["win"]]
    win_rate = len(wins) / len(trades) * 100
    gross_profit = sum(t["net_pct"] for t in wins)
    gross_loss = abs(sum(t["net_pct"] for t in losses))
    pf = gross_profit / gross_loss if gross_loss > 0 else 999.0
    total_return = sum(t["net_pct"] for t in trades)
    # Max Drawdown - منحنى رأس المال
    equity = 100.0
    peak = 100.0
    max_dd = 0.0
    for t in trades:
        equity *= (1 + t["net_pct"])
        if equity > peak:
            peak = equity
        dd = (equity - peak) / peak * 100
        if dd < max_dd:
            max_dd = dd
    avg_win = sum(t["net_pct"] for t in wins) / len(wins) if wins else 0
    avg_loss = sum(t["net_pct"] for t in losses) / len(losses) if losses else 0
    return {
        "trades": len(trades),
        "win_rate": round(win_rate, 2),
        "profit_factor": round(pf, 3),
        "total_return_pct": round(total_return * 100, 2),
        "max_drawdown": round(max_dd, 2),
        "avg_win_pct": round(avg_win * 100, 3),
        "avg_loss_pct": round(avg_loss * 100, 3),
        "final_equity": round(equity, 2),
    }

def run_backtest(symbols: List[str], coin_holdout: List[str]):
    """
    يشغل الباكتيست على كل العملات، ويقسم العملات لـ Train (70%) و Holdout (30%)
    """
    # تحويل التواريخ لـ ms
    def to_ms(s: str) -> int:
        dt = datetime.strptime(s, "%Y-%m-%d").replace(tzinfo=timezone.utc)
        return int(dt.timestamp() * 1000)

    tuning_ms = (to_ms(TUNING_START), to_ms(TUNING_END))
    val_ms = (to_ms(VALIDATION_START), to_ms(VALIDATION_END))
    judge_ms = (to_ms(JUDGMENT_START), to_ms(JUDGMENT_END))

    all_results = {}
    # لكل عملة، نجيب بيانات كاملة 2021-2025
    for symbol in symbols:
        logger.info(f"=== {symbol} ===")
        # نجيب 1H و 15m للفترة الكاملة
        c1h = fetch_klines(symbol, "60", to_ms("2021-01-01"), to_ms("2025-12-31"))
        c15 = fetch_klines(symbol, "15", to_ms("2021-01-01"), to_ms("2025-12-31"))
        funding = fetch_funding_history(symbol, to_ms("2021-01-01"), to_ms("2025-12-31"))
        logger.info(f"{symbol} - 1H: {len(c1h)} - 15m: {len(c15)} - Funding points: {len(funding)}")
        # نقسم النتائج لكل فترة
        per_period = {}
        for name, (s_ms, e_ms) in [("tuning", tuning_ms), ("validation", val_ms), ("judgment", judge_ms)]:
            trades = backtest_symbol(symbol, c1h, c15, funding, s_ms, e_ms)
            metrics = calc_metrics(trades)
            per_period[name] = {"metrics": metrics, "trades": trades}
            logger.info(f"{symbol} {name}: {metrics}")
        all_results[symbol] = per_period
        time.sleep(1)

    # تجميع المقاييس لكل فترة - لكل العملات و للـ Holdout فقط
    summary = {}
    for period in ["tuning", "validation", "judgment"]:
        # كل العملات
        all_trades = []
        for sym, per in all_results.items():
            all_trades.extend(per[period]["trades"])
        metrics_all = calc_metrics(all_trades)
        # Holdout فقط - العملات اللي في القائمة
        hold_trades = []
        for sym in coin_holdout:
            if sym in all_results:
                hold_trades.extend(all_results[sym][period]["trades"])
        metrics_hold = calc_metrics(hold_trades)
        # Train فقط
        train_trades = []
        for sym in symbols:
            if sym not in coin_holdout:
                train_trades.extend(all_results[sym][period]["trades"])
        metrics_train = calc_metrics(train_trades)
        # نسبة العملات الخاسرة
        losing_coins = 0
        total_coins = 0
        per_coin = {}
        for sym, per in all_results.items():
            m = per[period]["metrics"]
            per_coin[sym] = m
            total_coins += 1
            if m["trades"] > 0 and m["total_return_pct"] < 0:
                losing_coins += 1
        losing_pct = (losing_coins / total_coins * 100) if total_coins else 0
        summary[period] = {
            "all": metrics_all,
            "train": metrics_train,
            "holdout": metrics_hold,
            "losing_coins_pct": round(losing_pct, 1),
            "per_coin": per_coin,
        }

    # تطبيق Stop Criteria على Judgment
    judge = summary["judgment"]
    val = summary["validation"]
    pf_judge = judge["all"]["profit_factor"]
    losing_pct_judge = judge["losing_coins_pct"]
    dd_judge = judge["all"]["max_drawdown"]
    # Drop من Validation لـ Judgment
    pf_val = val["all"]["profit_factor"]
    drop_pct = ((pf_val - pf_judge) / pf_val * 100) if pf_val > 0 else 0

    failures = []
    if pf_judge < FAIL_PF:
        failures.append(f"Profit Factor Judgment {pf_judge} < {FAIL_PF}")
    if losing_pct_judge > FAIL_LOSING_COINS_PCT:
        failures.append(f"Losing coins {losing_pct_judge}% > {FAIL_LOSING_COINS_PCT}%")
    if abs(dd_judge) > FAIL_MAX_DD:
        failures.append(f"Max Drawdown {dd_judge}% > {FAIL_MAX_DD}%")
    if drop_pct > FAIL_DROP_PCT:
        failures.append(f"PF Drop Validation->Judgment {drop_pct:.1f}% > {FAIL_DROP_PCT}% - Overfit")
    if judge["all"]["trades"] < 100:
        failures.append(f"Trades Judgment {judge['all']['trades']} < 100 - عينة غير كافية")

    verdict = "FAIL" if failures else "PASS"
    summary["verdict"] = verdict
    summary["failures"] = failures
    summary["checks"] = {
        "pf_judgment": pf_judge,
        "pf_validation": pf_val,
        "drop_pct": round(drop_pct, 1),
        "losing_coins_pct": losing_pct_judge,
        "max_drawdown": dd_judge,
        "trades_judgment": judge["all"]["trades"],
    }
    summary["config"] = {
        "fee": FEE_RATE,
        "slippage_btc": SLIPPAGE_BTC,
        "slippage_alt": SLIPPAGE_ALT,
        "tuning": f"{TUNING_START} to {TUNING_END}",
        "validation": f"{VALIDATION_START} to {VALIDATION_END}",
        "judgment": f"{JUDGMENT_START} to {JUDGMENT_END}",
        "coin_holdout": coin_holdout,
    }
    return summary, all_results

if __name__ == "__main__":
    # قائمة العملات - في النسخة الحقيقية بتيجي من universe.json
    # هنا مثال: 10 عملات رئيسية
    symbols = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT", "XRPUSDT", "DOGEUSDT", "ADAUSDT", "AVAXUSDT", "LINKUSDT", "TONUSDT"]
    # Coin Holdout 30% - عشوائي بذرة ثابتة عشان النتيجة تتكرر
    random.seed(42)
    holdout = random.sample(symbols, k=max(1, int(len(symbols) * 0.3)))
    logger.info(f"Holdout coins (30%): {holdout}")
    summary, details = run_backtest(symbols, holdout)
    # حفظ metrics.json
    os.makedirs("backtest/results", exist_ok=True)
    with open("backtest/results/metrics.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)
    # حفظ كل الصفقات
    all_trades = []
    for sym, per in details.items():
        for period, data in per.items():
            for t in data["trades"]:
                t2 = dict(t)
                t2["period"] = period
                all_trades.append(t2)
    import csv
    if all_trades:
        with open("backtest/results/backtest_trades.csv", "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(all_trades[0].keys()))
            writer.writeheader()
            writer.writerows(all_trades)
    logger.info(f"VERDICT: {summary['verdict']}")
    logger.info(f"Failures: {summary['failures']}")
    print(f"VERDICT: {summary['verdict']}")
    print(json.dumps(summary["checks"], indent=2))
