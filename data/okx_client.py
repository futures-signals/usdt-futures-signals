import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request

BASE_URL = "https://www.okx.com"
BAR_INTERVAL_MS = {"1H": 3600 * 1000, "15m": 15 * 60 * 1000}

class OKXError(RuntimeError):
    def __init__(self, code, msg):
        super().__init__("OKX error code=%s msg=%s" % (code, msg)); self.code = str(code); self.msg = msg

# OKX business codes treated as temporary (retry). [GUESS: taken from memory of OKX docs, not verified live; any other nonzero code raises at once.]
RETRY_CODES = {"50001", "50004", "50011", "50013"}

def _get(path, params=None, opener=None, sleep=None, max_tries=5, base_delay=1.0):
    """GET with retry and exponential backoff on HTTP 429, HTTP 5xx, timeouts and connection errors (not on other 4xx).
    A nonzero OKX `code` in the JSON raises OKXError (retried only for RETRY_CODES). opener and sleep are injectable for tests."""
    query = ""
    if params:
        clean = {k: v for k, v in params.items() if v is not None}
        query = "?" + urllib.parse.urlencode(clean)
    url = BASE_URL + path + query
    req = urllib.request.Request(url, headers={"User-Agent": "okx-client/1.0"})
    opener = opener or (lambda r: urllib.request.urlopen(r, timeout=30))
    sleep = sleep or time.sleep
    last = None
    for attempt in range(max_tries):
        delay = min(30.0, base_delay * (2 ** attempt))
        try:
            with opener(req) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code == 429 or e.code >= 500:
                ra = None
                try: ra = float(e.headers.get("Retry-After")) if e.headers and e.headers.get("Retry-After") else None
                except (ValueError, TypeError): ra = None
                last = e; sleep(min(60.0, ra) if ra is not None else delay); continue
            raise
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
            last = e; sleep(delay); continue
        if isinstance(data, dict) and str(data.get("code", "0")) != "0":
            err = OKXError(data.get("code"), data.get("msg"))
            if err.code in RETRY_CODES:
                last = err; sleep(delay); continue
            raise err
        return data
    raise last

def to_okx_symbol(symbol):
    s = symbol.strip().upper()
    if s.endswith("-SWAP"):
        return s
    if s.endswith("USDT"):
        base = s[:-4]
        return base + "-USDT-SWAP"
    raise ValueError("Unsupported symbol: " + symbol)

def from_okx_symbol(inst_id):
    s = inst_id.strip().upper()
    if s.endswith("-USDT-SWAP"):
        return s[:-len("-USDT-SWAP")] + "USDT"
    raise ValueError("Unsupported instId: " + inst_id)

def get_instruments(inst_type="SWAP"):
    data = _get("/api/v5/public/instruments", {"instType": inst_type})
    return data.get("data", [])

def get_tickers(inst_type="SWAP"):
    data = _get("/api/v5/market/tickers", {"instType": inst_type})
    return data.get("data", [])

def normalize_candles(raw, interval_ms):
    seen = {}
    def _conf(r):
        return len(r) < 9 or str(r[8]) == "1"
    for row in raw:
        ts = int(row[0])
        if ts not in seen or (_conf(row) and not _conf(seen[ts])):
            seen[ts] = row   # first row wins, unless a later duplicate is confirmed and the kept one is not
    candles = [seen[ts] for ts in sorted(seen)]
    gaps = []
    for i in range(1, len(candles)):
        prev_ts = int(candles[i - 1][0])
        cur_ts = int(candles[i][0])
        diff = cur_ts - prev_ts
        if diff != interval_ms:
            gaps.append(
                {
                    "from_ts": prev_ts,
                    "to_ts": cur_ts,
                    "diff_ms": diff,
                    "expected_ms": interval_ms,
                    "missing_bars": int(round(diff / interval_ms)) - 1
                    if diff > interval_ms and diff % interval_ms == 0
                    else None,
                }
            )
    return candles, gaps

def _manifest_path(data_dir):
    return os.path.join(data_dir, "manifest.json")

def _load_manifest(data_dir):
    path = _manifest_path(data_dir)
    if not os.path.exists(path):
        return {}
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)

def _save_manifest(data_dir, manifest):
    os.makedirs(data_dir, exist_ok=True)
    path = _manifest_path(data_dir)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, sort_keys=True)

def _save_candles_file(data_dir, inst_id, bar, start_ts, end_ts, candles, gaps, complete):
    os.makedirs(data_dir, exist_ok=True)
    filename = "%s_%s_%d_%d.json" % (inst_id, bar, start_ts, end_ts)
    filepath = os.path.join(data_dir, filename)
    payload = {
        "instId": inst_id,
        "bar": bar,
        "start_ts": start_ts,
        "end_ts": end_ts,
        "count": len(candles),
        "first_ts": int(candles[0][0]) if candles else None,
        "last_ts": int(candles[-1][0]) if candles else None,
        "complete": complete,
        "gaps": gaps,
        "candles": candles,
    }
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(payload, f)
    return filepath

def candles_history(
    inst_id,
    bar,
    start_ts,
    end_ts,
    data_dir="data/okx",
    deadline_seconds=13 * 60,
    get_fn=None,
    sleep_fn=None,
    pacing_seconds=0.15,
):
    if bar not in BAR_INTERVAL_MS:
        raise ValueError("Unsupported bar: " + str(bar))
    if start_ts >= end_ts:
        raise ValueError("start_ts must be < end_ts")
    interval_ms = BAR_INTERVAL_MS[bar]
    manifest = _load_manifest(data_dir)
    key = "%s|%s|%d|%d" % (inst_id, bar, start_ts, end_ts)
    entry = manifest.get(key)
    if entry and entry.get("complete") and os.path.exists(entry.get("file", "")):
        with open(entry["file"], "r", encoding="utf-8") as f:
            existing = json.load(f)
        return {
            "instId": inst_id,
            "bar": bar,
            "candles": existing["candles"],
            "gaps": existing["gaps"],
            "file": entry["file"],
            "skipped": True,
            "complete": True,
        }
    fetcher = get_fn or _get
    sleep_fn = sleep_fn or time.sleep
    started = time.monotonic()
    raw = []
    after = end_ts
    complete = True
    resumed_done = False
    # Resume an unfinished fetch with the same key: keep what was saved and continue from its oldest candle.
    if entry and not entry.get("complete") and os.path.exists(entry.get("file", "")):
        with open(entry["file"], "r", encoding="utf-8") as f:
            part = json.load(f)
        if part.get("candles"):
            raw = list(part["candles"])
            after = min(int(r[0]) for r in raw)
            resumed_done = after <= start_ts
    first_page = True
    while not resumed_done:
        if not first_page and pacing_seconds:
            sleep_fn(pacing_seconds)   # OKX history-candles: about 20 requests per 2 s per IP; 0.15 s keeps under it [GUESS on the exact limit, taken from the audit]
        first_page = False
        if time.monotonic() - started > deadline_seconds:
            complete = False
            break
        resp = fetcher(
            "/api/v5/market/history-candles",
            {"instId": inst_id, "bar": bar, "after": str(after), "limit": "100"},
        )
        if isinstance(resp, dict) and str(resp.get("code", "0")) != "0":
            raise RuntimeError("OKX error code=%s msg=%s" % (resp.get("code"), resp.get("msg")))
        page = resp.get("data", []) if isinstance(resp, dict) else resp
        if not page:
            break
        raw.extend(page)
        min_ts = min(int(r[0]) for r in page)
        if min_ts <= start_ts:
            break
        if min_ts >= after:
            break
        after = min_ts
    candles, gaps = normalize_candles(raw, interval_ms)
    candles = [c for c in candles if start_ts <= int(c[0]) < end_ts]
    candles, gaps = normalize_candles(candles, interval_ms)
    filepath = _save_candles_file(
        data_dir, inst_id, bar, start_ts, end_ts, candles, gaps, complete
    )
    manifest[key] = {
        "file": filepath,
        "count": len(candles),
        "first_ts": int(candles[0][0]) if candles else None,
        "last_ts": int(candles[-1][0]) if candles else None,
        "complete": complete,
        "gaps": len(gaps),
    }
    _save_manifest(data_dir, manifest)
    return {
        "instId": inst_id,
        "bar": bar,
        "candles": candles,
        "gaps": gaps,
        "file": filepath,
        "skipped": False,
        "complete": complete,
    }
