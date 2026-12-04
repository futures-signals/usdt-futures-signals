# regime/classifier.py
# Market Regime Classifier - Final
# 4 regimes: TREND_UP, TREND_DOWN, RANGE, NO_TRADE
# Standard library only. No pandas, no requests.
# All measures from closed candle i-1 only. Guard rejects at_index > len-2.
# Breadth / Funding / Turnover are passed in ready from scanner, with their at_index.
# State: atomic write (temp + os.replace) + separate file per mode.
# Backtest never writes scanner/trigger state files.

import json
import os
import math
import tempfile
import time
from typing import List, Dict, Any, Optional, Tuple

# CONFIG - single source for all numbers.
# [hypothesis] = tunable, 8 only. [fixed] = protection, do not tune.
CONFIG = {
    # --- 8 tunable [hypothesis] ---
    "ADX_TREND_ENTER": 25.0,  # [hypothesis] 1
    "ADX_TREND_EXIT": 20.0,  # [hypothesis] 2 - hysteresis with ENTER
    "EMA_SLOPE_TREND": 0.8,  # [hypothesis] 3 - EMA50 slope in ATR units
    "EMA_SLOPE_EXIT": 0.3,  # [hypothesis] 4
    "ATR_PCT_HIGH_VOL": 80.0,  # [hypothesis] 5
    "BOLLINGER_PCT_SQUEEZE": 15.0,  # [hypothesis] 6 - squeeze = watchlist only
    "BREADTH_TREND_UP_MIN": 60.0,  # [hypothesis] 7
    "BREADTH_TREND_DOWN_MAX": 40.0,  # [hypothesis] 8
    # --- fixed rules [fixed] ---
    "ADX_PERIOD": 14,  # [fixed] Wilder standard
    "EMA_FAST": 50,  # [fixed]
    "EMA_SLOW": 200,  # [fixed]
    "EMA_SLOPE_LOOKBACK": 20,  # [fixed]
    "ATR_PERIOD": 14,  # [fixed] Wilder standard
    "ATR_PERCENTILE_LOOKBACK": 100,  # [fixed]
    "BOLLINGER_PERIOD": 20,  # [fixed] Bollinger standard
    "BOLLINGER_STD": 2.0,  # [fixed] Bollinger standard
    "BOLLINGER_PERCENTILE_LOOKBACK": 100,  # [fixed]
    "HYSTERESIS_CONFIRM_CANDLES": 2,  # [fixed] normal regime change
    "MARKET_NO_TRADE_EXIT_CANDLES": 2,  # [fixed] exit NO_TRADE, market - was 4, reduced to 2
    "COIN_NO_TRADE_EXIT_CANDLES": 2,  # [fixed] exit NO_TRADE, coin - was 4, reduced to 2
    "BTC_CRASH_24H_PCT": 8.0,  # [fixed]
    "FUNDING_EXTREME": 0.0008,  # [fixed] 0.08%
    "BREADTH_EXTREME_LOW": 20.0,  # [fixed]
    "BREADTH_EXTREME_HIGH": 85.0,  # [fixed]
    "MIN_CANDLES": 250,  # [fixed] warmup for EMA200
    "MIN_TURNOVER_24H": 60_000_000,  # [fixed] liquidity filter, change only here
    "ADX_CACHE_TTL_SEC": 3600,  # [fixed] 1 hour
    "ADX_CACHE_MAX_KEYS": 100,  # [fixed] eviction bound
}

STATE_FILES = {
    "scanner": "regime_state_scanner.json",
    "trigger": "regime_state_trigger.json",
    "backtest": "regime_state_backtest.json",
}
DEFAULT_STATE_FILE = STATE_FILES["scanner"]

def guard_at_index(candles_len: int, at_index: int) -> Tuple[bool, str]:
    if not isinstance(at_index, int) or not isinstance(candles_len, int):
        return False, "at_index or candles_len not int"
    if at_index < 0:
        return False, "at_index negative"
    if at_index > candles_len - 2:
        return False, f"at_index {at_index} > len-2 ({candles_len - 2}) - current candle or invalid index - lookahead rejected"
    return True, "OK"

def ema_series(prices: List[float], period: int) -> List[Optional[float]]:
    out: List[Optional[float]] = [None] * len(prices)
    if len(prices) < period:
        return out
    k = 2.0 / (period + 1)
    sma = sum(prices[:period]) / period
    out[period - 1] = sma
    prev = sma
    for i in range(period, len(prices)):
        cur = prices[i] * k + prev * (1 - k)
        out[i] = cur
        prev = cur
    return out

# ADX cache: dict per coin. Key = symbol + last candle timestamp + period.
_ADX_CACHE: Dict[str, Tuple[List[Optional[float]], float]] = {}
_ADX_CACHE_STATS = {"hits": 0, "misses": 0}

def _adx_cache_key(symbol: str, candles: List[Dict[str, Any]], period: int) -> str:
    # Last candle timestamp is the identity. If candles carry no timestamp, fall back to len + last close.
    last = candles[-1] if candles else {}
    ts = last.get("start", last.get("timestamp", last.get("time", "unknown")))
    last_close = last.get("close", "unknown")
    return f"{symbol}|{ts}|{last_close}|{len(candles)}|{period}"

def calc_adx_cached(symbol: str, candles: List[Dict[str, Any]], period: int = 14) -> List[Optional[float]]:
    key = _adx_cache_key(symbol, candles, period)
    now = time.time()
    entry = _ADX_CACHE.get(key)
    if entry is not None and (now - entry[1]) < CONFIG["ADX_CACHE_TTL_SEC"]:
        _ADX_CACHE_STATS["hits"] += 1
        return entry[0]
    _ADX_CACHE_STATS["misses"] += 1
    highs = [c["high"] for c in candles]
    lows = [c["low"] for c in candles]
    closes = [c["close"] for c in candles]
    result = calc_adx(highs, lows, closes, period)
    if len(_ADX_CACHE) >= CONFIG["ADX_CACHE_MAX_KEYS"]:
        # Evict oldest entry
        oldest = min(_ADX_CACHE.items(), key=lambda kv: kv[1][1])[0]
        del _ADX_CACHE[oldest]
    _ADX_CACHE[key] = (result, now)
    return result

def clear_adx_cache() -> None:
    _ADX_CACHE.clear()
    _ADX_CACHE_STATS["hits"] = 0
    _ADX_CACHE_STATS["misses"] = 0

def calc_adx(highs: List[float], lows: List[float], closes: List[float], period: int = 14) -> List[Optional[float]]:
    """
    ADX Wilder. Wilder smoothing uses factor 1/period, NOT EMA factor 2/(period+1).
    Manual example (period=2):
      TR=[2.5,2.5,2.5,2.5], +DM=[2,2,2,2], -DM=[0,0,0,0]
      First: ATR0=(2.5+2.5)/2=2.5, +DM0=2.0, -DM0=0.0
      Next (idx=2): ATR=(2.5*(2-1)+2.5)/2=2.5, +DM=(2*1+2)/2=2.0, -DM=0
        +DI=100*2/2.5=80, -DI=0, DX=100*|80-0|/(80+0)=100
      Next (idx=3): same, DX=100. ADX first = (100+100)/2=100 at closes index 4.
    DX indexing: tr_list starts at candle 1, so DX for tr_list[idx] belongs to closes[idx+1].
    """
    n = len(closes)
    out: List[Optional[float]] = [None] * n
    if n < period + 1:
        return out
    tr_list: List[float] = []
    plus_dm: List[float] = []
    minus_dm: List[float] = []
    for i in range(1, n):
        tr = max(highs[i] - lows[i], abs(highs[i] - closes[i - 1]), abs(lows[i] - closes[i - 1]))
        tr_list.append(tr)
        up = highs[i] - highs[i - 1]
        down = lows[i - 1] - lows[i]
        plus_dm.append(up if (up > down and up > 0) else 0.0)
        minus_dm.append(down if (down > up and down > 0) else 0.0)
    if len(tr_list) < period:
        return out
    atr = sum(tr_list[:period]) / period
    p_dm = sum(plus_dm[:period]) / period
    m_dm = sum(minus_dm[:period]) / period
    dx_list: List[Optional[float]] = [None] * n
    for idx in range(period, len(tr_list)):
        atr = (atr * (period - 1) + tr_list[idx]) / period
        p_dm = (p_dm * (period - 1) + plus_dm[idx]) / period
        m_dm = (m_dm * (period - 1) + minus_dm[idx]) / period
        if atr == 0:
            dx = 0.0
        else:
            p_di = 100.0 * p_dm / atr
            m_di = 100.0 * m_dm / atr
            denom = p_di + m_di
            dx = 100.0 * abs(p_di - m_di) / denom if denom != 0 else 0.0
        dx_list[idx + 1] = dx
    valid_dx = [(i, v) for i, v in enumerate(dx_list) if v is not None]
    if len(valid_dx) < period:
        return out
    first_vals = [v for _, v in valid_dx[:period]]
    adx = sum(first_vals) / period
    first_idx = valid_dx[period - 1][0]
    out[first_idx] = adx
    for k in range(period, len(valid_dx)):
        idx, dx_v = valid_dx[k]
        adx = (adx * (period - 1) + dx_v) / period
        out[idx] = adx
    return out

def calc_ema_slope(ema_values: List[Optional[float]], atr_values: List[Optional[float]], lookback: int = 20, at_index: int = -1) -> Optional[float]:
    if at_index < 0:
        at_index = len(ema_values) - 1
    if at_index < lookback:
        return None
    e_now = ema_values[at_index]
    e_old = ema_values[at_index - lookback]
    atr_now = atr_values[at_index]
    if e_now is None or e_old is None or atr_now is None or atr_now == 0:
        return None
    return (e_now - e_old) / (atr_now * lookback)

def calc_atr_series(highs: List[float], lows: List[float], closes: List[float], period: int = 14) -> List[Optional[float]]:
    out: List[Optional[float]] = [None] * len(closes)
    if len(closes) < period + 1:
        return out
    trs: List[float] = []
    for i in range(1, len(closes)):
        tr = max(highs[i] - lows[i], abs(highs[i] - closes[i - 1]), abs(lows[i] - closes[i - 1]))
        trs.append(tr)
    atr = sum(trs[:period]) / period
    out[period] = atr
    for i in range(period + 1, len(closes)):
        atr = (atr * (period - 1) + trs[i - 1]) / period
        out[i] = atr
    return out

def calc_percentile(current: float, history: List[float]) -> Optional[float]:
    if not history:
        return None
    below = sum(1 for v in history if v < current)
    return (below / len(history)) * 100.0

def calc_atr_percentile(atr_values: List[Optional[float]], at_index: int, lookback: int = 100) -> Optional[float]:
    if at_index < 1:
        return None
    cur = atr_values[at_index]
    if cur is None:
        return None
    start = max(0, at_index - lookback)
    hist = [v for v in atr_values[start:at_index] if v is not None]
    return calc_percentile(cur, hist)

def calc_bollinger_width(closes: List[float], period: int = 20, std_mult: float = 2.0) -> List[Optional[float]]:
    out: List[Optional[float]] = [None] * len(closes)
    if len(closes) < period:
        return out
    for i in range(period - 1, len(closes)):
        window = closes[i - period + 1: i + 1]
        mean = sum(window) / period
        var = sum((x - mean) ** 2 for x in window) / period
        std = math.sqrt(var)
        upper = mean + std_mult * std
        lower = mean - std_mult * std
        out[i] = (upper - lower) / mean * 100.0 if mean != 0 else None
    return out

def calc_bollinger_width_percentile(width_values: List[Optional[float]], at_index: int, lookback: int = 100) -> Optional[float]:
    if at_index < 1:
        return None
    cur = width_values[at_index]
    if cur is None:
        return None
    start = max(0, at_index - lookback)
    hist = [v for v in width_values[start:at_index] if v is not None]
    return calc_percentile(cur, hist)

def calc_funding_stats(btc_funding: Optional[float], top10_funding: List[Optional[float]]) -> Dict[str, Any]:
    # Inputs are ready from scanner. None = unknown, never invented.
    valid_top = [v for v in top10_funding if v is not None]
    avg_top = sum(valid_top) / len(valid_top) if valid_top else None
    return {
        "btc_funding": btc_funding if btc_funding is not None else "unknown",
        "top10_avg_funding": avg_top if avg_top is not None else "unknown",
        "is_extreme": (
            (btc_funding is not None and abs(btc_funding) > CONFIG["FUNDING_EXTREME"])
            or (avg_top is not None and abs(avg_top) > CONFIG["FUNDING_EXTREME"])
        ),
    }

def _atomic_write_json(path: str, data: Any) -> None:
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

def load_state(mode: str = "scanner") -> Dict[str, Any]:
    state_file = STATE_FILES.get(mode, DEFAULT_STATE_FILE)
    default = {"market_regime": "RANGE", "market_regime_pending": None, "market_regime_pending_count": 0, "coin_regimes": {}, "updated_at": None, "mode": mode}
    if not os.path.exists(state_file):
        return default
    try:
        with open(state_file, "r", encoding="utf-8") as f:
            data = json.load(f)
        if "market_regime" not in data or "coin_regimes" not in data:
            return default
        return data
    except Exception:
        return default

def save_state(state: Dict[str, Any], mode: str = "scanner") -> None:
    # Backtest never writes any state file. It must use in-memory state only.
    if mode == "backtest":
        raise ValueError("Backtest must not write state files - use in-memory state with save=False")
    state_file = STATE_FILES.get(mode, DEFAULT_STATE_FILE)
    # Extra guard: never write scanner/trigger files from backtest mode is handled above.
    # Never write to scanner/trigger files unless mode is exactly that mode.
    if mode not in ("scanner", "trigger"):
        raise ValueError(f"Unknown state mode: {mode}")
    _atomic_write_json(state_file, state)

def classify_market(
    btc_candles: List[Dict[str, Any]],
    breadth_value: Optional[float],
    breadth_at_index: Optional[int],
    btc_funding: Optional[float],
    top10_funding: List[Optional[float]],
    at_index: int,
    state: Optional[Dict[str, Any]] = None,
) -> Tuple[str, Dict[str, Any]]:
    if state is None:
        state = load_state("scanner")
    ok, msg = guard_at_index(len(btc_candles), at_index)
    if not ok:
        return "NO_TRADE", {"reason": msg, "at_index": at_index, "btc_candles": len(btc_candles)}
    if len(btc_candles) < CONFIG["MIN_CANDLES"] or at_index < CONFIG["MIN_CANDLES"]:
        return "NO_TRADE", {"reason": "insufficient BTC data", "btc_candles": len(btc_candles), "at_index": at_index}
    # Breadth mismatch -> unknown, never trust breadth from another candle
    breadth = breadth_value if (breadth_at_index is not None and breadth_at_index == at_index) else None
    breadth_mismatch = breadth_at_index is not None and breadth_at_index != at_index
    btc_closes = [c["close"] for c in btc_candles]
    btc_highs = [c["high"] for c in btc_candles]
    btc_lows = [c["low"] for c in btc_candles]
    adx_list = calc_adx_cached("BTCUSDT", btc_candles, CONFIG["ADX_PERIOD"])
    ema50_list = ema_series(btc_closes, CONFIG["EMA_FAST"])
    atr_list = calc_atr_series(btc_highs, btc_lows, btc_closes, CONFIG["ATR_PERIOD"])
    adx_v = adx_list[at_index] if at_index < len(adx_list) else None
    slope = calc_ema_slope(ema50_list, atr_list, CONFIG["EMA_SLOPE_LOOKBACK"], at_index)
    atr_pct = calc_atr_percentile(atr_list, at_index, CONFIG["ATR_PERCENTILE_LOOKBACK"])
    funding_stats = calc_funding_stats(btc_funding, top10_funding)
    evidences: Dict[str, Any] = {
        "adx": adx_v if adx_v is not None else "unknown",
        "ema_slope": slope if slope is not None else "unknown",
        "atr_percentile": atr_pct if atr_pct is not None else "unknown",
        "breadth": breadth if breadth is not None else "unknown",
        "breadth_mismatch": breadth_mismatch,
        "funding_btc": funding_stats["btc_funding"],
        "funding_top10_avg": funding_stats["top10_avg_funding"],
        "at_index": at_index,
    }
    if at_index >= 24:
        btc_now = btc_closes[at_index]
        btc_24h_ago = btc_closes[at_index - 24]
        if btc_24h_ago != 0:
            drop_pct = (btc_now - btc_24h_ago) / btc_24h_ago * 100.0
            evidences["btc_24h_change_pct"] = round(drop_pct, 2)
            if drop_pct < -CONFIG["BTC_CRASH_24H_PCT"]:
                evidences["reason"] = f"BTC drop {drop_pct:.1f}% in 24h"
                return _apply_market_hysteresis("NO_TRADE", evidences, state, is_no_trade=True)
    if funding_stats["is_extreme"]:
        evidences["reason"] = "Funding extreme"
        return _apply_market_hysteresis("NO_TRADE", evidences, state, is_no_trade=True)
    if breadth is not None and (breadth < CONFIG["BREADTH_EXTREME_LOW"] or breadth > CONFIG["BREADTH_EXTREME_HIGH"]):
        evidences["reason"] = f"Breadth extreme {breadth:.1f}%"
        return _apply_market_hysteresis("NO_TRADE", evidences, state, is_no_trade=True)
    if atr_pct is not None and adx_v is not None:
        if atr_pct > CONFIG["ATR_PCT_HIGH_VOL"] and adx_v < CONFIG["ADX_TREND_ENTER"]:
            evidences["reason"] = f"High vol {atr_pct:.1f}% without trend ADX {adx_v:.1f}"
            return _apply_market_hysteresis("NO_TRADE", evidences, state, is_no_trade=True)
    if adx_v is None or slope is None or breadth is None:
        evidences["reason"] = "metric unknown - safe RANGE"
        return _apply_market_hysteresis("RANGE", evidences, state, is_no_trade=False)
    if adx_v > CONFIG["ADX_TREND_ENTER"] and slope > CONFIG["EMA_SLOPE_TREND"] and breadth > CONFIG["BREADTH_TREND_UP_MIN"]:
        evidences["reason"] = "Strong ADX + up slope + up breadth"
        return _apply_market_hysteresis("TREND_UP", evidences, state, is_no_trade=False)
    if adx_v > CONFIG["ADX_TREND_ENTER"] and slope < -CONFIG["EMA_SLOPE_TREND"] and breadth < CONFIG["BREADTH_TREND_DOWN_MAX"]:
        evidences["reason"] = "Strong ADX + down slope + down breadth"
        return _apply_market_hysteresis("TREND_DOWN", evidences, state, is_no_trade=False)
    evidences["reason"] = "No strong trend conditions"
    return _apply_market_hysteresis("RANGE", evidences, state, is_no_trade=False)

def _apply_market_hysteresis(candidate: str, evidences: Dict[str, Any], state: Dict[str, Any], is_no_trade: bool) -> Tuple[str, Dict[str, Any]]:
    current = state.get("market_regime", "RANGE")
    pending = state.get("market_regime_pending")
    pending_count = state.get("market_regime_pending_count", 0)
    if current == "NO_TRADE" and not is_no_trade:
        if pending == candidate:
            pending_count += 1
        else:
            pending = candidate
            pending_count = 1
        state["market_regime_pending"] = pending
        state["market_regime_pending_count"] = pending_count
        if pending_count >= CONFIG["MARKET_NO_TRADE_EXIT_CANDLES"]:
            state["market_regime"] = candidate
            state["market_regime_pending"] = None
            state["market_regime_pending_count"] = 0
            evidences["hysteresis"] = f"Exited NO_TRADE after {pending_count} candles"
            return candidate, evidences
        evidences["hysteresis"] = f"Still NO_TRADE - waiting {pending_count}/{CONFIG['MARKET_NO_TRADE_EXIT_CANDLES']}"
        return "NO_TRADE", evidences
    if is_no_trade:
        state["market_regime"] = "NO_TRADE"
        state["market_regime_pending"] = None
        state["market_regime_pending_count"] = 0
        return "NO_TRADE", evidences
    if candidate == current:
        state["market_regime_pending"] = None
        state["market_regime_pending_count"] = 0
        return current, evidences
    if pending == candidate:
        pending_count += 1
    else:
        pending = candidate
        pending_count = 1
    state["market_regime_pending"] = pending
    state["market_regime_pending_count"] = pending_count
    if pending_count >= CONFIG["HYSTERESIS_CONFIRM_CANDLES"]:
        state["market_regime"] = candidate
        state["market_regime_pending"] = None
        state["market_regime_pending_count"] = 0
        evidences["hysteresis"] = f"Changed to {candidate} after {pending_count} candles"
        return candidate, evidences
    evidences["hysteresis"] = f"Candidate {candidate} waiting {pending_count}/{CONFIG['HYSTERESIS_CONFIRM_CANDLES']}"
    return current, evidences

def classify_coin(
    symbol: str,
    candles: List[Dict[str, Any]],
    market_regime: str,
    at_index: int,
    state: Optional[Dict[str, Any]] = None,
    turnover_24h: Optional[float] = None,
    turnover_at_index: Optional[int] = None,
) -> Tuple[str, Dict[str, Any]]:
    if state is None:
        state = load_state("scanner")
    ok, msg = guard_at_index(len(candles), at_index)
    if not ok:
        return "NO_TRADE", {"reason": msg, "symbol": symbol, "at_index": at_index}
    if market_regime == "NO_TRADE":
        return "NO_TRADE", {"reason": "Market is NO_TRADE", "symbol": symbol}
    if len(candles) < CONFIG["MIN_CANDLES"] or at_index < CONFIG["MIN_CANDLES"]:
        return "NO_TRADE", {"reason": "insufficient data", "symbol": symbol, "candles": len(candles)}
    # Turnover mismatch -> unknown
    turnover = turnover_24h if (turnover_at_index is not None and turnover_at_index == at_index) else None
    turnover_mismatch = turnover_at_index is not None and turnover_at_index != at_index
    closes = [c["close"] for c in candles]
    highs = [c["high"] for c in candles]
    lows = [c["low"] for c in candles]
    adx_list = calc_adx_cached(symbol, candles, CONFIG["ADX_PERIOD"])
    ema50_list = ema_series(closes, CONFIG["EMA_FAST"])
    ema200_list = ema_series(closes, CONFIG["EMA_SLOW"])
    atr_list = calc_atr_series(highs, lows, closes, CONFIG["ATR_PERIOD"])
    boll_width = calc_bollinger_width(closes, CONFIG["BOLLINGER_PERIOD"], CONFIG["BOLLINGER_STD"])
    adx_v = adx_list[at_index] if at_index < len(adx_list) else None
    slope = calc_ema_slope(ema50_list, atr_list, CONFIG["EMA_SLOPE_LOOKBACK"], at_index)
    atr_pct = calc_atr_percentile(atr_list, at_index, CONFIG["ATR_PERCENTILE_LOOKBACK"])
    boll_pct = calc_bollinger_width_percentile(boll_width, at_index, CONFIG["BOLLINGER_PERCENTILE_LOOKBACK"])
    e200 = ema200_list[at_index] if at_index < len(ema200_list) else None
    close_v = closes[at_index]
    evidences: Dict[str, Any] = {
        "symbol": symbol,
        "adx": adx_v if adx_v is not None else "unknown",
        "ema_slope": slope if slope is not None else "unknown",
        "atr_percentile": atr_pct if atr_pct is not None else "unknown",
        "bollinger_pct": boll_pct if boll_pct is not None else "unknown",
        "close_vs_ema200": "unknown",
        "at_index": at_index,
        "is_squeeze": False,
        "turnover_24h_at_signal": turnover if turnover is not None else "unknown",
        "turnover_mismatch": turnover_mismatch,
    }
    if e200 is not None:
        evidences["close_vs_ema200"] = "above" if close_v > e200 else "below"
    if turnover is None:
        evidences["reason"] = "turnover unknown or at_index mismatch - cannot verify liquidity"
        return _apply_coin_hysteresis(symbol, "NO_TRADE", evidences, state)
    if turnover < CONFIG["MIN_TURNOVER_24H"]:
        evidences["reason"] = f"Turnover {turnover:,.0f} < {CONFIG['MIN_TURNOVER_24H']:,.0f}"
        return _apply_coin_hysteresis(symbol, "NO_TRADE", evidences, state)
    if atr_pct is not None and adx_v is not None:
        if atr_pct > CONFIG["ATR_PCT_HIGH_VOL"] and adx_v < CONFIG["ADX_TREND_ENTER"]:
            evidences["reason"] = f"High vol {atr_pct:.1f}% without trend"
            return _apply_coin_hysteresis(symbol, "NO_TRADE", evidences, state)
    if boll_pct is not None and boll_pct < CONFIG["BOLLINGER_PCT_SQUEEZE"]:
        evidences["is_squeeze"] = True
        evidences["squeeze_note"] = "Squeeze - watchlist for breakout, no entry now"
    if adx_v is None or slope is None or e200 is None:
        evidences["reason"] = "metric unknown - safe RANGE"
        return _apply_coin_hysteresis(symbol, "RANGE", evidences, state)
    if adx_v > CONFIG["ADX_TREND_ENTER"] and slope > CONFIG["EMA_SLOPE_TREND"] and close_v > e200:
        evidences["reason"] = "Strong ADX + up slope + above EMA200"
        return _apply_coin_hysteresis(symbol, "TREND_UP", evidences, state)
    if adx_v > CONFIG["ADX_TREND_ENTER"] and slope < -CONFIG["EMA_SLOPE_TREND"] and close_v < e200:
        evidences["reason"] = "Strong ADX + down slope + below EMA200"
        return _apply_coin_hysteresis(symbol, "TREND_DOWN", evidences, state)
    evidences["reason"] = "No strong trend conditions"
    return _apply_coin_hysteresis(symbol, "RANGE", evidences, state)

def _apply_coin_hysteresis(symbol: str, candidate: str, evidences: Dict[str, Any], state: Dict[str, Any]) -> Tuple[str, Dict[str, Any]]:
    coin_state = state.get("coin_regimes", {}).get(symbol, {"regime": "RANGE", "pending": None, "pending_count": 0})
    current = coin_state.get("regime", "RANGE")
    pending = coin_state.get("pending")
    pending_count = coin_state.get("pending_count", 0)
    if candidate == "NO_TRADE":
        coin_state = {"regime": "NO_TRADE", "pending": None, "pending_count": 0}
        state.setdefault("coin_regimes", {})[symbol] = coin_state
        return "NO_TRADE", evidences
    if current == "NO_TRADE":
        if pending == candidate:
            pending_count += 1
        else:
            pending = candidate
            pending_count = 1
        coin_state = {"regime": "NO_TRADE", "pending": pending, "pending_count": pending_count}
        state.setdefault("coin_regimes", {})[symbol] = coin_state
        if pending_count >= CONFIG["COIN_NO_TRADE_EXIT_CANDLES"]:
            coin_state = {"regime": candidate, "pending": None, "pending_count": 0}
            state["coin_regimes"][symbol] = coin_state
            return candidate, evidences
        return "NO_TRADE", evidences
    if candidate == current:
        coin_state = {"regime": current, "pending": None, "pending_count": 0}
        state.setdefault("coin_regimes", {})[symbol] = coin_state
        return current, evidences
    if pending == candidate:
        pending_count += 1
    else:
        pending = candidate
        pending_count = 1
    coin_state = {"regime": current, "pending": pending, "pending_count": pending_count}
    state.setdefault("coin_regimes", {})[symbol] = coin_state
    if pending_count >= CONFIG["HYSTERESIS_CONFIRM_CANDLES"]:
        coin_state = {"regime": candidate, "pending": None, "pending_count": 0}
        state["coin_regimes"][symbol] = coin_state
        evidences["hysteresis"] = f"Changed to {candidate} after {pending_count} candles"
        return candidate, evidences
    evidences["hysteresis"] = f"Candidate {candidate} waiting {pending_count}/2"
    return current, evidences

def classify_all(
    btc_candles: List[Dict[str, Any]],
    all_candles: Dict[str, List[Dict[str, Any]]],
    turnover_map: Dict[str, float],
    breadth_value: Optional[float],
    breadth_at_index: Optional[int],
    btc_funding: Optional[float],
    top10_funding: List[Optional[float]],
    at_index: int,
    state: Optional[Dict[str, Any]] = None,
    mode: str = "scanner",
    save: bool = True,
) -> Dict[str, Any]:
    # Backtest must never write state files.
    if mode == "backtest" and save:
        raise ValueError("Backtest must not write state files - pass save=False and in-memory state")
    if state is None:
        if mode == "backtest":
            state = {"market_regime": "RANGE", "market_regime_pending": None, "market_regime_pending_count": 0, "coin_regimes": {}, "updated_at": None, "mode": "backtest"}
        else:
            state = load_state(mode)
    ok, msg = guard_at_index(len(btc_candles), at_index)
    if not ok:
        return {"market_regime": "NO_TRADE", "market_evidences": {"reason": msg, "at_index": at_index}, "coins": {}, "at_index": at_index}
    market_regime, market_evid = classify_market(btc_candles, breadth_value, breadth_at_index, btc_funding, top10_funding, at_index, state)
    coin_results: Dict[str, Dict[str, Any]] = {}
    for sym, candles in all_candles.items():
        if sym == "BTCUSDT":
            continue
        ok_c, _ = guard_at_index(len(candles), at_index)
        if not ok_c:
            coin_results[sym] = {"regime": "NO_TRADE", "evidences": {"reason": "at_index invalid for this coin", "symbol": sym}}
            continue
        r, ev = classify_coin(sym, candles, market_regime, at_index, state, turnover_map.get(sym), turnover_at_index=at_index)
        coin_results[sym] = {"regime": r, "evidences": ev}
    result = {"market_regime": market_regime, "market_evidences": market_evid, "coins": coin_results, "at_index": at_index, "adx_cache": dict(_ADX_CACHE_STATS)}
    if save:
        # save_state itself also refuses backtest
        save_state(state, mode)
    return result

if __name__ == "__main__":
    import random
    random.seed(42)
    candles = []
    price = 100.0
    for i in range(300):
        price += random.uniform(0.2, 0.8)
        candles.append({"start": i, "open": price - 0.3, "high": price + 0.5, "low": price - 0.5, "close": price, "volume": 1000, "turnover": 5_000_000})
    btc = candles
    all_c = {"BTCUSDT": btc, "ETHUSDT": candles}
    turnover = {"BTCUSDT": 500_000_000, "ETHUSDT": 200_000_000}
    out = classify_all(btc, all_c, turnover, breadth_value=70.0, breadth_at_index=298, btc_funding=0.0001, top10_funding=[0.0001]*10, at_index=298, mode="scanner", save=False)
    print("Market:", out["market_regime"])
    print("Market evidences:", out["market_evidences"])
    for sym, v in out["coins"].items():
        print(sym, v["regime"], v["evidences"].get("reason"))
    print("ADX Cache:", out["adx_cache"])
    print("CONFIG tunable: 8")
