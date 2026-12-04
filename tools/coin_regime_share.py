"""DESCRIPTIVE ONLY. Share of hours each COIN is labelled TREND_UP / TREND_DOWN / RANGE / NO_TRADE (and number of separate TREND_UP episodes), per year and per coin.
Regime labels only. No strategy, no signals, no trades, no P&L. Usage: python -m tools.coin_regime_share --candles FILE.json --variant v2_inputs_based --out coin_regime_share.md
"""
import argparse, json, time
from backtest.regime_fast import compute_regime_table_fast, CoinSeries, HOUR_MS
REG = ["TREND_UP", "TREND_DOWN", "RANGE", "NO_TRADE"]

def episodes(seq, label):
    n = 0; prev = None
    for x in seq:
        if x == label and prev != label: n += 1
        prev = x
    return n

def summarize(d, variant="v1_draft", btc="BTCUSDT"):
    times = sorted({int(c[0]) + HOUR_MS for c in d[btc] if (c[8] in ("1", 1))})
    tbl = compute_regime_table_fast(d, times, btc_symbol=btc, variant=variant)
    per_coin = {}; per_year = {}
    for s, m in tbl.items():
        if s == "__market__": continue
        seq = [m[t] for t in sorted(m)]
        if not seq: continue
        per_coin[s] = {"hours": len(seq), **{r: seq.count(r) / len(seq) for r in REG}, "trend_up_episodes": episodes(seq, "TREND_UP")}
        for t, r in m.items():
            y = time.strftime("%Y", time.gmtime(t / 1000)); per_year.setdefault(y, {k: 0 for k in REG})[r] += 1
    yr = {y: {"hours": sum(v.values()), **{r: v[r] / max(1, sum(v.values())) for r in REG}} for y, v in sorted(per_year.items())}
    return per_coin, yr

def md(per_coin, yr, variant):
    f = lambda x: "%.3f" % x
    L = ["# Coin regime share (labels only, no strategy, no trades, no P&L). Variant: " + variant, "", "All coin-hours pooled, per year:", "",
         "| year | coin-hours | TREND_UP | TREND_DOWN | RANGE | NO_TRADE |", "|---|---|---|---|---|---|"]
    for y, v in yr.items(): L.append("| %s | %d | %s |" % (y, v["hours"], " | ".join(f(v[r]) for r in REG)))
    L += ["", "Per coin:", "", "| coin | hours | TREND_UP | TREND_DOWN | RANGE | NO_TRADE | TREND_UP episodes |", "|---|---|---|---|---|---|---|"]
    for s, v in sorted(per_coin.items()): L.append("| %s | %d | %s | %d |" % (s, v["hours"], " | ".join(f(v[r]) for r in REG), v["trend_up_episodes"]))
    return "\n".join(L) + "\n"

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--candles", required=True); ap.add_argument("--variant", default="v2_inputs_based"); ap.add_argument("--out", default="coin_regime_share.md")
    a = ap.parse_args(); d = json.load(open(a.candles))
    pc, yr = summarize(d, a.variant); open(a.out, "w").write(md(pc, yr, a.variant)); print("wrote", a.out)
if __name__ == "__main__": main()
