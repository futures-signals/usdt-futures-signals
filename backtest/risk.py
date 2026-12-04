"""Risk, sizing, purge/embargo, reporting and correlation helpers (PREREG v1.4 section 18). All numeric defaults are [CHOICE], not facts."""
import math

HOUR_MS = 3600 * 1000
DAY_MS = 24 * HOUR_MS

def breakeven_win_rate(r_multiple, cost_frac, stop_dist_frac):
    """Win rate at which expected net result is zero. A win pays R - c, a loss costs 1 + c, c = cost / stop distance (both as fractions of price).
    p*(R - c) = (1 - p)*(1 + c)  ->  p = (1 + c) / (R + 1)."""
    if stop_dist_frac <= 0 or r_multiple <= 0:
        raise ValueError("stop_dist_frac and r_multiple must be > 0")
    c = float(cost_frac) / float(stop_dist_frac)
    return (1.0 + c) / (float(r_multiple) + 1.0)

def purge_embargo(trades, boundaries, embargo_hours=24):
    """Drop trades that cross a boundary (entry < b < exit) and trades entering within embargo_hours after a boundary.
    Returns (kept, stats)."""
    emb = int(embargo_hours) * HOUR_MS
    kept, crossed, embargoed = [], 0, 0
    for t in trades:
        e, x = int(t["entry_ts"]), int(t["exit_ts"])
        if any(e < b < x for b in boundaries):
            crossed += 1; continue
        if any(b <= e < b + emb for b in boundaries):
            embargoed += 1; continue
        kept.append(t)
    return kept, {"purged_crossing": crossed, "embargoed": embargoed}

def apply_sizing(trades, risk_frac=0.005, max_open=3, max_long=2, max_short=2, daily_loss_cap=0.02,
                 dd_stop=0.10, max_leverage=3.0, equity0=1.0):
    """Volatility-scaled sizing: notional = risk_frac * equity0 / stop_distance_fraction, capped at max_leverage * equity0.
    equity0 is the window-start equity and is NOT grown (no compounding up). Realized pnl only drives the caps.
    Trades are processed per period in entry order. Returns (sized_trades, stats). Each sized trade gets notional and pnl_frac (fraction of equity0)."""
    stats = {"skipped_max_open": 0, "skipped_direction_cap": 0, "skipped_daily_loss": 0, "skipped_dd_stop": 0, "leverage_capped": 0}
    out = []
    periods = sorted({t.get("period") for t in trades}, key=lambda p: (p is None, str(p)))
    for per in periods:
        group = sorted([t for t in trades if t.get("period") == per], key=lambda t: (t["entry_ts"], t["exit_ts"]))
        acc = []
        paused = False
        peak = equity0
        for t in group:
            e = int(t["entry_ts"])
            closed = [a for a in acc if a["exit_ts"] <= e]
            eq = equity0 + sum(a["pnl_frac"] for a in closed)
            # peak from realized curve in exit order
            run = equity0; pk = equity0
            for a in sorted(closed, key=lambda a: a["exit_ts"]):
                run += a["pnl_frac"]; pk = max(pk, run)
            if (pk - eq) / equity0 >= dd_stop - 1e-12:
                paused = True
            if paused:
                stats["skipped_dd_stop"] += 1; continue
            day = e // DAY_MS
            day_pnl = sum(a["pnl_frac"] for a in closed if a["exit_ts"] // DAY_MS == day)
            if day_pnl <= -daily_loss_cap * equity0 + 1e-12:
                stats["skipped_daily_loss"] += 1; continue
            openp = [a for a in acc if a["entry_ts"] <= e < a["exit_ts"]]
            if len(openp) >= max_open:
                stats["skipped_max_open"] += 1; continue
            side = t["side"]
            same = sum(1 for a in openp if a["side"] == side)
            if same >= (max_long if side == "long" else max_short):
                stats["skipped_direction_cap"] += 1; continue
            stop_frac = abs(float(t["entry_price"]) - float(t["stop"])) / float(t["entry_price"])
            if stop_frac <= 0:
                continue
            notional = risk_frac * equity0 / stop_frac
            if notional > max_leverage * equity0:
                notional = max_leverage * equity0; stats["leverage_capped"] += 1
            s = dict(t); s["notional"] = notional; s["pnl_frac"] = notional * float(t["net_return"])
            acc.append(s)
        out.extend(acc)
    return out, stats

def sized_max_drawdown(sized_trades, equity0=1.0):
    """Max drawdown of the realized equity curve per period, as a fraction of equity0 (the worst period)."""
    worst = 0.0
    for per in {t.get("period") for t in sized_trades}:
        eq = pk = equity0; mdd = 0.0
        for t in sorted([t for t in sized_trades if t.get("period") == per], key=lambda t: t["exit_ts"]):
            eq += t["pnl_frac"]; pk = max(pk, eq); mdd = max(mdd, (pk - eq) / equity0)
        worst = max(worst, mdd)
    return worst

def report_by_regime(trades):
    out = {}
    for t in trades:
        r = out.setdefault(str(t.get("regime", "unknown")), {"n": 0, "net_sum": 0.0, "wins": 0})
        r["n"] += 1; r["net_sum"] += float(t["net_return"]); r["wins"] += 1 if float(t["net_return"]) > 0 else 0
    for r in out.values():
        r["mean"] = r["net_sum"] / r["n"]; r["win_rate"] = r["wins"] / r["n"]
    return out

def subperiod_blocks(trades, periods, blocks_per_period=2):
    """Split each (name, (start, end)) period into equal calendar blocks; report n and net sum per block by ENTRY time."""
    rows = []
    for name, (a, b) in sorted(periods.items(), key=lambda kv: kv[1][0]):
        step = (b - a) / blocks_per_period
        for k in range(blocks_per_period):
            lo, hi = a + k * step, a + (k + 1) * step
            ts = [t for t in trades if lo <= t["entry_ts"] < hi]
            rows.append({"block": "%s_%d" % (name, k + 1), "n": len(ts), "net_sum": sum(float(t["net_return"]) for t in ts)})
    return rows

def block_rule(rows, min_positive=4, max_share=0.5):
    """[CHOICE] rule: net positive in at least min_positive blocks and no block above max_share of total net profit."""
    pos = sum(1 for r in rows if r["net_sum"] > 0)
    total = sum(r["net_sum"] for r in rows)
    share = (max(r["net_sum"] for r in rows) / total) if total > 0 else float("inf")
    return {"positive_blocks": pos, "total_blocks": len(rows), "max_block_share": share,
            "passed": pos >= min_positive and total > 0 and share <= max_share}

def pearson(x, y):
    n = len(x)
    if n < 2:
        return None
    mx, my = sum(x) / n, sum(y) / n
    sxx = sum((a - mx) ** 2 for a in x); syy = sum((b - my) ** 2 for b in y)
    if sxx == 0 or syy == 0:
        return None
    return sum((a - mx) * (b - my) for a, b in zip(x, y)) / math.sqrt(sxx * syy)

def daily_pnl_series(trades, key="net_return"):
    d = {}
    for t in trades:
        day = int(t["exit_ts"]) // DAY_MS
        d[day] = d.get(day, 0.0) + float(t[key])
    return d

def correlation_matrix(series_by_name):
    """series_by_name: {name: {day: pnl}}. Days without trades count as 0. Returns {a: {b: corr or None}}."""
    days = sorted({d for s in series_by_name.values() for d in s})
    vec = {n: [s.get(d, 0.0) for d in days] for n, s in series_by_name.items()}
    return {a: {b: pearson(vec[a], vec[b]) for b in vec} for a in vec}
