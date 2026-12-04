"""Append one orderbook snapshot row per coin to a CSV. Public OKX data only."""
import csv, json, math, os, sys, time, urllib.request

COINS = ["BTC-USDT-SWAP", "ETH-USDT-SWAP", "SOL-USDT-SWAP", "BNB-USDT-SWAP", "SUI-USDT-SWAP",
         "WLD-USDT-SWAP", "LINK-USDT-SWAP", "ADA-USDT-SWAP", "LTC-USDT-SWAP", "DOT-USDT-SWAP"]
BASE = "https://www.okx.com"
FIELDS = ["ts_utc", "server_ts_ms", "inst", "mid", "half_spread_bp", "buy1000_bp", "sell1000_bp",
          "buy1000_levels", "sell1000_levels", "vol1h_pct", "ctVal", "tickSz"]

def get(path):
    req = urllib.request.Request(BASE + path, headers={"User-Agent": "Mozilla/5.0"})
    d = json.load(urllib.request.urlopen(req, timeout=20))
    if str(d.get("code")) != "0":
        raise RuntimeError("OKX %s %s" % (d.get("code"), d.get("msg")))
    return d["data"]

def walk(levels, ctval, notional):
    filled = base = 0.0
    n = 0
    for px, sz in levels:
        take = min(px * sz * ctval, notional - filled)
        if take <= 0:
            break
        base += take / px
        filled += take
        n += 1
        if filled >= notional - 1e-9:
            break
    return (filled / base if base else None), n, filled

def main(out):
    rows = []
    for inst in COINS:
        try:
            ins = get("/api/v5/public/instruments?instType=SWAP&instId=" + inst)[0]
            ct = float(ins["ctVal"])
            bk = get("/api/v5/market/books?instId=%s&sz=5" % inst)[0]
            asks = [(float(a[0]), float(a[1])) for a in bk["asks"]]
            bids = [(float(b[0]), float(b[1])) for b in bk["bids"]]
            mid = (asks[0][0] + bids[0][0]) / 2
            half = (asks[0][0] - bids[0][0]) / 2 / mid * 1e4
            ba, bl, bf = walk(asks, ct, 1000)
            sa, sl, sf = walk(bids, ct, 1000)
            buy = (ba - mid) / mid * 1e4 if bf >= 999.99 else ""
            sell = (mid - sa) / mid * 1e4 if sf >= 999.99 else ""
            cs = get("/api/v5/market/candles?instId=%s&bar=1m&limit=61" % inst)
            closes = [float(r[4]) for r in reversed(cs)]
            rets = [math.log(b / a) for a, b in zip(closes, closes[1:])]
            vol = ""
            if len(rets) >= 30:
                m = sum(rets) / len(rets)
                sd = math.sqrt(sum((x - m) ** 2 for x in rets) / (len(rets) - 1))
                vol = sd * math.sqrt(len(rets)) * 100
            rows.append({"ts_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(int(bk["ts"]) / 1000)),
                         "server_ts_ms": bk["ts"], "inst": inst, "mid": "%.8g" % mid,
                         "half_spread_bp": "%.4f" % half,
                         "buy1000_bp": ("%.4f" % buy) if buy != "" else "",
                         "sell1000_bp": ("%.4f" % sell) if sell != "" else "",
                         "buy1000_levels": bl, "sell1000_levels": sl,
                         "vol1h_pct": ("%.4f" % vol) if vol != "" else "",
                         "ctVal": ins["ctVal"], "tickSz": ins["tickSz"]})
        except Exception as e:
            print("skip", inst, e, file=sys.stderr)
    new = not os.path.exists(out)
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    with open(out, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        if new:
            w.writeheader()
        w.writerows(rows)
    print("wrote %d rows to %s" % (len(rows), out))
    return 0 if rows else 1

if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
