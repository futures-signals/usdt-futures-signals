import json
import urllib.request
import urllib.error
import datetime


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "okx-probe"})
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            return r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()
    except Exception as e:
        return -1, repr(e)


def iso(ms):
    try:
        return datetime.datetime.utcfromtimestamp(int(ms) / 1000).strftime("%Y-%m-%d %H:%M UTC")
    except Exception:
        return str(ms)


def show(label, url):
    code, body = get(url)
    print("=== " + label)
    print("URL: " + url)
    print("HTTP:%s SIZE:%s" % (code, len(body)))
    try:
        d = json.loads(body)
    except Exception:
        print("BODY: " + body[:200])
        print()
        return
    print("okx_code: %s msg: %s" % (d.get("code"), d.get("msg")))
    data = d.get("data") or []
    print("rows: %d" % len(data))
    if data:
        first, last = data[0], data[-1]
        if isinstance(first, dict) and first.get("fundingTime"):
            print("newest_row_ts: %s   oldest_row_ts: %s" % (iso(first["fundingTime"]), iso(last.get("fundingTime"))))
            print("sample: " + json.dumps(first)[:180])
        else:
            print("first: " + json.dumps(first)[:180])
            print("last: " + json.dumps(last)[:180])
    print()


print("PROBE 2 RUN AT " + datetime.datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC"))
print()

BASE = "https://www.okx.com/api/v5/public/funding-rate-history?instId=BTC-USDT-SWAP&limit=100"

# page back from the oldest row of the first page (2026-11-01 08:00 UTC)
show("after=oldest of page1 (2026-11-01 08:00)", BASE + "&after=1793520000000")

# how far back does funding history actually go?
for label, ts in (
    ("2026-10-01", 1790812800000),
    ("2026-09-01", 1788220800000),
    ("2026-07-01", 1782864000000),
    ("2026-01-01", 1767225600000),
    ("2025-06-01", 1748736000000),
):
    show("after=%s" % label, BASE + "&after=%d" % ts)

# other pagination direction
show("before=2026-11-15 00:00", BASE + "&before=1763164800000")

# sanity: a different instrument to see whether the window is per-instrument
show("ETH-USDT-SWAP after=2026-01-01",
     "https://www.okx.com/api/v5/public/funding-rate-history?instId=ETH-USDT-SWAP&limit=100&after=1767225600000")
