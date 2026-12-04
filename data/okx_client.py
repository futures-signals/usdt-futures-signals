import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request

BASE_URL = "https://www.okx.com"
BAR_INTERVAL_MS = {"1H": 3600 * 1000, "15m": 15 * 60 * 1000}
SETTLEMENT_HOURS_UTC = (0, 8, 16)

def _get(path, params=None):
    query = ""
    if params:
        clean = {k: v for k, v in params.items() if v is not None}
        query = "?" + urllib.parse.urlencode(clean)
    url = BASE_URL + path + query
    req = urllib.request.Request(url, headers={"User-Agent": "okx-client/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code == 429:
            time.sleep(5)
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.loads(resp.read().decode("utf-8"))
        raise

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
    for row in raw:
        ts = int(row[0])
        if ts not in seen:
            seen[ts] = row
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
    started = time.monotonic()
    raw = []
    after = end_ts
    complete = True
    while True:
        if time.monotonic() - started > deadline_seconds:
            complete = False
            break
        resp = fetcher(
            "/api/v5/market/history-candles",
            {"instId": inst_id, "bar": bar, "after": str(after), "limit": "100"},
        )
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

def funding_cost(side, entry_ts, exit_ts, rate_per_8h):
    if entry_ts is None or exit_ts is None:
        raise ValueError("entry_ts and exit_ts are required")
    entry_ts = int(entry_ts)
    exit_ts = int(exit_ts)
    if exit_ts < entry_ts:
        raise ValueError("exit_ts must be >= entry_ts")
    s = str(side).strip().lower()
    if s not in ("long", "short"):
        raise ValueError("side must be 'long' or 'short'")
    day_ms = 24 * 3600 * 1000
    first_day = (entry_ts // day_ms) * day_ms
    last_day = (exit_ts // day_ms) * day_ms
    count = 0
    day = first_day
    while day <= last_day:
        for h in SETTLEMENT_HOURS_UTC:
            t = day + h * 3600 * 1000
            if entry_ts < t <= exit_ts:
                count += 1
        day += day_ms
    signed = count * float(rate_per_8h)
    if s == "short":
        signed = -signed
    return signed
