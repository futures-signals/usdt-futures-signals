import json
import urllib.request
import urllib.error
import datetime


def get_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": "okx-probe3"})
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


print("PROBE 3 (funding schedule + delisted history) AT " + datetime.datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC"))
print()

print("---------- (b) funding settlement schedule")
print()
code, tk = get_json("https://www.okx.com/api/v5/market/tickers?instType=SWAP")
swaps = [t for t in (tk.get("data") or []) if t.get("instId", "").endswith("-USDT-SWAP")]
by_id = {t["instId"]: t for t in swaps}

sample = ["BTC-USDT-SWAP", "ETH-USDT-SWAP", "SOL-USDT-SWAP", "XRP-USDT-SWAP", "DOGE-USDT-SWAP",
          "UNI-USDT-SWAP", "AKE-USDT-SWAP", "GRAM-USDT-SWAP"]
for inst in sample:
    c, d = get_json("https://www.okx.com/api/v5/public/funding-rate?instId=" + inst)
    row = (d.get("data") or [{}])[0]
    nft = row.get("nextFundingTime")
    ft = row.get("fundingTime")
    hour = ""
    if nft:
        hour = datetime.datetime.utcfromtimestamp(int(nft) / 1000).strftime("%H:%M")
    print("%-18s HTTP:%s code:%s rate:%s fundingTime:%s nextFundingTime:%s (%s)" % (
        inst, c, d.get("code"), row.get("fundingRate"), iso(ft) if ft else "-", iso(nft) if nft else "-", hour))
print()

print("---------- (c) delisted instruments")
print()
c, d = get_json("https://www.okx.com/api/v5/public/instruments?instType=SWAP&state=delisted")
rows = d.get("data") or []
print("instruments state=delisted: HTTP:%s code:%s msg:%s rows:%d" % (c, d.get("code"), d.get("msg"), len(rows)))
for r in rows[:5]:
    print("   delisted instId: %s" % r.get("instId"))
print()

for inst in ("LUNA-USDT-SWAP", "FTT-USDT-SWAP", "SRM-USDT-SWAP"):
    c1, d1 = get_json("https://www.okx.com/api/v5/public/instruments?instType=SWAP&instId=" + inst)
    r1 = (d1.get("data") or [{}])[0] if d1.get("data") else {}
    print("%-18s instruments: HTTP:%s code:%s msg:%s state:%s ctVal:%s" % (
        inst, c1, d1.get("code"), d1.get("msg"), r1.get("state"), r1.get("ctVal")))
    for label, ts in (("2022-05-01", 1651363200000), ("2022-11-01", 1667260800000)):
        c2, d2 = get_json("https://www.okx.com/api/v5/market/history-candles?instId=%s&bar=1H&after=%d&limit=3" % (inst, ts))
        data = d2.get("data") or []
        first_ts = iso(data[0][0]) if data and isinstance(data[0], list) else "-"
        print("   history-candles after %s: HTTP:%s code:%s msg:%s rows:%d first_ts:%s" % (
            label, c2, d2.get("code"), d2.get("msg"), len(data), first_ts))
    c3, d3 = get_json("https://www.okx.com/api/v5/market/candles?instId=%s&bar=1H&limit=3" % inst)
    print("   candles (recent): HTTP:%s code:%s msg:%s rows:%d" % (
        c3, d3.get("code"), d3.get("msg"), len(d3.get("data") or [])))
    print()

# if any delisted instrument was returned above, probe its history directly
for r in rows[:3]:
    inst = r.get("instId")
    c4, d4 = get_json("https://www.okx.com/api/v5/market/history-candles?instId=%s&bar=1H&after=%d&limit=3" % (inst, 1790000000000))
    data = d4.get("data") or []
    print("listed-as-delisted %-18s history-candles: HTTP:%s code:%s msg:%s rows:%d" % (
        inst, c4, d4.get("code"), d4.get("msg"), len(data)))
