# Code changelog (after the prereg-v1.5-code tag)

Every entry states what changed, why, what proves it, and whether it can affect a result.
No real-data run exists at any of these entries, so no trial is added to N by any of them.

## 2026-12-04 22:56 EET — pool file in the tool's key form, one-time run workflow (working agent)

**Why.** Two gaps between the run entry point and a run that can actually start. First, `data/okx/symbols.txt`
was written in `-USDT-SWAP` form as addendum 2 records the pool, but `cmd_fetch` keys the candle map by the
literal line and the tick-size map by `from_okx_symbol` (`BTCUSDT`), so its own "no tick size for" check
aborted the fetch before writing anything. Second, nothing in the repo could execute the run end to end.

**Changed**

| file | change |
|---|---|
| `data/okx/symbols.txt` | same 30 coins, same order, now `BTCUSDT`-style (the form `to_okx_symbol` accepts and `from_okx_symbol` returns). |
| `.github/workflows/one-time-real-run.yml` | **new.** `workflow_dispatch` only. Requires the input `OWNER-GO`, verifies the frozen document, both addenda and the manifest, fetches into the runner's temp directory so the tree stays clean, runs with `--commit $GITHUB_SHA --confirm-owner-go`, commits `runs/ledger.json` back to the branch so the one-run guard survives, and uploads the four output files as an artifact. No secrets. |

**Proof.** The fetch handoff was checked with the two network calls stubbed: with the old file, `cmd_fetch`
raised `GuardError: no tick size for: …` for all 30 symbols; with the new file it returns 0 and the candle and
tick-size maps have the same 30 keys. `to_okx_symbol`/`from_okx_symbol` round-trip for every line. The workflow
parses as YAML and is manual-only. The suite is unchanged and green.

**Effect on the frozen document.** None. The pool is the same 30 coins in the same order; only the spelling of
each line changed, from the instrument id to the key form the code uses.

**Not done.** The run is not dispatched. No fetch, no pipeline execution, no result.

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
