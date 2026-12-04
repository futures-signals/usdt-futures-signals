import datetime
import os
import sys
from collections import Counter

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import data.okx_client as oc

H = 3600 * 1000


def iso(ms):
    return datetime.datetime.utcfromtimestamp(int(ms) / 1000).strftime("%Y-%m-%d %H:%M UTC")


now_ms = int(datetime.datetime.utcnow().timestamp() * 1000)
end_ts = (now_ms // H) * H          # start of the hour in progress, excluded by the client
start_ts = end_ts - 300 * H

print("LIVE OKX CLIENT CHECK AT " + iso(now_ms))
print("window: %s -> %s  (%d bars requested)" % (iso(start_ts), iso(end_ts), 300))
print()

res = oc.candles_history("BTC-USDT-SWAP", "1H", start_ts, end_ts, data_dir="/tmp/okxprobe")
candles = res["candles"]
ts = [int(c[0]) for c in candles]

print("skipped (from manifest): %s" % res["skipped"])
print("complete: %s" % res["complete"])
print("candles returned: %d  (expected 300: %s)" % (len(candles), len(candles) == 300))
print("duplicate timestamps: %d" % (len(ts) - len(set(ts))))
print("strictly increasing: %s" % all(ts[i] < ts[i + 1] for i in range(len(ts) - 1)))
print("step distribution ms: %s" % dict(Counter(ts[i + 1] - ts[i] for i in range(len(ts) - 1))))
print("gaps reported by client: %d" % len(res["gaps"]))
if res["gaps"]:
    print("  first gap: %s" % res["gaps"][0])
print("candle field counts: %s" % dict(Counter(len(c) for c in candles)))
print("first candle ts: %s" % iso(ts[0]))
print("last candle ts:  %s" % iso(ts[-1]))
print("last candle is the last completed hour: %s" % (ts[-1] == end_ts - H))
print("first row: %s" % candles[0])
print("last row:  %s" % candles[-1])
print("saved file: %s (exists: %s)" % (res["file"], os.path.exists(res["file"])))
print("manifest exists: %s" % os.path.exists("/tmp/okxprobe/manifest.json"))
print()

# second call must be served from the manifest without hitting the network
res2 = oc.candles_history("BTC-USDT-SWAP", "1H", start_ts, end_ts, data_dir="/tmp/okxprobe")
print("second call skipped: %s  candles: %d" % (res2["skipped"], len(res2["candles"])))
print()

# what a caller would need for the turnover formula: quote volume is field 7
sample = candles[-1]
print("last candle fields -> ts:%s open:%s high:%s low:%s close:%s vol(contracts):%s volCcy(base):%s volCcyQuote(USDT):%s confirm:%s" % tuple(sample[:9]))
sum_quote_24h = sum(float(c[7]) for c in candles[-24:])
print("sum of volCcyQuote over the last 24 candles: %.2f USDT" % sum_quote_24h)
