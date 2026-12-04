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
from strategies.breakout_retest import BreakoutRetestLong

HOUR_MS = 3600 * 1000
BLOCKING = {"duplicate", "out_of_order", "misaligned", "non_positive_price", "impossible_ohlc", "negative_volume", "bad_confirm", "bad_length", "unparsable", "gap"}

class IntegrityError(Exception):
    pass

def run_pipeline(candles_by_symbol, tick_size_by_symbol, trial_log_path, periods=None, targets=(1.5, 2.0, 3.0),
                 n_prior_trials=0, settlements_by_symbol=None, allow_real_run=False, btc_symbol="BTCUSDT",
                 warmup_hours=240, embargo_hours=24, bootstrap_iter=2000, regime_variant="v2_inputs_based", require_regime="TREND_UP",
                 random_draws=None, random_seed=None):
    if not allow_real_run:
        raise PermissionError("allow_real_run is False: no real-data run before the owner approves (PREREG 18.14)")
    periods = periods or R.PERIODS
    # 1. integrity (blocking)
    problems = {s: check_candles(cs) for s, cs in candles_by_symbol.items()}
    bad = {s: p for s, p in problems.items() if any(x["kind"] in BLOCKING for x in p)}
    if bad:
        raise IntegrityError({s: p[:5] for s, p in bad.items()})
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
    for r, kept in per_trial.items():
        boot = R.bootstrap_mean_zero([t["net_return"] for t in kept], n_iter=bootstrap_iter) if len(kept) >= 2 else None
        rand = random_gate.random_signal_gate(
            kept, windows,
            n_random=random_gate.DEFAULT_DRAWS if random_draws is None else random_draws,
            seed=random_gate.DEFAULT_SEED if random_seed is None else random_seed,
            costs=rand_costs,
        )
        ev = R.evaluate(kept, n_trials=n_total, bootstrap=boot, random_test=rand, var_sr=var_sr)
        sized, sstats = apply_sizing(kept)
        sdd = sized_max_drawdown(sized)
        # replace the full-size drawdown gate by the sized one (PREREG 18.3)
        g = ev["gates"]["max_drawdown"]; g["value"] = sdd; g["passed"] = sdd < 0.25
        g["reason"] = "sized max drawdown (worst period) %.4f, need < 0.25" % sdd
        ev["verdict"] = "PASS" if all(x["passed"] for x in ev["gates"].values()) else "FAIL"
        rows = subperiod_blocks(kept, periods, 2)
        out["targets"][r] = {"evaluation": ev, "sized_trades": len(sized), "sizing_stats": sstats, "sized_max_drawdown": sdd,
                             "by_regime": report_by_regime(kept), "blocks": rows, "block_rule": block_rule(rows) if rows else None,
                             "random_test": rand,
                             "note": "random-signal gate wired from backtest/random_gate.py (matched null, PREREG 10.4)"}
    out["correlation"] = correlation_matrix({"R%s" % r: daily_pnl_series(k) for r, k in per_trial.items()})
    out["wording"] = "passed pre-registered gates, not yet proven" if any(v["evaluation"]["verdict"] == "PASS" for v in out["targets"].values()) else "did not pass the pre-registered gates"
    return out
