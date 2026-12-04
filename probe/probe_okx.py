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
        print("first: " + json.dumps(first)[:220])
        print("last: " + json.dumps(last)[:220])
        if isinstance(first, list) and first and str(first[0]).isdigit():
            print("first_ts: %s   last_ts: %s" % (iso(first[0]), iso(last[0])))
        elif isinstance(first, dict) and first.get("fundingTime"):
            print("first_ts: %s   last_ts: %s" % (iso(first["fundingTime"]), iso(last.get("fundingTime"))))
    print()


print("PROBE RUN AT " + datetime.datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC"))
print()

show("OKX funding rate current BTC-USDT-SWAP",
     "https://www.okx.com/api/v5/public/funding-rate?instId=BTC-USDT-SWAP")

show("OKX funding rate history limit=100 (newest page)",
     "https://www.okx.com/api/v5/public/funding-rate-history?instId=BTC-USDT-SWAP&limit=100")

for y in (2025, 2024, 2023, 2022, 2021, 2020):
    anchor = int(datetime.datetime(y, 1, 1).timestamp() * 1000)
    show("OKX funding history older than %d-01-01" % y,
         "https://www.okx.com/api/v5/public/funding-rate-history?instId=BTC-USDT-SWAP&limit=100&after=%d" % anchor)

for bar in ("1H", "15m"):
    show("OKX recent candles %s limit=300" % bar,
         "https://www.okx.com/api/v5/market/candles?instId=BTC-USDT-SWAP&bar=%s&limit=300" % bar)
    for y in (2025, 2024, 2023, 2022, 2021, 2020, 2019):
        anchor = int(datetime.datetime(y, 1, 1).timestamp() * 1000)
        show("OKX history candles %s older than %d-01-01" % (bar, y),
             "https://www.okx.com/api/v5/market/history-candles?instId=BTC-USDT-SWAP&bar=%s&after=%d&limit=3" % (bar, anchor))
