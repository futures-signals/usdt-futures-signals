"""
scanner/universe.py
الهدف: بناء الكون - كل عملات USDT Perpetual اللي Turnover 24h >= 60M دولار
المصدر الأساسي: Bybit (Bytick ثم Bybit) - البديل: OKX
المخرجات: قائمة عملات نظيفة جاهزة للفحص على 1H
القواعد:
 - Turnover >= 60,000,000
 - Spread (Ask - Bid) / Mid <= 0.08%  (لو أوسع من كده، التنفيذ هيبقى مكلف)
 - العملة مش في قائمة الاستبعاد (Stablecoins مش Perp، أو عملات مشطوبة قريب)
 - لو المصدر فشل، جرب البديل تلقائياً
"""

import time
import json
import logging
from typing import List, Dict, Any, Optional
from dataclasses import dataclass, asdict
import requests

# إعداد اللوجز
logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)

# ================== الإعدادات الثابتة ==================
MIN_TURNOVER_USD = 60_000_000  # 60 مليون دولار - ثابت في SPEC
MAX_SPREAD_PCT = 0.0008  # 0.08% - لو Spread أكبر من كده، نستبعد العملة
REQUEST_TIMEOUT = 20  # ثانية
SLEEP_BETWEEN_REQUESTS = 0.6  # ثانية - عشان منكسرش Rate Limit Bybit (120 طلب / دقيقة)
MAX_RETRIES = 3
RETRY_BACKOFF = 2.0  # ثانية - تتضاعف مع كل محاولة

# عملات مستبعدة دائماً - مش Perp حقيقي أو مشاكل سيولة
EXCLUDED_SYMBOLS = {
    "USDCUSDT", "USDEUSDT", "DAIUSDT", "TUSDUSDT", "FDUSDUSDT",
}

# ================== نموذج البيانات ==================
@dataclass
class UniverseCoin:
    symbol: str
    turnover_24h: float
    last_price: float
    bid: float
    ask: float
    spread_pct: float
    funding_rate: Optional[float]
    source: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

# ================== طبقة الطلبات مع Retry و Rate Limit ==================
def safe_get(url: str, timeout: int = REQUEST_TIMEOUT) -> Optional[Dict[str, Any]]:
    """
    طلب GET آمن: Retry 3 مرات، مع Backoff، ويرجع None لو فشل تماماً.
    """
    headers = {"User-Agent": "Mozilla/5.0", "Accept": "application/json"}
    last_error = None
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            resp = requests.get(url, headers=headers, timeout=timeout)
            # 200 = نجاح
            if resp.status_code == 200:
                return resp.json()
            # 403 / 451 = محجوب - مفيش فايدة نعيد
            if resp.status_code in (403, 451):
                logger.warning(f"Blocked {resp.status_code} for {url} - لا تعيد المحاولة")
                return None
            # 429 = Rate Limit - استنى أطول
            if resp.status_code == 429:
                wait = RETRY_BACKOFF * attempt * 2
                logger.warning(f"Rate Limit 429 - انتظار {wait}s ثم إعادة")
                time.sleep(wait)
                continue
            # أي كود تاني - حاول تاني
            logger.warning(f"HTTP {resp.status_code} for {url} - محاولة {attempt}/{MAX_RETRIES}")
            last_error = f"HTTP {resp.status_code}"
        except requests.exceptions.Timeout:
            logger.warning(f"Timeout - محاولة {attempt}/{MAX_RETRIES} لـ {url}")
            last_error = "Timeout"
        except requests.exceptions.RequestException as e:
            logger.warning(f"Request error {e} - محاولة {attempt}/{MAX_RETRIES}")
            last_error = str(e)
        # Backoff قبل المحاولة الجاية
        if attempt < MAX_RETRIES:
            time.sleep(RETRY_BACKOFF * attempt)
    logger.error(f"فشل نهائي لـ {url} - آخر خطأ: {last_error}")
    return None

# ================== جلب من Bybit ==================
def fetch_bybit_tickers(base_url: str) -> Optional[List[Dict[str, Any]]]:
    """
    يجيب كل Tickers من Bybit.
    base_url: https://api.bytick.com أو https://api.bybit.com
    """
    url = f"{base_url}/v5/market/tickers?category=linear"
    data = safe_get(url)
    if data is None:
        return None
    # Bybit بيرجع retCode 0 لو نجح
    if data.get("retCode") != 0:
        logger.error(f"Bybit retCode != 0: {data.get('retMsg')}")
        return None
    result = data.get("result", {})
    tickers = result.get("list", [])
    logger.info(f"Bybit {base_url} رجع {len(tickers)} Ticker")
    return tickers

def fetch_bybit_funding(base_url: str, symbol: str) -> Optional[float]:
    """
    يجيب آخر Funding Rate لعملة واحدة من Bybit.
    """
    url = f"{base_url}/v5/market/funding/history?category=linear&symbol={symbol}&limit=1"
    data = safe_get(url)
    if data is None or data.get("retCode") != 0:
        return None
    lst = data.get("result", {}).get("list", [])
    if not lst:
        return None
    try:
        return float(lst[0].get("fundingRate", 0))
    except (ValueError, TypeError):
        return None

def parse_bybit_tickers(tickers: List[Dict[str, Any]], source_name: str, base_url: str) -> List[UniverseCoin]:
    """
    يحول Tickers الخام لـ UniverseCoin مع فلتر Turnover و Spread.
    """
    coins: List[UniverseCoin] = []
    for t in tickers:
        try:
            symbol = t.get("symbol", "")
            # استبعاد عملات مش Perp أو في القائمة السوداء
            if not symbol.endswith("USDT"):
                continue
            if symbol in EXCLUDED_SYMBOLS:
                continue
            turnover = float(t.get("turnover24h", 0) or 0)
            if turnover < MIN_TURNOVER_USD:
                continue
            last_price = float(t.get("lastPrice", 0) or 0)
            bid = float(t.get("bid1Price", 0) or 0)
            ask = float(t.get("ask1Price", 0) or 0)
            if last_price <= 0 or bid <= 0 or ask <= 0:
                continue
            # حساب Spread
            mid = (bid + ask) / 2.0
            spread_pct = (ask - bid) / mid if mid > 0 else 1.0
            if spread_pct > MAX_SPREAD_PCT:
                logger.debug(f"استبعاد {symbol} - Spread {spread_pct:.4%} > حد {MAX_SPREAD_PCT:.4%}")
                continue
            # Funding - لو فشل، نحطه None ومش نوقف
            # عشان منعملش 80 طلب Funding ورا بعض، هنجيبه في مرحلة لاحقة للـ Watchlist بس
            # هنا نحطه None مبدئياً
            coins.append(UniverseCoin(
                symbol=symbol,
                turnover_24h=turnover,
                last_price=last_price,
                bid=bid,
                ask=ask,
                spread_pct=spread_pct,
                funding_rate=None,
                source=source_name,
            ))
        except (ValueError, TypeError, KeyError) as e:
            logger.warning(f"تخطي Ticker تالف {t.get('symbol')} - {e}")
            continue
    # ترتيب حسب Turnover من الأعلى للأقل
    coins.sort(key=lambda c: c.turnover_24h, reverse=True)
    return coins

# ================== جلب من OKX (بديل) ==================
def fetch_okx_tickers() -> Optional[List[Dict[str, Any]]]:
    url = "https://www.okx.com/api/v5/market/tickers?instType=SWAP"
    data = safe_get(url)
    if data is None:
        return None
    if data.get("code") != "0":
        logger.error(f"OKX code != 0: {data.get('msg')}")
        return None
    tickers = data.get("data", [])
    logger.info(f"OKX رجع {len(tickers)} Ticker")
    return tickers

def parse_okx_tickers(tickers: List[Dict[str, Any]]) -> List[UniverseCoin]:
    coins: List[UniverseCoin] = []
    for t in tickers:
        try:
            inst_id = t.get("instId", "")  # مثال: BTC-USDT-SWAP
            if not inst_id.endswith("-USDT-SWAP"):
                continue
            # تحويل الاسم لـ Bybit Style: BTCUSDT
            symbol = inst_id.replace("-", "").replace("SWAP", "")  # BTC-USDT-SWAP -> BTCUSDT
            if symbol in EXCLUDED_SYMBOLS:
                continue
            # OKX: volCcy24h هو حجم التداول بالعملة، و last هو السعر
            # Turnover تقريبي = volCcy24h * last
            vol_ccy = float(t.get("volCcy24h", 0) or 0)
            last_price = float(t.get("last", 0) or 0)
            turnover = vol_ccy * last_price
            if turnover < MIN_TURNOVER_USD:
                continue
            bid = float(t.get("bidPx", 0) or 0)
            ask = float(t.get("askPx", 0) or 0)
            if last_price <= 0 or bid <= 0 or ask <= 0:
                continue
            mid = (bid + ask) / 2.0
            spread_pct = (ask - bid) / mid if mid > 0 else 1.0
            if spread_pct > MAX_SPREAD_PCT:
                continue
            coins.append(UniverseCoin(
                symbol=symbol,
                turnover_24h=turnover,
                last_price=last_price,
                bid=bid,
                ask=ask,
                spread_pct=spread_pct,
                funding_rate=None,
                source="okx",
            ))
        except (ValueError, TypeError, KeyError) as e:
            logger.warning(f"تخطي OKX Ticker {t.get('instId')} - {e}")
            continue
    coins.sort(key=lambda c: c.turnover_24h, reverse=True)
    return coins

# ================== الدالة الرئيسية ==================
def build_universe() -> Dict[str, Any]:
    """
    تبني الكون: تجرب Bybit Bytick، ثم Bybit، ثم OKX.
    ترجع dict فيه coins + source + stats
    """
    coins: List[UniverseCoin] = []
    source_used = "none"
    total_scanned = 0

    # المحاولة 1: Bybit Bytick
    logger.info("جاري جلب الكون من Bybit Bytick...")
    tickers = fetch_bybit_tickers("https://api.bytick.com")
    if tickers is not None:
        total_scanned = len(tickers)
        coins = parse_bybit_tickers(tickers, "bybit-bytick", "https://api.bytick.com")
        source_used = "bybit-bytick"
        logger.info(f"نجح Bybit Bytick - {len(coins)} عملة عدت الفلتر من {total_scanned}")
    else:
        logger.warning("فشل Bybit Bytick - تجربة Bybit Main...")

    # المحاولة 2: Bybit Main
    if not coins:
        time.sleep(SLEEP_BETWEEN_REQUESTS)
        logger.info("جاري جلب الكون من Bybit Main...")
        tickers = fetch_bybit_tickers("https://api.bybit.com")
        if tickers is not None:
            total_scanned = len(tickers)
            coins = parse_bybit_tickers(tickers, "Bybit", "https://api.bybit.com")
            source_used = "Bybit"
            logger.info(f"نجح Bybit Main - {len(coins)} عملة عدت الفلتر")
        else:
            logger.warning("فشل Bybit Main - تجربة OKX...")

    # المحاولة 3: OKX
    if not coins:
        time.sleep(SLEEP_BETWEEN_REQUESTS)
        logger.info("جاري جلب الكون من OKX...")
        tickers = fetch_okx_tickers()
        if tickers is not None:
            total_scanned = len(tickers)
            coins = parse_okx_tickers(tickers)
            source_used = "okx"
            logger.info(f"نجح OKX - {len(coins)} عملة عدت الفلتر")
        else:
            logger.error("فشل كل المصادر - الكون فارغ")

    # إحصائيات
    result = {
        "source": source_used,
        "total_scanned": total_scanned,
        "passed": len(coins),
        "min_turnover": MIN_TURNOVER_USD,
        "max_spread_pct": MAX_SPREAD_PCT,
        "coins": [c.to_dict() for c in coins],
    }
    return result

def save_universe(result: Dict[str, Any], path: str = "public/universe.json"):
    """يحفظ النتيجة في ملف JSON"""
    import os
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    # نضيف وقت التحديث
    import datetime
    result["updated_at"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
    with open(path, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2, ensure_ascii=False)
    logger.info(f"تم حفظ الكون في {path} - {result['passed']} عملة")

if __name__ == "__main__":
    res = build_universe()
    print(f"Source: {res['source']} - Scanned: {res['total_scanned']} - Passed: {res['passed']}")
    for c in res["coins"][:10]:
        print(f"{c['symbol']} - Turnover ${c['turnover_24h']:,.0f} - Spread {c['spread_pct']:.4%} - Price {c['last_price']}")
    save_universe(res)
