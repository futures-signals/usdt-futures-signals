# Code changelog (after the prereg-v1.5-code tag)

Every entry states what changed, why, what proves it, and whether it can affect a result.
No real-data run exists at any of these entries, so no trial is added to N by any of them.

## 2026-12-05 00:14 EET — two more dispatch failures found before the download, and a preflight that spends no dispatch

**Why.** The fetch crash in run 47424564628 was not the only thing standing between the run and a result. Two
more would have failed after a second ~63-minute download, both code, neither data:

1. **Symbol spelling.** `symbols.txt` was read as `BTCUSDT`, but the candle and tick-size keys were written in
   whatever spelling the file carried. A file in the `-USDT-SWAP` form would have written `BTC-USDT-SWAP` keys
   and then aborted with "no tick size for: ..." after the download, because `load_candles` needs `BTCUSDT`.
2. **Dirty tree.** `check_commit` counted untracked files as dirt, and `fetch` writes `data/okx/*.json` into the
   checkout, so the `run` step would have refused with "working tree is dirty" after the download.

**Changed**

| file | change |
|---|---|
| `tools/run_okx_run.py` | `tick_map_from_instruments` replaces the inline tick loop (accepts the list the API really returns and a wrapped dict); `canonical_symbols` reduces every accepted spelling to one key and refuses a bad symbol before any download; `check_commit` ignores untracked files (`--untracked-files=no`) and pins the input files by SHA-256 in `meta.input_files`; `fetch` prints the incomplete symbols. |
| `tools/preflight.py` | **new.** Applies the pipeline's own `BLOCKING` set to the fetched files, per symbol, and exits non-zero if the run would abort at its integrity step. Nothing is evaluated and no number is produced. |
| `backtest/pipeline.py` | `data_quality` in `results.json` (symbols with gaps, total, worst and where) for information only. **PREREG 18.9 is unchanged: a gap beyond 2 bars still blocks.** |
| `.gitignore` | `data/okx/`, `runs/`. |
| `tests/test_data_quality.py` | **new, 12 tests.** Gap beyond 2 bars blocks; structural problems still block; a symbol that lists after the window, one entirely before it and an empty one do not stop the run; tick map both shapes; canonical spelling; a bad symbol refused before download; untracked data files not dirty while a modified tracked file is; input hashing; preflight pass/fail on clean data, a duplicate bar, a gap, and a missing BTCUSDT or tick size. |
| `tests/test_run_entry.py` | the two real-shape tests from `73758f1` are kept (`test_fetch_accepts_the_real_get_instruments_shape`, `test_cmd_run_reads_what_cmd_fetch_wrote`); `test_dirty_tree_is_refused` now dirties a tracked file, since untracked files are inputs. |
| `.github/workflows/tests.yml` | runs `tests.test_data_quality`. |

**Supersedes** `73758f1`'s one-line tick fix, which is replaced by `tick_map_from_instruments`. Its tests stay.
**Addendum 2 A.17.3 is withdrawn:** the gap amendment is not made. The gap diagnostic found zero gaps of any size
in all 30 symbols (candle file SHA-256 `2c0efe27...9c9d`), so 18.9 stands as frozen and no rule was changed.

**Proof.** 260 python tests pass by discovery; the two touched modules run 28. `tools/preflight.py` run on the
fetched candles: 30 symbols, no blocking problem.

**Effect on the frozen document.** None. `PREREGISTRATION_v1.5_FROZEN.md` and both tags are untouched.

**Not done.** No run result exists. The run is dispatched again on the commit that carries this.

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
