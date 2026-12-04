"""DESCRIPTIVE ONLY. For every coin-hour labelled NO_TRADE, which rule caused it. Labels only: no strategy, no signals, no trades, no P&L.
Causes, in the classifier's own check order:
  warmup (under 250 candles), market_no_trade (the BTC/market regime is NO_TRADE; its own cause is also counted separately),
  turnover_below_floor (coin 24h turnover under 60M), high_vol_no_trend (ATR percentile above 80 and ADX under 25),
  hysteresis_exit_wait (no rule fires now, but the label is still NO_TRADE because leaving NO_TRADE needs 2 confirm candles).
Usage: python -m tools.no_trade_reasons --candles FILE.json --variant v2_inputs_based --out no_trade_reasons.md
"""
import argparse, json, time
from backtest.regime_fast import compute_regime_table_fast, HOUR_MS
CAUSES = ["warmup", "market_no_trade", "turnover_below_floor", "high_vol_no_trend", "hysteresis_exit_wait"]
MARKET_CAUSES = ["warmup", "btc_crash_24h", "breadth_extreme", "high_vol_no_trend", "hysteresis_exit_wait"]

def cause(label, reason):
    if label != "NO_TRADE": return None
    return "hysteresis_exit_wait" if reason == "candidate_not_no_trade" else reason

def summarize(d, variant="v1_draft", btc="BTCUSDT"):
    times = sorted({int(c[0]) + HOUR_MS for c in d[btc] if c[8] in ("1", 1)})
    why = {}
    tbl = compute_regime_table_fast(d, times, btc_symbol=btc, variant=variant, reasons_out=why)
    per_coin = {}; per_year = {}; market = {k: 0 for k in MARKET_CAUSES}; mn = 0
    for s, m in tbl.items():
        if s == "__market__":
            for t, lab in m.items():
                c = cause(lab, why[s][t])
                if c: market[c] += 1; mn += 1
            continue
        pc = per_coin.setdefault(s, {"hours": 0, "no_trade": 0, **{c: 0 for c in CAUSES}})
        for t, lab in m.items():
            pc["hours"] += 1
            c = cause(lab, why[s][t])
            if c:
                if c not in CAUSES: raise ValueError("unknown cause " + str(c))
                pc["no_trade"] += 1; pc[c] += 1
                y = time.strftime("%Y", time.gmtime(t / 1000)); py = per_year.setdefault(y, {k: 0 for k in CAUSES}); py[c] += 1
    return per_coin, per_year, market, mn

def md(per_coin, per_year, market, mn, variant):
    f = lambda a, b: "%.3f" % (a / b if b else 0)
    L = ["# NO_TRADE causes (labels only, no strategy, no trades, no P&L). Variant: " + variant, "",
         "Share of each coin's hours by cause (a coin-hour has one cause, the first rule in check order):", "",
         "| coin | hours | NO_TRADE | " + " | ".join(CAUSES) + " |", "|---|---|---|" + "---|" * len(CAUSES)]
    for s, v in sorted(per_coin.items()):
        L.append("| %s | %d | %s | %s |" % (s, v["hours"], f(v["no_trade"], v["hours"]), " | ".join(f(v[c], v["hours"]) for c in CAUSES)))
    tot = {c: sum(v[c] for v in per_coin.values()) for c in CAUSES}; th = sum(v["hours"] for v in per_coin.values())
    L += ["", "Pooled: " + ", ".join("%s %s" % (c, f(tot[c], th)) for c in CAUSES), "",
          "Market (BTC) NO_TRADE hours by cause: " + ", ".join("%s %d" % (k, market[k]) for k in MARKET_CAUSES) + " (total %d)." % mn, "",
          "Pooled NO_TRADE cause per year (share of that year's NO_TRADE coin-hours):", "", "| year | " + " | ".join(CAUSES) + " |", "|---|" + "---|" * len(CAUSES)]
    for y, v in sorted(per_year.items()):
        n = sum(v.values()); L.append("| %s | %s |" % (y, " | ".join(f(v[c], n) for c in CAUSES)))
    return "\n".join(L) + "\n"

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--candles", required=True); ap.add_argument("--variant", default="v2_inputs_based"); ap.add_argument("--out", default="no_trade_reasons.md")
    a = ap.parse_args(); d = json.load(open(a.candles))
    open(a.out, "w").write(md(*summarize(d, a.variant), a.variant)); print("wrote", a.out)
if __name__ == "__main__": main()
