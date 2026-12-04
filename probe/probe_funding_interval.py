import datetime
import json
import statistics
import urllib.error
import urllib.request


def get_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": "okx-funding-probe"})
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
    return datetime.datetime.utcfromtimestamp(int(ms) / 1000).strftime("%Y-%m-%d %H:%M")


print("FUNDING INTERVAL PROBE AT " + datetime.datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC"))
print()

for inst in ("BTC-USDT-SWAP", "ETH-USDT-SWAP", "AKE-USDT-SWAP", "GRAM-USDT-SWAP"):
    c, d = get_json("https://www.okx.com/api/v5/public/funding-rate-history?instId=%s&limit=20" % inst)
    rows = d.get("data") or []
    print("========== " + inst + "  HTTP:%s code:%s rows:%d" % (c, d.get("code"), len(rows)))
    if not rows:
        print()
        continue
    times = [int(r["fundingTime"]) for r in rows]
    rates = [float(r["fundingRate"]) for r in rows]
    print("row timestamps (newest first) and fundingRate:")
    for r in rows[:10]:
        print("   %s  rate=%s" % (iso(r["fundingTime"]), r["fundingRate"]))
    diffs = [(times[i] - times[i + 1]) / 3600000.0 for i in range(len(times) - 1)]
    hours = sorted(set(diffs))
    print("interval between consecutive rows (hours): %s" % hours)
    abs_rates = [abs(x) for x in rates]
    print("mean |rate| over %d rows: %.8f" % (len(rates), sum(abs_rates) / len(abs_rates)))
    print("median |rate|: %.8f   max |rate|: %.8f" % (statistics.median(abs_rates), max(abs_rates)))
    if hours:
        per_day = 24.0 / hours[0]
        print("implied settlements per day: %.1f   annualized at mean |rate|: %.2f%%" % (
            per_day, (sum(abs_rates) / len(abs_rates)) * per_day * 365 * 100))
    print()

# the same comparison for the current funding rate endpoint
print("---------- current funding-rate rows")
for inst in ("BTC-USDT-SWAP", "AKE-USDT-SWAP", "GRAM-USDT-SWAP"):
    c, d = get_json("https://www.okx.com/api/v5/public/funding-rate?instId=" + inst)
    row = (d.get("data") or [{}])[0]
    print("%-16s rate:%s fundingTime:%s nextFundingTime:%s" % (
        inst, row.get("fundingRate"),
        iso(row["fundingTime"]) if row.get("fundingTime") else "-",
        iso(row["nextFundingTime"]) if row.get("nextFundingTime") else "-"))
