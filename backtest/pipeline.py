"""One end-to-end run: integrity -> regime table -> walk-forward per target R -> purge/embargo -> sizing -> gates -> reports.
Random-signal gate: backtest/random_gate.py builds a matched random-entry null (same trade count per symbol and period,
same geometry distribution, same costs, same exit simulator) and its p-value feeds the gate in PREREG 10.4.
SAFETY: refuses to run unless allow_real_run=True. The project owner has NOT approved a real-data run or a PREREG freeze (see PREREG 18.14).
Tests call it with synthetic data only. Every trial is appended to the trial log BEFORE results are read by anyone (written inside this function)."""
import statistics
from backtest import runner as R
from backtest import random_gate
from backtest.regime_series import make_regime_fn
from backtest.regime_fast import compute_regime_table_fast
from backtest.risk import (purge_embargo, apply_sizing, sized_max_drawdown, report_by_regime, subperiod_blocks,
                           block_rule, daily_pnl_series, correlation_matrix)
from data.integrity import check_candles
from data.universe_pit import survivorship_log as universe_survivorship
from strategies.breakout_retest import BreakoutRetestLong

HOUR_MS = 3600 * 1000
# PREREG 18.9 stands unchanged: a gap beyond 2 bars is a blocking integrity failure. The gap counts are
# still reported in data_quality, for information only; they change nothing about the gate.
BLOCKING = {"duplicate", "out_of_order", "misaligned", "non_positive_price", "impossible_ohlc", "negative_volume", "bad_confirm", "bad_length", "unparsable", "gap"}

class IntegrityError(Exception):
    pass

def _per_period_stats(trades, periods):
    """PREREG 13 requires the max drawdown of EACH walk-forward window, not only the worst one."""
    out = {}
    for name, (a, b) in periods.items():
        ts = [t for t in trades if a <= int(t.get("entry_ts", 0)) <= b]
        ts.sort(key=lambda t: (t.get("exit_ts", 0), t.get("entry_ts", 0)))
        rets = [float(t["net_return"]) for t in ts]
        out[name] = {
            "n": len(ts),
            "net_sum": sum(rets),
            "mean": (sum(rets) / len(rets)) if rets else 0.0,
            "win_rate": (sum(1 for x in rets if x > 0) / len(rets)) if rets else 0.0,
            "max_drawdown": R._max_drawdown(rets) if rets else 0.0,
        }
    return out

def run_pipeline(candles_by_symbol, tick_size_by_symbol, trial_log_path, periods=None, targets=(1.5, 2.0, 3.0),
                 n_prior_trials=0, settlements_by_symbol=None, allow_real_run=False, btc_symbol="BTCUSDT",
                 warmup_hours=240, embargo_hours=24, bootstrap_iter=2000, regime_variant="v2_inputs_based", require_regime="TREND_UP",
                 random_draws=None, random_seed=None, funding_stress=(1.0, 3.0)):
    if not allow_real_run:
        raise PermissionError("allow_real_run is False: no real-data run before the owner approves (PREREG 18.14)")
    periods = periods or R.PERIODS
    # 1. integrity (blocking)
    problems = {s: check_candles(cs) for s, cs in candles_by_symbol.items()}
    bad = {s: p for s, p in problems.items() if any(x["kind"] in BLOCKING for x in p)}
    if bad:
        raise IntegrityError({s: p[:5] for s, p in bad.items()})
    gaps_by_symbol = {s: [x for x in ps if x["kind"] == "gap"] for s, ps in problems.items()}
    gaps_by_symbol = {s: g for s, g in gaps_by_symbol.items() if g}
    worst_gap = {s: max(int(g.get("missing_bars", 0)) for g in gs) for s, gs in gaps_by_symbol.items()}
    # 2. regime table at every hourly decision time inside the periods
    lo = min(a for a, _ in periods.values()); hi = max(b for _, b in periods.values())
    times = [t for t in range(lo, hi + 1, HOUR_MS)]
    table = compute_regime_table_fast(candles_by_symbol, times, btc_symbol=btc_symbol, variant=regime_variant)   # PREREG 7.1 / 17.8: v2_inputs_based
    regime_fns = {s: make_regime_fn(table, s) for s in candles_by_symbol}
    # 2b. random-signal null windows: the same candle window each real run sees (PREREG 10.4)
    windows = random_gate.build_windows(candles_by_symbol, periods, warmup_hours)
    rand_costs = {"tick_size_by_symbol": tick_size_by_symbol or {}, "settlements_by_symbol": settlements_by_symbol or {}}
    boundaries = sorted({a for a, _ in periods.values()} | {b for _, b in periods.values()})
    interior = [b for b in boundaries if b != lo and b != hi]
    trials = []; per_trial = {}
    for r in targets:
        trades = R.run_walk_forward(candles_by_symbol, lambda sym, r=r: BreakoutRetestLong(require_regime=require_regime, target_r=r),
                                    tick_size_by_symbol=tick_size_by_symbol, settlements_by_symbol=settlements_by_symbol,
                                    warmup_hours=warmup_hours, periods=periods, regime_fn_by_symbol=regime_fns)
        flat = [t for ts in trades.values() for t in ts]
        kept, pstats = purge_embargo(flat, interior, embargo_hours)
        sr = R._sharpe_per_trade([t["net_return"] for t in kept]) if len(kept) >= 2 else 0.0
        entry = {"candidate": "strategy1_breakout_retest_R%s" % r, "target_r": r, "n_trades": len(kept), "sharpe_per_trade": sr, **pstats}
        R.append_trial_log(entry, trial_log_path)       # logged before any gate is evaluated
        trials.append(entry); per_trial[r] = kept
    n_total = int(n_prior_trials) + len(trials)
    srs = [t["sharpe_per_trade"] for t in trials]
    var_sr = statistics.variance(srs) if len(srs) >= 2 else None
    if var_sr is not None and var_sr <= 0:
        var_sr = None
    out = {"n_trials": n_total, "var_sr": var_sr, "targets": {}, "regime_stats": {k: dict(v) for k, v in getattr(R.run_walk_forward, "last_stats", {}).items()}}
    # PREREG section 6: survivorship log and per-symbol coverage for every coin in the available data
    out["data_quality"] = {
        "gap_policy": "gaps beyond 2 bars block the run (PREREG 18.9 unchanged); these counts are reported for information only",
        "symbols_with_gaps": len(gaps_by_symbol),
        "total_gaps": sum(len(g) for g in gaps_by_symbol.values()),
        "worst_gap_bars": max(worst_gap.values()) if worst_gap else 0,
        "worst_gap_symbol": max(worst_gap, key=worst_gap.get) if worst_gap else None,
        "per_symbol": {s: {"gaps": len(gs), "worst_gap_bars": worst_gap.get(s, 0)} for s, gs in gaps_by_symbol.items()},
    }
    out["survivorship"] = universe_survivorship(candles_by_symbol, lo, hi)
    out["coverage"] = {}
    for _sym, _cs in candles_by_symbol.items():
        _ts = []
        for _c in _cs or []:
            if len(_c) != 9:
                continue
            if _c[8] != 1 and _c[8] != "1":
                continue
            try:
                _ts.append(int(_c[0]))
            except (ValueError, TypeError):
                continue
        out["coverage"][_sym] = {
            "first_candle_ts": min(_ts) if _ts else None,
            "last_candle_ts": max(_ts) if _ts else None,
            "candles": len(_ts),
            "per_period": {name: sum(1 for t in _ts if a <= t <= b) for name, (a, b) in periods.items()},
        }
    draws = random_gate.DEFAULT_DRAWS if random_draws is None else random_draws
    seed = random_gate.DEFAULT_SEED if random_seed is None else random_seed

    def evaluate_set(trades_set, rand):
        """Full gate table on one set of trades, with the sized drawdown replacing the full-size one (PREREG 18.3)."""
        boot = R.bootstrap_mean_zero([t["net_return"] for t in trades_set], n_iter=bootstrap_iter) if len(trades_set) >= 2 else None
        ev = R.evaluate(trades_set, n_trials=n_total, bootstrap=boot, random_test=rand, var_sr=var_sr)
        sized, sstats = apply_sizing(trades_set)
        sdd = sized_max_drawdown(sized)
        g = ev["gates"]["max_drawdown"]; g["value"] = sdd; g["passed"] = sdd < 0.25
        g["reason"] = "sized max drawdown (worst period) %.4f, need < 0.25" % sdd
        ev["verdict"] = "PASS" if all(x["passed"] for x in ev["gates"].values()) else "FAIL"
        return ev, sdd, sstats, len(sized)

    for r, kept in per_trial.items():
        rand = random_gate.random_signal_gate(kept, windows, n_random=draws, seed=seed, costs=rand_costs)
        ev, sdd, sstats, n_sized = evaluate_set(kept, rand)
        # assumed-funding cost stress (PREREG 10.8): same signals, same everything, only the assumed funding rate
        # multiplied. Logged as a stress run, never counted in N (owner decision 2026-12-04, Appendix A A.6.1).
        stress = {}
        for mult in funding_stress:
            m = float(mult)
            if m == 1.0:
                continue
            kept_m = R.scale_assumed_funding(kept, m)
            rand_m = random_gate.random_signal_gate(kept, windows, n_random=draws, seed=seed, costs=rand_costs, funding_multiplier=m)
            ev_m, sdd_m, _sstats_m, n_sized_m = evaluate_set(kept_m, rand_m)
            key = "%.1fx" % m
            stress[key] = {"funding_multiplier": m, "evaluation": ev_m, "random_test": rand_m,
                           "sized_max_drawdown": sdd_m, "sized_trades": n_sized_m, "counts_as_trial": False}
            R.append_trial_log({"candidate": "strategy1_breakout_retest_R%s" % r, "kind": "funding_stress",
                                "funding_multiplier": m, "counts_as_trial": False,
                                "n_trades": ev_m["n_trades"], "sharpe_per_trade": ev_m["sharpe_per_trade"],
                                "verdict": ev_m["verdict"]}, trial_log_path)
        rows = subperiod_blocks(kept, periods, 2)
        verdict_all = ev["verdict"] == "PASS" and all(v["evaluation"]["verdict"] == "PASS" for v in stress.values())
        out["targets"][r] = {"evaluation": ev, "sized_trades": n_sized, "sizing_stats": sstats, "sized_max_drawdown": sdd,
                             "by_regime": report_by_regime(kept), "blocks": rows, "block_rule": block_rule(rows) if rows else None,
                             "random_test": rand, "funding_stress": stress, "verdict_all_stress": "PASS" if verdict_all else "FAIL",
                             "note": "random-signal gate wired from backtest/random_gate.py (matched null, PREREG 10.4); "
                                     "a target passes only if the base and every funding stress pass"}
        out["targets"][r]["per_period"] = _per_period_stats(kept, periods)
    out["correlation"] = correlation_matrix({"R%s" % r: daily_pnl_series(k) for r, k in per_trial.items()})
    out["funding_stress"] = [float(m) for m in funding_stress]
    out["verdict_rule"] = "a target passes only if the 1x base and every funding stress pass (PREREG 10.8)"
    out["wording"] = "passed pre-registered gates, not yet proven" if any(v["verdict_all_stress"] == "PASS" for v in out["targets"].values()) else "did not pass the pre-registered gates"
    return out
