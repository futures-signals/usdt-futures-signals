"""Random-entry null for the pre-registered random-signal gate (PREREG section 10.4).

10.4 says: "A random-signal test is run with the same trade count, same holding distribution, and same costs."
This module builds exactly that null:

  * same trade count, per symbol and per period (the real result's own composition);
  * same side mix and the same distribution of stop distance and target R, drawn from the real trades
    of the same symbol and period, so the holding distribution and the reward:risk geometry match;
  * random entry timing inside the same candle window the real run used (same warmup, same period bounds);
  * one open trade per symbol at a time, like the real arm's position lock;
  * the same entry/exit/cost functions from backtest/runner.py, so slippage, fees and funding are identical.

p is one-sided: the share of null replications whose pooled per-trade Sharpe is at least the real one,
with the usual +1 correction so p is never 0.

The number of draws (n_random) and the p threshold are [CHOICE]s, not facts. The frozen document fixes
neither, so both are recorded in Appendix A before the first real-data run.
"""
import random
import statistics

from backtest import runner as R

DEFAULT_DRAWS = 1000
DEFAULT_SEED = 20261204

DEFAULT_COSTS = {
    "trade_size_usd": 1000.0,
    "max_holding_hours": 24,
    "slippage_multiplier": 2.0,
    "assumed_rate_per_8h": 0.0001,
    "funding_interval_hours": 8,
    "coverage_start_ts": None,
    "coverage_end_ts": None,
    "tick_size_by_symbol": {},
    "settlements_by_symbol": {},
}

def _geometry(trade):
    """Stop distance as a fraction of the fill, and the target as a multiple of that distance."""
    entry = float(trade["entry_price"])
    stop = float(trade["stop"])
    target = float(trade["target"])
    if entry <= 0:
        return None
    stop_frac = abs(stop - entry) / entry
    if stop_frac <= 0:
        return None
    target_frac = abs(target - entry) / entry
    return {
        "side": str(trade["side"]).strip().lower(),
        "stop_frac": stop_frac,
        "target_frac": target_frac,
        "target_r": target_frac / stop_frac,
    }

def _valid_indices(window, start_ts, end_ts):
    """Bars where a trade may start: inside the period, with a next bar inside the period."""
    out = []
    last = len(window) - 1
    for i, c in enumerate(window):
        t = R._candle_ts(c)
        if t < start_ts:
            continue
        if t + R.HOUR_MS > end_ts:
            break
        if i >= last:
            break
        out.append(i)
    return out

def build_windows(candles_by_symbol, periods, warmup_hours=240):
    """The exact candle window run_backtest sees, per (symbol, period), plus the bars a trade may start on."""
    out = {}
    for symbol, candles in (candles_by_symbol or {}).items():
        for name, (p_start, p_end) in (periods or {}).items():
            window = R._window(candles or [], p_start, p_end, warmup_hours)
            valid = _valid_indices(window, p_start, p_end)
            if valid:
                out[(symbol, name)] = {"candles": window, "valid": valid, "start_ts": p_start, "end_ts": p_end}
    return out

def _inside(idx, occupied):
    for a, b in occupied:
        if a <= idx <= b:
            return True
    return False

def _overlaps(span, occupied):
    a, b = span
    for x, y in occupied:
        if a <= y and x <= b:
            return True
    return False

def null_trades_for_group(window, valid, donors, count, rng, costs, tick_size=None, settlements=None):
    """`count` null trades for one symbol and period, non-overlapping like the real arm, geometry drawn from `donors`."""
    trades = []
    occupied = []
    attempts = 0
    max_attempts = max(200, int(count) * 200)
    funding_auto = R._load_funding_auto()
    while len(trades) < int(count) and attempts < max_attempts:
        attempts += 1
        idx = valid[rng.randrange(len(valid))]
        if _inside(idx, occupied):
            continue
        donor = donors[rng.randrange(len(donors))]
        side = donor["side"]
        ent = R.entry_fill(window, idx, side, costs["trade_size_usd"], costs["slippage_multiplier"], tick_size)
        if not ent["ok"]:
            continue
        price = ent["entry_price"]
        stop = price * (1.0 - donor["stop_frac"]) if side == "long" else price * (1.0 + donor["stop_frac"])
        target_dist = donor["target_r"] * donor["stop_frac"]
        target = price * (1.0 + target_dist) if side == "long" else price * (1.0 - target_dist)
        ex = R.simulate_exit(window, idx, side, price, stop, target, costs["max_holding_hours"])
        if not ex["ok"]:
            continue
        if _overlaps((idx, ex["exit_k"]), occupied):
            continue
        occupied.append((idx, ex["exit_k"]))
        exec_exit = R.exit_fill(window, ex["exit_k"], side, ex["exit_price"], ex["exit_reason"],
                                costs["trade_size_usd"], costs["slippage_multiplier"], tick_size, liq=ent["liq"])
        tr = R.trade_record(side, R._candle_ts(window[idx + 1]), price, stop, target, ex, exec_exit,
                            funding_auto, settlements, costs["assumed_rate_per_8h"], costs["funding_interval_hours"],
                            costs["coverage_start_ts"], costs["coverage_end_ts"])
        tr["null"] = True
        trades.append(tr)
    return trades

def _median(values):
    return float(statistics.median(values)) if values else 0.0

def random_signal_gate(real_trades, windows, n_random=DEFAULT_DRAWS, seed=DEFAULT_SEED, costs=None, funding_multiplier=1.0):
    """Matched random-entry null over the real result. Returns p_value plus the numbers behind it.
    funding_multiplier > 1 stresses assumed funding on BOTH arms, so the comparison stays like for like."""
    cfg = dict(DEFAULT_COSTS)
    cfg.update(costs or {})
    real_trades = list(real_trades or [])
    if float(funding_multiplier) != 1.0:
        real_trades = R.scale_assumed_funding(real_trades, funding_multiplier)
    returns = [float(t["net_return"]) for t in real_trades]
    observed = R._sharpe_per_trade(returns) if len(returns) >= 2 else 0.0
    plan = []
    missing = []
    by_group = {}
    for t in real_trades:
        by_group.setdefault((t.get("symbol"), t.get("period")), []).append(t)
    for key, trades in sorted(by_group.items(), key=lambda kv: (str(kv[0][0]), str(kv[0][1]))):
        win = (windows or {}).get(key)
        donors = [g for g in (_geometry(t) for t in trades) if g]
        if win is None or not donors:
            missing.append(str(key))
            continue
        plan.append((key, win, donors, len(trades)))
    base = {
        "observed_sharpe": observed,
        "n_random": int(n_random),
        "n_real_trades": len(real_trades),
        "median_random_trades": 0,
        "matched_stop_pct": _median([g["stop_frac"] for g in (_geometry(t) for t in real_trades) if g]),
        "matched_target_pct": _median([g["target_frac"] for g in (_geometry(t) for t in real_trades) if g]),
        "real_holding_median_h": _median([(float(t["exit_ts"]) - float(t["entry_ts"])) / R.HOUR_MS for t in real_trades]),
        "groups": len(plan),
        "groups_without_window": missing,
        "method": "matched random entry: same count per symbol and period, same geometry distribution, same costs (PREREG 10.4)",
        "funding_multiplier": float(funding_multiplier),
    }
    if not plan or len(returns) < 2:
        out = dict(base)
        out.update({"p_value": 1.0, "null_sharpe_mean": 0.0, "null_sharpe_median": 0.0, "null_sharpe_p95": 0.0,
                    "null_holding_median_h": 0.0, "note": "not enough real trades, or no candle window for them"})
        return out
    exceed = 0
    null_sharpes = []
    counts = []
    first_holding = []
    for rep in range(int(n_random)):
        rng = random.Random(int(seed) + rep)
        pooled = []
        for key, win, donors, count in plan:
            symbol = key[0]
            pooled.extend(null_trades_for_group(
                win["candles"], win["valid"], donors, count, rng, cfg,
                tick_size=(cfg["tick_size_by_symbol"] or {}).get(symbol),
                settlements=(cfg["settlements_by_symbol"] or {}).get(symbol),
            ))
        if float(funding_multiplier) != 1.0:
            pooled = R.scale_assumed_funding(pooled, funding_multiplier)
        counts.append(len(pooled))
        if rep == 0:
            first_holding = [(float(t["exit_ts"]) - float(t["entry_ts"])) / R.HOUR_MS for t in pooled]
        s = R._sharpe_per_trade([float(t["net_return"]) for t in pooled]) if len(pooled) >= 2 else 0.0
        null_sharpes.append(s)
        if s >= observed:
            exceed += 1
    ordered = sorted(null_sharpes)
    p95 = ordered[min(len(ordered) - 1, int(0.95 * len(ordered)))] if ordered else 0.0
    out = dict(base)
    out.update({
        "p_value": (exceed + 1) / (int(n_random) + 1),
        "null_sharpe_mean": float(statistics.mean(null_sharpes)) if null_sharpes else 0.0,
        "null_sharpe_median": _median(null_sharpes),
        "null_sharpe_p95": float(p95),
        "null_holding_median_h": _median(first_holding),
        "median_random_trades": int(statistics.median(counts)) if counts else 0,
        "n_null_replications": len(null_sharpes),
        "n_exceeding": exceed,
    })
    return out
