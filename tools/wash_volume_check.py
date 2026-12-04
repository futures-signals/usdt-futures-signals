"""DESCRIPTIVE ONLY. Looks for volume that does not behave like real trading, per coin, on 1H candles. No strategy, no trades, no P&L, no exclusion decision.
Signals (all are INDICATORS, none is proof of wash trading; thresholds below are display aids, not rules):
 1. turnover_ratio: OKX daily quote turnover / Binance daily quote turnover on the same UTC days (median, p10, p90). Binance is used as CONFIRMATION ONLY (PREREG 3.1b).
 2. vol_corr: Pearson correlation of log hourly quote volume, OKX vs Binance. Real volume is driven by the same news and sessions on both venues.
 3. vol_absret_rho: Spearman correlation of hourly quote volume with |hourly return|, per venue. Real volume rises with price movement; artificial volume tends not to.
 4. Cross-coin context: each coin's percentile rank for 1 and 3 among the coins checked.
Usage: python -m tools.wash_volume_check --okx OKX.json --binance BIN.json --out wash_volume_check.md   (both {symbol: candles} in project format)
"""
import argparse, json, math

H = 3600 * 1000; D = 24 * H

def pearson(x, y):
    n = len(x)
    if n < 3: return None
    mx = sum(x) / n; my = sum(y) / n
    sx = math.sqrt(sum((a - mx) ** 2 for a in x)); sy = math.sqrt(sum((b - my) ** 2 for b in y))
    if sx == 0 or sy == 0: return None
    return sum((a - mx) * (b - my) for a, b in zip(x, y)) / (sx * sy)

def ranks(v):
    idx = sorted(range(len(v)), key=lambda i: v[i]); r = [0.0] * len(v); i = 0
    while i < len(idx):
        j = i
        while j + 1 < len(idx) and v[idx[j + 1]] == v[idx[i]]: j += 1
        for k in range(i, j + 1): r[idx[k]] = (i + j) / 2.0 + 1
        i = j + 1
    return r

def spearman(x, y): return pearson(ranks(x), ranks(y))

def pct(xs, p):
    if not xs: return None
    s = sorted(xs); k = (len(s) - 1) * p / 100.0; lo = int(math.floor(k)); hi = int(math.ceil(k))
    return s[lo] + (s[hi] - s[lo]) * (k - lo)

def as_map(candles):
    return {int(c[0]): (float(c[1]), float(c[4]), float(c[7])) for c in candles if c[8] in ("1", 1)}

def vol_absret_rho(m):
    xs = []; ys = []
    for ts in sorted(m):
        o, c, q = m[ts]
        if o > 0 and q > 0: xs.append(q); ys.append(abs(c / o - 1))
    return spearman(xs, ys) if len(xs) >= 50 else None

def coin_metrics(okx, bin_):
    a = as_map(okx); b = as_map(bin_); common = sorted(set(a) & set(b))
    out = {"common_hours": len(common)}
    days = {}
    for ts in common:
        d = ts // D * D; x = days.setdefault(d, [0.0, 0.0, 0]); x[0] += a[ts][2]; x[1] += b[ts][2]; x[2] += 1
    ratios = [v[0] / v[1] for v in days.values() if v[2] == 24 and v[1] > 0]
    out["days"] = len(ratios)
    out["ratio_p10"], out["ratio_med"], out["ratio_p90"] = pct(ratios, 10), pct(ratios, 50), pct(ratios, 90)
    lx = [math.log(a[t][2]) for t in common if a[t][2] > 0 and b[t][2] > 0]; ly = [math.log(b[t][2]) for t in common if a[t][2] > 0 and b[t][2] > 0]
    out["vol_corr"] = pearson(lx, ly) if len(lx) >= 50 else None
    out["rho_okx"] = vol_absret_rho({t: a[t] for t in common}); out["rho_bin"] = vol_absret_rho({t: b[t] for t in common})
    return out

def rank_pct(vals, key):
    ok = sorted(v[key] for v in vals.values() if v.get(key) is not None)
    return {s: (sum(1 for x in ok if x <= v[key]) / len(ok) * 100 if v.get(key) is not None and ok else None) for s, v in vals.items()}

def run(okx, bin_):
    res = {s: coin_metrics(okx[s], bin_[s]) for s in okx if s in bin_}
    for s, v in res.items(): v["ratio_spread_p90_p10"] = (v["ratio_p90"] / v["ratio_p10"]) if v["ratio_p10"] else None; v["rho_gap"] = (v["rho_bin"] - v["rho_okx"]) if v["rho_bin"] is not None and v["rho_okx"] is not None else None
    r1 = rank_pct(res, "ratio_med"); r2 = rank_pct(res, "rho_gap")
    for s in res: res[s]["ratio_med_rank"] = r1[s]; res[s]["rho_gap_rank"] = r2[s]
    return res

def md(res):
    f = lambda x, d=2: "n/a" if x is None else "%.*f" % (d, x)
    L = ["# Volume plausibility check (descriptive indicators, no exclusion decision, no strategy)", "",
         "Binance used as confirmation only. rho_gap = rho(Binance) - rho(OKX): large positive means OKX volume follows price movement less than Binance volume does. Ranks are percentiles among the coins listed (100 = highest).", "",
         "| coin | days | OKX/Binance med | p10 | p90 | vol corr | rho OKX | rho Binance | rho gap | ratio rank | gap rank |", "|---|---|---|---|---|---|---|---|---|---|---|"]
    for s, v in sorted(res.items(), key=lambda kv: -(kv[1]["ratio_med"] or 0)):
        L.append("| %s | %d | %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (s, v["days"], f(v["ratio_med"]), f(v["ratio_p10"]), f(v["ratio_p90"]), f(v["vol_corr"]), f(v["rho_okx"]), f(v["rho_bin"]), f(v["rho_gap"]), f(v["ratio_med_rank"], 0), f(v["rho_gap_rank"], 0)))
    return "\n".join(L) + "\n"

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--okx", required=True); ap.add_argument("--binance", required=True); ap.add_argument("--out", default="wash_volume_check.md")
    a = ap.parse_args(); res = run(json.load(open(a.okx)), json.load(open(a.binance)))
    open(a.out, "w").write(md(res)); open(a.out + ".json", "w").write(json.dumps(res, indent=1)); print("wrote", a.out)
if __name__ == "__main__": main()
