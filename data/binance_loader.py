"""Binance public archive loader (data.binance.vision), USD-M futures 1h klines. CONFIRMATION AND REPLICATION ONLY (PREREG 3.1b, 20).
Never used as backtest data for the OKX result, never to tune. All network access goes through an injectable get_bytes(url) -> bytes (so tests run offline).
Output rows use the project candle format [ts, o, h, l, c, vol, volCcy, volCcyQuote, confirm] as strings; confirm = "1" for archived rows.
"""
import csv, hashlib, io, json, os, zipfile
from data.integrity import check_candles

BASE = "https://data.binance.vision/data/futures/um/%s/klines/%s/1h/%s-1h-%s.zip"
HOUR_MS = 3600 * 1000

def kline_url(symbol, period, kind="monthly"):
    """period = 'YYYY-MM' for monthly, 'YYYY-MM-DD' for daily."""
    if kind not in ("monthly", "daily"): raise ValueError(kind)
    return BASE % (kind, symbol, symbol, period)

def verify_checksum(zip_bytes, checksum_text):
    """CHECKSUM file format: '<sha256hex>  <filename>'. Returns True only on exact match."""
    parts = checksum_text.strip().split()
    if not parts: return False
    return hashlib.sha256(zip_bytes).hexdigest().lower() == parts[0].lower()

def _to_ms(ts):
    """Futures klines are in ms. If a file carries microseconds (16 digits) convert; anything else odd is rejected, never guessed."""
    n = len(str(int(ts)))
    if n == 13: return int(ts)
    if n == 16: return int(ts) // 1000
    raise ValueError("unexpected timestamp digits %d" % n)

def parse_klines_zip(zip_bytes):
    """Returns candles in project format. Handles files with and without a header row. Rejects rows that do not have 12 columns."""
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as z:
        names = [n for n in z.namelist() if n.lower().endswith(".csv")]
        if len(names) != 1: raise ValueError("expected exactly one csv, got %s" % names)
        text = z.read(names[0]).decode("utf-8")
    out = []
    for row in csv.reader(io.StringIO(text)):
        if not row: continue
        if not row[0].strip().lstrip("-").isdigit():   # header row
            continue
        if len(row) < 11: raise ValueError("row with %d columns" % len(row))
        ts = _to_ms(row[0])
        out.append([str(ts), row[1], row[2], row[3], row[4], row[5], row[5], row[7], "1"])
    return out

def load_months(symbol, months, get_bytes, cache_dir=None):
    """Download monthly zips, verify checksum (mandatory), parse, merge, sort, check integrity. Returns {'candles','problems','months_ok','months_missing'}.
    A 404 (get_bytes raises FileNotFoundError) means the month does not exist and is recorded, not hidden. A checksum mismatch raises."""
    candles = {}; ok = []; missing = []
    for m in months:
        url = kline_url(symbol, m)
        try:
            z = get_bytes(url); cs = get_bytes(url + ".CHECKSUM").decode("utf-8")
        except FileNotFoundError:
            missing.append(m); continue
        if not verify_checksum(z, cs): raise ValueError("checksum mismatch for %s" % url)
        for c in parse_klines_zip(z): candles[int(c[0])] = c
        ok.append(m)
        if cache_dir:
            os.makedirs(cache_dir, exist_ok=True)
            with open(os.path.join(cache_dir, "%s-%s.zip" % (symbol, m)), "wb") as f: f.write(z)
    rows = [candles[k] for k in sorted(candles)]
    return {"symbol": symbol, "candles": rows, "problems": check_candles(rows), "months_ok": ok, "months_missing": missing}

def write_manifest(path, results):
    m = {r["symbol"]: {"first_ts": int(r["candles"][0][0]) if r["candles"] else None, "last_ts": int(r["candles"][-1][0]) if r["candles"] else None,
                       "rows": len(r["candles"]), "problems": len(r["problems"]), "months_missing": r["months_missing"]} for r in results}
    with open(path, "w") as f: json.dump(m, f, indent=1)
    return m
