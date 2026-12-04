"""Check the fetched files with the EXACT integrity gate the run will apply, before spending a dispatch.

Usage: python -m tools.preflight --candles data/okx/candles.json --tick-sizes data/okx/tick_sizes.json

Exit code 0 means the run's integrity step will pass. Exit 1 prints what would abort the run, per symbol.
Nothing is evaluated here and no number is produced.
"""
import argparse
import json
import sys

from data.integrity import check_candles

from backtest.pipeline import BLOCKING   # one definition: whatever the pipeline blocks, the preflight blocks


def preflight(candles, tick_sizes=None, blocking=None):
    """Returns (ok, lines). ok is False when the run would abort at its integrity step."""
    blocking = BLOCKING if blocking is None else blocking
    lines = []
    ok = True
    if not isinstance(candles, dict) or not candles:
        return False, ["candles file is empty or not an object"]
    if "BTCUSDT" not in candles:
        ok = False
        lines.append("BTCUSDT missing: the regime classifier needs it")
    tick_sizes = tick_sizes or {}
    for sym in sorted(candles):
        rows = candles[sym] or []
        problems = check_candles(rows)
        bad = [p for p in problems if p["kind"] in blocking]
        gaps = [p for p in problems if p["kind"] == "gap"]
        worst = max([int(g.get("missing_bars", 0)) for g in gaps], default=0)
        span = "n/a"
        if rows:
            span = "%s..%s" % (str(rows[0][0])[:10], str(rows[-1][0])[:10])
        if bad:
            ok = False
            kinds = {}
            for p in bad:
                kinds[p["kind"]] = kinds.get(p["kind"], 0) + 1
            lines.append("BLOCK %-10s rows=%6d %s  %s  first=%s" % (sym, len(rows), span,
                         ", ".join("%s x%d" % (k, v) for k, v in sorted(kinds.items())), bad[0]))
        else:
            lines.append("ok     %-10s rows=%6d %s  gaps>2bars=%d worst=%d" % (sym, len(rows), span, len(gaps), worst))
        if tick_sizes is not None and sym not in tick_sizes:
            ok = False
            lines.append("BLOCK %-10s no tick size" % sym)
    return ok, lines


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--candles", required=True)
    ap.add_argument("--tick-sizes", default=None)
    args = ap.parse_args(argv)
    with open(args.candles, encoding="utf-8") as f:
        candles = json.load(f)
    tick = None
    if args.tick_sizes:
        with open(args.tick_sizes, encoding="utf-8") as f:
            tick = json.load(f)
    ok, lines = preflight(candles, tick)
    print("\n".join(lines))
    print("")
    print("PREFLIGHT: %s" % ("PASS - the run's integrity step will pass" if ok else "FAIL - the run would abort before evaluating"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
