import json
import urllib.request
import urllib.error
import datetime


def get_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": "okx-turnover-probe"})
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, {"raw": e.read().decode()[:200]}
    except Exception as e:
        return -1, {"raw": repr(e)}


def iso(ms):
    try:
        return datetime.datetime.utcfromtimestamp(int(ms) / 1000).strftime("%Y-%m-%d %H:%M")
    except Exception:
        return str(ms)


def f(x):
    try:
        return float(x)
    except Exception:
        return float("nan")


print("TURNOVER PROBE AT " + datetime.datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC"))
print()

code, tk = get_json("https://www.okx.com/api/v5/market/tickers?instType=SWAP")
print("tickers HTTP:%s code:%s rows:%d" % (code, tk.get("code"), len(tk.get("data") or [])))

swaps = [t for t in (tk.get("data") or []) if t.get("instId", "").endswith("-USDT-SWAP")]
# rank by volCcy24h * last, biggest first
swaps.sort(key=lambda t: f(t.get("volCcy24h")) * f(t.get("last")), reverse=True)
print("USDT swaps returned: %d" % len(swaps))
print()

picked = ["BTC-USDT-SWAP", "ETH-USDT-SWAP"]
by_id = {t["instId"]: t for t in swaps}
# three smaller ones: take positions well down the turnover ranking
for pos in (25, 60, 100):
    if pos < len(swaps):
        cand = swaps[pos]["instId"]
        if cand not in picked:
            picked.append(cand)

print("picked: " + ", ".join(picked))
print()

for inst in picked:
    t = by_id.get(inst, {})
    ccode, ins = get_json("https://www.okx.com/api/v5/public/instruments?instType=SWAP&instId=" + inst)
    irow = (ins.get("data") or [{}])[0]
    print("========== " + inst)
    print("instrument HTTP:%s ctVal:%s ctValCcy:%s ctMult:%s lotSz:%s tickSz:%s" % (
        ccode, irow.get("ctVal"), irow.get("ctValCcy"), irow.get("ctMult"), irow.get("lotSz"), irow.get("tickSz")))
    print("ticker last:%s vol24h:%s volCcy24h:%s" % (t.get("last"), t.get("vol24h"), t.get("volCcy24h")))

    last = f(t.get("last"))
    vol24h = f(t.get("vol24h"))
    volCcy24h = f(t.get("volCcy24h"))
    ctVal = f(irow.get("ctVal"))

    ccode2, cd = get_json("https://www.okx.com/api/v5/market/candles?instId=%s&bar=1H&limit=30" % inst)
    rows = cd.get("data") or []
    print("candles HTTP:%s rows:%d" % (ccode2, len(rows)))
    if rows:
        print("newest candle ts:%s confirm:%s  oldest ts:%s" % (iso(rows[0][0]), rows[0][8] if len(rows[0]) > 8 else "?", iso(rows[-1][0])))

    # rows are newest-first. Split complete (confirm=1) vs the in-progress one.
    complete = [r for r in rows if len(r) > 8 and r[8] == "1"]
    partial = [r for r in rows if len(r) > 8 and r[8] != "1"]

    def totals(rs):
        return (
            sum(f(r[5]) for r in rs),  # vol: contracts
            sum(f(r[6]) for r in rs),  # volCcy: base
            sum(f(r[7]) for r in rs),  # volCcyQuote: quote (USDT)
        )

    v24, vc24, vq24 = totals(complete[:24])
    v25, vc25, vq25 = totals(complete[:24] + partial)

    print()
    print("sum over last 24 COMPLETE hourly candles:")
    print("  contracts:%s  volCcy(base):%s  volCcyQuote(USDT):%s" % (v24, vc24, vq24))
    print("sum over last 24 complete + current partial candle:")
    print("  contracts:%s  volCcy(base):%s  volCcyQuote(USDT):%s" % (v25, vc25, vq25))
    print()
    print("candidate formulas vs ticker:")
    print("  A volCcy24h * last          = %.2f   (ticker volCcy24h=%.4f)" % (volCcy24h * last, volCcy24h))
    print("  B vol24h * ctVal * last     = %.2f   (ticker vol24h=%.4f, ctVal=%s)" % (vol24h * ctVal * last, vol24h, ctVal))
    print("  C sum(volCcyQuote) 24h      = %.2f" % vq24)
    print("  D sum(volCcy) * last 24h    = %.2f" % (vc24 * last))
    print("  E sum(vol) * ctVal * last   = %.2f" % (v24 * ctVal * last))
    print("  C' sum(volCcyQuote) 24h+partial = %.2f" % vq25)
    print("  D' sum(volCcy)*last 24h+partial = %.2f" % (vc25 * last))
    print("  E' sum(vol)*ctVal*last 24h+partial = %.2f" % (v25 * ctVal * last))
    print()

    def ratio(a, b):
        try:
            return "%.4f" % (a / b)
        except Exception:
            return "n/a"

    print("ratios (candidate / A):  B/A=%s  C/A=%s  D/A=%s  E/A=%s  C'/A=%s  D'/A=%s  E'/A=%s" % (
        ratio(vol24h * ctVal * last, volCcy24h * last), ratio(vq24, volCcy24h * last),
        ratio(vc24 * last, volCcy24h * last), ratio(v24 * ctVal * last, volCcy24h * last),
        ratio(vq25, volCcy24h * last), ratio(vc25 * last, volCcy24h * last),
        ratio(v25 * ctVal * last, volCcy24h * last)))
    print()
