# Code changelog (after the prereg-v1.5-code tag)

Every entry states what changed, why, what proves it, and whether it can affect a result.
No real-data run exists at any of these entries, so no trial is added to N by any of them.

## 2026-12-04 22:38 EET — random-signal gate wired, shared trade simulator, demo shell

**Why.** The owner's answers on the run plan (relayed by main at 22:29 EET): build the random-signal
gate first, 1x/3x funding repeats are stress tests and not trials, and the demo shell with fabricated
signals labelled `تجريبي` is allowed. Appendix A addendum 1 records the decisions.

**Changed**

| file | change |
|---|---|
| `backtest/runner.py` | entry, exit and cost path split into `_window`, `entry_fill`, `simulate_exit`, `exit_fill`, `trade_record`; `run_backtest` now calls them. `random_signal_test` delegates to the new module. |
| `backtest/random_gate.py` | **new.** Matched random-entry null: same trade count per symbol and period, same side mix and geometry distribution, random timing, one position per symbol, identical costs. Returns p plus the null's Sharpe summary and the matching checks. |
| `backtest/pipeline.py` | the random-signal gate is computed per target R and passed into `R.evaluate`; `random_draws` / `random_seed` parameters added. |
| `tests/test_random_gate.py` | **new.** 15 tests. |
| `tests/test_pipeline.py` | the end-to-end test now asserts the random gate reports a real p-value instead of failing by default. |
| `app/` | **new.** Arabic-only demo shell (thin viewer), data contract, the double lock, 8 lock tests, draft (untested) Capacitor workflow. |

**Proof**

- The refactor is behaviour-preserving: `tests/golden_runner_trades.json`, produced by the earlier
  slow version, still matches bit for bit.
- Full suite: 188 tests pass, including the 15 new random-gate tests.
- The gate at realistic scale: 443 real trades, 1000 replications, 31 s (synthetic candles).

**Effect on the frozen document.** None. `PREREGISTRATION_v1.5_FROZEN.md` is untouched and its hash
still matches the tag. The gate's p threshold (0.05) and draw count (1000) are `[CHOICE]` values
recorded in Appendix A addendum 1 before any run.

**Not done.** No real-data run. No APK. Arm B (15m) not implemented. Assumed-funding 1x/3x stress
runs are not wired yet.
