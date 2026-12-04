# Code changelog (after the prereg-v1.5-code tag)

Every entry states what changed, why, what proves it, and whether it can affect a result.
No real-data run exists at any of these entries, so no trial is added to N by any of them.

## 2026-12-05 00:08 EET — fetch crashed building the tick-size map (fixed, now tested)

**Why.** Run 47424564628 on commit `e4da8a1` downloaded all 30 symbols — every one complete, 0 gaps — and then
died after the last one, in `tools/run_okx_run.py` line 255: `for item in instruments.get("data", []):`,
`AttributeError: 'list' object has no attribute 'get'`. `data/okx_client.get_instruments()` already returns the
data list itself (`return data.get("data", [])`), so the caller was wrong. Not a data problem and not an OKX
problem: the download had finished before the crash.

**Changed**

| file | change |
|---|---|
| `tools/run_okx_run.py` | the tick-size loop takes the list directly and unwraps only if a dict comes back. |
| `tests/test_run_entry.py` | **two new tests.** `test_fetch_accepts_the_real_get_instruments_shape` stubs `get_instruments` with the shape it really returns, a list — the earlier hand test stubbed `{"data": [...]}`, which agreed with the bug and hid it. `test_cmd_run_reads_what_cmd_fetch_wrote` runs `cmd_fetch` with stubs, then feeds the exact files it wrote into `cmd_run` and checks `results.json`, `summary.md`, `survivorship.json`, `trial_log.json` and the ledger entry. |

**Proof.** `tests/test_run_entry.py`: 14 tests pass, including the two new ones. The fetch-to-run handoff is now a
test, not an inspection.

**Effect on the frozen document.** None. No addendum change: the failure was code, after the data was fetched,
and no evaluation ran.

**Not done.** No run result exists. The run is dispatched again on the commit that carries this fix.

## 2026-12-04 22:50 EET — assumed-funding stress runs wired, run entry point and ledger

**Why.** The owner approved the real-data run and asked for the 1x/3x funding stress runs to be wired first
(relayed by main 22:41 EET). Appendix A addendum 2 records the authorisation, the threshold (p < 0.05 with
0.0167 shown beside it), and the stress rule.

**Changed**

| file | change |
|---|---|
| `backtest/runner.py` | `scale_assumed_funding(trades, multiplier)`: cost stress on assumed funding only, real-funded trades untouched, `net_return` rebuilt from gross and fees. |
| `backtest/pipeline.py` | `funding_stress=(1.0, 3.0)`: the base is evaluated as before, then each stress multiplier is evaluated on the same trades with the random null stressed identically. Stress results are logged with `counts_as_trial: false` and never enter N. `verdict_all_stress` requires the base and every stress to pass. |
| `backtest/random_gate.py` | `funding_multiplier` parameter: the same multiplier is applied to the real arm and to every null replication. |
| `tools/run_okx_run.py` | **new.** `fetch` (OKX candles + tick sizes) and `run` (frozen pipeline, results, summary, ledger). Refuses without the owner's go, without a commit, on a dirty tree, on a commit that does not match HEAD, on a wrong judgment year, on a second completed 2025 run, and on a failing integrity check. |
| `tests/test_funding_stress.py` | **new.** 5 tests, including equality with a real 3x re-run. |
| `tests/test_run_entry.py` | **new.** 11 tests, guards plus an end-to-end synthetic run. |
| `tests/test_pipeline.py` | asserts the stress entries exist, are marked not-trials, never improve total net, and do not change N. |
| `tests/test_random_gate.py` | asserts the funding multiplier stresses both arms. |

**Reconciled with the repo commit 822ae84.** Removed `backtest/_new_block.py` (scratch), removed
`funding_cost` / `SETTLEMENT_HOURS_UTC` and `TestFundingCost` from `data/okx_client.py` and its test
(`data/funding.py` is the single implementation), and dropped the old v1.0 `docs/PREREGISTRATION.md`.

**Proof.** Full suite 192 tests pass. No real-data run exists.

**Effect on N.** None. Stress runs are not trials.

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

## 2026-12-04 22:51 - survivorship log and coverage on the run path

PREREG 6 requires a survivorship log for every coin in the available data. The scan existed inside
`build_universe_history` and was tested, but no run called it, so a real run would have produced no log.
`data/universe_pit.survivorship_log` is now the single implementation (called by `build_universe_history` and
by `run_pipeline`); `results.json` carries `survivorship` and `coverage`; `tools/run_okx_run.py` writes
`survivorship.json` and a coverage table in `summary.md` with first/last candle per symbol, candles inside the
judgment year, late listings, early endings, and the count of universe skips. New end-to-end test with a symbol
that lists inside the judgment year. 193 python tests, 8 node tests.

## 2026-12-04 22:58 - per-window drawdown (PREREG 13 item 8)

PREREG 13 requires the max drawdown of each walk-forward window; the run reported only the worst window.
`run_pipeline` now records `per_period` (n, net, mean, win rate, max drawdown) per target and `summary.md`
prints a "Drawdown by walk-forward window" section. No gate value changes; this is reporting only.
193 python tests, 8 node tests.
