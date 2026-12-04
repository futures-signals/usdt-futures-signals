"""DESCRIPTIVE ONLY. Reports distributions of regime inputs. It runs NO strategy, makes NO trades, computes NO P&L or returns of any signal.
Inputs reported: BTC EMA50 slope in ATR per bar (lookback 20, same as the classifier), BTC ADX14, breadth (definition from regime_series: share of the top-20
coins by 24h turnover (>= min turnover) whose last closed 1H close is above EMA50), and the share of hours in each market regime under the CURRENT draft thresholds.
Purpose: let the owner judge EMA_SLOPE_TREND (0.8) and BREADTH_EXTREME_HIGH (85) before any freeze. Nothing here changes a threshold.
Usage: python -m tools.regime_inputs_report --candles FILE.json [--start MS --end MS] [--out report.md]
FILE.json = {"BTCUSDT": [[ts,o,h,l,c,vol,volCcy,volCcyQuote,confirm],...], ...} (OKX candle rows, 1H).
Fetching from OKX is a separate explicit step (data/okx_client.candles_history); this script itself makes no network call.
"""
import argparse, json, math
from bisect import bisect_right
from backtest.regime_fast import CoinSeries, universe_and_breadth, _market, _cfg, HOUR_MS

SLOPE_GRID = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.8, 1.0, 1.2, 1.5]
BREADTH_GRID_HIGH = [70, 75, 80, 85, 90, 95]
BREADTH_GRID_LOW = [5, 10, 15, 20, 25, 30]
PCTS = [1, 5, 10, 25, 50, 75, 90, 95, 99]

def pct(xs, p):
    if not xs: return None
    s = sorted(xs); k = (len(s) - 1) * p / 100.0; lo = int(math.floor(k)); hi = int(math.ceil(k))
    return s[lo] + (s[hi] - s[lo]) * (k - lo)

def summarize(xs):
    return {"n": len(xs), **{"p%d" % p: pct(xs, p) for p in PCTS}}

def share(xs, f):
    return sum(1 for x in xs if f(x)) / len(xs) if xs else None

def collect(candles_by_symbol, start=None, end=None, btc="BTCUSDT", min_turnover=60_000_000, variant="v1_draft"):
    cf = _cfg(variant)
    series = {s: CoinSeries(c) for s, c in candles_by_symbol.items()}
    b = series[btc]
    state = {"market_regime": "RANGE", "market_regime_pending": None, "market_regime_pending_count": 0, "coin_regimes": {}, "updated_at": None, "mode": "backtest"}
    rows = []
    for j, dts in enumerate(b.ends):
        if (start is not None and dts < start) or (end is not None and dts >= end): 
            # state must still advance for hysteresis continuity, but only rows inside the window are reported
            pass
        idxs = {s: ser.idx_at(dts) for s, ser in series.items()}
        idxs = {s: i for s, i in idxs.items() if i >= 0}
        _, breadth = universe_and_breadth(series, idxs, dts, min_turnover, cf["MIN_BREADTH_UNIVERSE"])
        mreg = _market(b, j, breadth, state, cf)
        if (start is not None and dts < start) or (end is not None and dts >= end): continue
        if j < 250: continue          # classifier warmup (MIN_CANDLES)
        rows.append({"ts": dts, "slope": b.slope(j), "adx": b.adx[j], "breadth": breadth, "regime": mreg})
    return rows

def runs(seq):
    out = []; cur = None; n = 0
    for x in seq:
        if x == cur: n += 1
        else:
            if cur is not None: out.append((cur, n))
            cur, n = x, 1
    if cur is not None: out.append((cur, n))
    return out

def build_report(rows, variant="v1_draft"):
    st = _cfg(variant)["EMA_SLOPE_TREND"]
    sl = [r["slope"] for r in rows if r["slope"] is not None]
    asl = [abs(x) for x in sl]
    br = [r["breadth"] for r in rows if r["breadth"] is not None]
    adx = [r["adx"] for r in rows if r["adx"] is not None]
    rep = {"variant": variant, "trend_slope_threshold": st, "hours": len(rows),
           "slope_atr_per_bar": summarize(sl), "abs_slope": summarize(asl),
           "slope_share_ge": {str(t): {"up(>=t)": share(sl, lambda x: x >= t), "down(<=-t)": share(sl, lambda x: x <= -t)} for t in SLOPE_GRID},
           "breadth": summarize(br),
           "breadth_share_above": {str(t): share(br, lambda x: x > t) for t in BREADTH_GRID_HIGH},
           "breadth_share_below": {str(t): share(br, lambda x: x < t) for t in BREADTH_GRID_LOW},
           "adx": summarize(adx), "adx_share_above_25": share(adx, lambda x: x > 25),
           "breadth_known_share": len(br) / len(rows) if rows else None}
    reg = [r["regime"] for r in rows]
    rep["regime_share_current_thresholds"] = {k: reg.count(k) / len(reg) for k in sorted(set(reg))} if reg else {}
    rr = runs(reg)
    rep["regime_median_run_hours"] = {k: pct([n for r, n in rr if r == k], 50) for k in sorted(set(reg))}
    both = [r for r in rows if r["slope"] is not None and r["adx"] is not None and r["breadth"] is not None]
    rep["joint_up_without_regime_hysteresis"] = share(both, lambda r: r["adx"] > 25 and r["slope"] > st and r["breadth"] > 60)
    rep["joint_down_without_regime_hysteresis"] = share(both, lambda r: r["adx"] > 25 and r["slope"] < -st and r["breadth"] < 40)
    years = {}
    for r in rows: years.setdefault(__import__("time").strftime("%Y", __import__("time").gmtime(r["ts"] / 1000)), []).append(r)
    rep["by_year"] = {y: {"hours": len(v),
                          "abs_slope_p50": pct([abs(r["slope"]) for r in v if r["slope"] is not None], 50),
                          "abs_slope_p90": pct([abs(r["slope"]) for r in v if r["slope"] is not None], 90),
                          "share_abs_slope_ge_trend": share([r["slope"] for r in v if r["slope"] is not None], lambda x: abs(x) >= st),
                          "breadth_p50": pct([r["breadth"] for r in v if r["breadth"] is not None], 50),
                          "share_breadth_gt_85": share([r["breadth"] for r in v if r["breadth"] is not None], lambda x: x > 85)}
                      for y, v in sorted(years.items())}
    return rep

def f(x, d=3): return "n/a" if x is None else ("%.*f" % (d, x))

def to_markdown(rep):
    L = ["# Regime inputs: descriptive distributions (no strategy, no trades, no P&L)", "",
         "Variant: %s (trend slope threshold %s). Hours analysed: %d. Breadth known in %s of hours." % (rep["variant"], rep["trend_slope_threshold"], rep["hours"], f(rep["breadth_known_share"], 3)), "",
         "All thresholds below are the owner's call. Nothing here is a recommendation.", ""]
    def table(name, s):
        L.append("**%s** (n=%d)" % (name, s["n"])); L.append("")
        L.append("| " + " | ".join("p%d" % p for p in PCTS) + " |"); L.append("|" + "---|" * len(PCTS))
        L.append("| " + " | ".join(f(s["p%d" % p], 2) for p in PCTS) + " |"); L.append("")
    table("BTC EMA50 slope, ATR per bar (signed)", rep["slope_atr_per_bar"])
    table("BTC |EMA50 slope|", rep["abs_slope"])
    L += ["Share of hours at or beyond each slope threshold:", "", "| t | slope >= t | slope <= -t |", "|---|---|---|"]
    for t, v in rep["slope_share_ge"].items(): L.append("| %s | %s | %s |" % (t, f(v["up(>=t)"]), f(v["down(<=-t)"])))
    L.append("")
    table("Breadth (% of top-20 above EMA50)", rep["breadth"])
    L += ["Share of hours with breadth above X: " + ", ".join("%s: %s" % (k, f(v)) for k, v in rep["breadth_share_above"].items()),
          "", "Share of hours with breadth below X: " + ", ".join("%s: %s" % (k, f(v)) for k, v in rep["breadth_share_below"].items()), ""]
    table("BTC ADX14", rep["adx"])
    L += ["ADX above 25: %s" % f(rep["adx_share_above_25"]), "",
          "Market regime share under current draft thresholds (with hysteresis): " + ", ".join("%s %s" % (k, f(v)) for k, v in rep["regime_share_current_thresholds"].items()),
          "Median regime run length (hours): " + ", ".join("%s %s" % (k, f(v, 1)) for k, v in rep["regime_median_run_hours"].items()),
          "Joint conditions without hysteresis: TREND_UP %s, TREND_DOWN %s" % (f(rep["joint_up_without_regime_hysteresis"]), f(rep["joint_down_without_regime_hysteresis"])), "",
          "| year | hours | |slope| p50 | |slope| p90 | share |slope|>=trend thr | breadth p50 | share breadth>85 |", "|---|---|---|---|---|---|---|"]
    for y, v in rep["by_year"].items():
        L.append("| %s | %d | %s | %s | %s | %s | %s |" % (y, v["hours"], f(v["abs_slope_p50"], 2), f(v["abs_slope_p90"], 2), f(v["share_abs_slope_ge_trend"]), f(v["breadth_p50"], 1), f(v["share_breadth_gt_85"])))
    return "\n".join(L) + "\n"

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--candles", required=True); ap.add_argument("--start", type=int); ap.add_argument("--end", type=int)
    ap.add_argument("--out", default="regime_inputs_report.md"); ap.add_argument("--variant", default="v1_draft")
    a = ap.parse_args()
    with open(a.candles) as fh: d = json.load(fh)
    rep = build_report(collect(d, a.start, a.end, variant=a.variant), a.variant)
    open(a.out, "w").write(to_markdown(rep)); open(a.out + ".json", "w").write(json.dumps(rep, indent=1))
    print("wrote", a.out)
if __name__ == "__main__": main()
