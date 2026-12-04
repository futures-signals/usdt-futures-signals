import json
import urllib.request
import urllib.error
import datetime
from collections import Counter


def get_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": "okx-probe4"})
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode())
        except Exception:
            return e.code, {"raw": "unparseable"}
    except Exception as e:
        return -1, {"raw": repr(e)}


def iso(ms):
    try:
        return datetime.datetime.utcfromtimestamp(int(ms) / 1000).strftime("%Y-%m-%d %H:%M UTC")
    except Exception:
        return str(ms)


print("PROBE 4 (delisted state check) AT " + datetime.datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC"))
print()

c, d = get_json("https://www.okx.com/api/v5/public/instruments?instType=SWAP&state=delisted")
rows = d.get("data") or []
print("state=delisted: HTTP:%s code:%s rows:%d" % (c, d.get("code"), len(rows)))
print("state field distribution: " + str(Counter(r.get("state") for r in rows)))
print("sample instIds: " + ", ".join(r.get("instId", "") for r in rows[:8]))
print()

for inst in ("BTC-USD-SWAP", "ETH-USD-SWAP", "SOL-USD-SWAP"):
    c1, d1 = get_json("https://www.okx.com/api/v5/public/instruments?instType=SWAP&instId=" + inst)
    r1 = (d1.get("data") or [{}])[0] if d1.get("data") else {}
    print("%-14s state:%s ctVal:%s ctValCcy:%s listTime:%s expTime:%s" % (
        inst, r1.get("state"), r1.get("ctVal"), r1.get("ctValCcy"),
        iso(r1.get("listTime")) if r1.get("listTime") else "-",
        iso(r1.get("expTime")) if r1.get("expTime") else "-"))
    c2, d2 = get_json("https://www.okx.com/api/v5/market/history-candles?instId=%s&bar=1H&after=%d&limit=3" % (inst, 1796000000000))
    data = d2.get("data") or []
    if data:
        print("   history-candles: HTTP:%s code:%s rows:%d newest:%s oldest:%s" % (
            c2, d2.get("code"), len(data), iso(data[0][0]), iso(data[-1][0])))
    else:
        print("   history-candles: HTTP:%s code:%s msg:%s rows:0" % (c2, d2.get("code"), d2.get("msg")))
    c3, d3 = get_json("https://www.okx.com/api/v5/market/candles?instId=%s&bar=1H&limit=3" % inst)
    print("   candles recent: HTTP:%s code:%s msg:%s rows:%d" % (
        c3, d3.get("code"), d3.get("msg"), len(d3.get("data") or [])))
    print()

# is the state filter actually applied? compare against a live-only query
c4, d4 = get_json("https://www.okx.com/api/v5/public/instruments?instType=SWAP&state=live")
rows4 = d4.get("data") or []
print("state=live: HTTP:%s rows:%d  state distribution:%s" % (c4, len(rows4), Counter(r.get("state") for r in rows4)))
print("live list contains BTC-USD-SWAP: %s" % any(r.get("instId") == "BTC-USD-SWAP" for r in rows4))
print("delisted list contains BTC-USD-SWAP: %s" % any(r.get("instId") == "BTC-USD-SWAP" for r in rows))
