# Appendix A, addendum 2 — run authorised, threshold fixed, funding stress wired

Second addendum to Appendix A of `PREREGISTRATION_v1.5_FROZEN.md` (SHA-256 `0ad56738…905e`, tag `prereg-v1.5`).
Addendum 1 (`PREREG_v1.5_APPENDIX_A_ADDENDUM_1.md`, SHA-256 `b7005e7f…229a`) is unchanged; this file adds to it.
Written 2026-12-04, 22:50 EET. Carries its own `.sha256`.

Source of the decisions: the owner's answer relayed by main at 22:41 EET on 2026-12-04 — "choose yourself,
best for the app, and use the stress method" — plus the conditions main attached to the go.

Labels: **[OWNER]** the owner's decision · **[CHOICE]** a number the project picked · **[RULE]** follows
from the frozen document · **[TESTED]** checked by a test in this repo · **[OPEN]** still needs a decision.

## A.10 The real-data run is authorised

**A.10.1 [OWNER]** The real-data run is approved on the plan in A.1 to A.3: OKX 1H, the 30-swap pool,
strategy 1 long only in `TREND_UP`, regime variant `v2_inputs_based`, targets 1.5R / 2R / 3R as three
trials, Arm A, judgment year 2025.

**A.10.2 [OWNER, conditions]** The run happens only after (a) the tree carrying the funding-stress wiring
is committed, (b) CI is green on that commit, and (c) the exact commit hash the run uses is recorded in
the run ledger and in the results. **One run only on the judgment year.** A second completed run on 2025
is refused by the ledger, not by memory.

**A.10.3 [RULE]** Commit `822ae84d96619bd2fc72a3bb5022d36b4bab7d0c` does not carry the funding-stress
wiring, so the run must use a later commit that does. The hash is recorded when that commit exists; it is
not filled in here.

## A.11 Gate threshold — fixed

**A.11.1 [OWNER]** The pass threshold is **p < 0.05** for both the bootstrap test and the random-signal
test. The stricter Bonferroni reading **0.05 / N = 0.0167** for N = 3 is reported **beside** the p-value
as information and is not a second gate. This closes the choice left open in addendum 1, A.7.3.

**A.11.2 [RULE]** Moving either number after a result is seen is a new version of the pre-registration and
a new trial, never a silent change.

## A.12 Assumed-funding stress runs are included

**A.12.1 [OWNER]** The 1x and 3x assumed-funding runs are part of the run, not an optional extra.

**A.12.2 [RULE]** They are stress runs on the same configuration: logged with `counts_as_trial: false`,
never added to N, and never used to change a parameter. This is A.6.1 applied in code.

**A.12.3 [RULE]** The 3x stress is applied to **both** arms of every test, the real trades and the random
null, so the comparison stays like for like. A target counts as passing only if the 1x base **and** every
stress pass (PREREG 10.8: no accept or reject decision on assumed-funding numbers without the sensitivity).

**A.12.4 [TESTED]** `R.scale_assumed_funding` is not an approximation: a test re-runs the same signals at
the 3x assumed rate and asserts the stressed trades match it trade by trade on funding cost and net return.
Real-funded trades are untouched by the stress. Five tests cover it, plus one asserting the random gate
stresses the real and the null arm together.

## A.13 Run mechanics

**A.13.1 [RULE]** One entry point, `tools/run_okx_run.py`, in two separate steps: `fetch` downloads OKX 1H
candles and tick sizes (network only, produces no result), and `run` executes the frozen pipeline on those
files and writes the result.

**A.13.2 [RULE]** The `run` step refuses when: `--confirm-owner-go` is absent; `--commit` is absent; the
checkout is dirty; `--commit` does not match git HEAD; the judgment year is not 2025; a completed run
already exists for 2025; the data-integrity check fails. It records the commit, the git HEAD, the run id,
the trial count and the per-target verdicts in an append-only ledger.

**A.13.3 [TESTED]** 11 tests: every refusal above, plus an end-to-end synthetic run that writes
`results.json`, `summary.md`, the trial log and the ledger, and then refuses a second run on 2025.

**A.13.4 [RULE]** Output of a run: `results.json` (full gate tables at 1x and 3x), `summary.md` (the
report items of PREREG 13), `trial_log.json` (trials and stress runs, separated), and the ledger entry.

## A.14 Still open

**A.14.1 [CLOSED 2026-12-04 22:48, list supplied by the GitHub agent]** The **30-symbol pool**. The list
matches the file the regime report was built from (SHA-256 `a5030ae1...6dc6942`, reproducing the report's
60,459 hours), and it is recorded here so the run is reproducible:
BTC ETH ZEC SOL HYPE XRP STRK DOGE NEAR PEPE TRUMP RIVER UNI BNB SUI WLD BTW PUMP ENA ALGO FIL LINK LTC ADA
BCH LIT PIEVERSE ARB WLFI AAVE, all `-USDT-SWAP`.

**A.14.1a [RULE]** The list is a **candidate set, not the universe**. The universe at each decision time is
rebuilt from the last 24 closed candles by PREREG 4 (turnover at or above $60M, at most 2 missing candles),
so a coin that lists in 2024 cannot be traded before it lists and has a turnover history: it is excluded with
reason `missing_candles` and those skips are counted as `rejected_not_in_universe`. There is therefore no
look-ahead from the newer listings in the list.

**A.14.1b [DISCLOSED LIMIT]** The bias that remains runs the other way: coins that were liquid in 2020-2025 and
are delisted now (FTT, SRM, LUNA and others) return no candles from OKX and are absent from the candidate set
entirely. This is PREREG 6, it is optimistic and unbounded, and it cannot be fixed by adding symbols. It is
disclosed in the run report and is the reason a PASS here reads as "passed pre-registered gates, not yet
proven" (18.11) rather than as evidence for live deployment. The Binance archive cross-check (20.2, 20.3) is
the only route to measuring it, and it runs after the OKX result exists.

**A.14.1c [CHOICE, mine, open to the owner]** The list is not changed before the run. Re-picking it now would
move the breadth series the 7.1 thresholds were calibrated on, so the frozen thresholds would no longer apply,
and any re-pick today would itself be a second selection made with knowledge of 2025. Keeping the list and
disclosing the bias is the cleaner option.

**A.14.2 [OPEN]** The paper-trading phase (18.4) and the app's APK build (A.8.9). Neither is started.
No number from the run may appear in the app before the paper phase (A.5).

## A.15 Survivorship log and coverage wired into the run (2026-12-04 22:51)

**A.15.1 [VERIFIED, gap found and closed]** PREREG 6 requires a survivorship log for every coin in the available
data. `data/universe_pit.build_universe_history` produced one and was tested, but nothing called it on the run
path, so a real run would not have written the log. Now: the scan is its own function
(`survivorship_log`), `build_universe_history` calls it (one implementation), and `run_pipeline` puts
`survivorship` and `coverage` into `results.json`. `tools/run_okx_run.py` writes `survivorship.json` and adds a
coverage table to `summary.md`: first and last candle per symbol, candles inside the judgment year, symbols that
listed after history start, symbols whose data ended before history end, and the count of signals skipped
because the symbol was outside the point-in-time universe. 193 python tests and 8 node tests pass, including a
new end-to-end test where a symbol lists inside the judgment year.

**A.15.2 [RULE]** The run commit must contain A.15.1. Commit `271f595bdc47af1fcfb64d64376fe4cefc5788b5`
(run 47422044020) carries the funding stress wiring but not this, so the run uses the next commit and records
its hash.

## A.16 Per-window drawdown (2026-12-04 22:58)

**A.16.1 [VERIFIED, gap found]** PREREG 13 item 8 asks for the max drawdown of **each** walk-forward window. The
run recorded only the worst window (the gate value) plus the 6-block split, which carries no drawdown. Added:
`per_period` per target in `results.json` (n, net, mean, win rate, max drawdown) and a "Drawdown by walk-forward
window" section in `summary.md`. Reporting only, no gate changes, 193 python tests pass.

**A.16.2 [RULE]** A run whose output lacks A.16.1 cannot satisfy PREREG 13 item 8 and must say so in the report
("worst window only, per-window drawdowns not recorded in this run") rather than quietly drop the item.

## A.17 The first dispatch failed: three real-API assumptions, and one rule that needs the owner (2026-12-05 00:10)

**A.17.1 [FIX, verified by test]** `cmd_fetch` read the instrument list as `instruments.get("data")`, but
`okx_client.get_instruments` already unwraps `.data` and returns a **list**. Data had downloaded; the tick-size
map then crashed. Fixed by `tick_map_from_instruments`, which accepts either shape, and by
`canonical_symbols`, which reduces every accepted spelling (`BTCUSDT`, `btc-usdt-swap`, `BTC-USDT-SWAP`) to the
one key used in `candles.json`, in `tick_sizes.json` and by `load_candles` (which requires `BTCUSDT`). Without
the second fix, a symbols file written in the `-USDT-SWAP` form would have produced candles under that name and
then failed with "no tick size for: ..." after the download.

**A.17.2 [FIX, verified by test]** `check_commit` treated untracked files as a dirty tree. `fetch` writes
`data/okx/*.json` into the checkout, so the run step would have refused with "working tree is dirty" after the
download. Untracked files are now inputs, not dirt; a modified **tracked** file still blocks. A `.gitignore`
covers `data/okx/` and `runs/`. The input files are pinned instead by SHA-256 in `meta.input_files`.

**A.17.3 [WITHDRAWN 2026-12-05 00:12, no amendment]** The gap amendment is withdrawn. The diagnostic on the
fetched candles found **zero gaps of any size in all 30 symbols** (candle file SHA-256 `2c0efe27...9c9d`, fetched
2026-12-04), and the failed run's own fetch also reported 0 gaps. PREREG 18.9 therefore stands exactly as frozen:
a gap beyond 2 bars still blocks the run. No rule was changed. The run still reports `data_quality` (symbols with
gaps, total, worst and where) for information, and `tools/preflight.py` applies the pipeline's own blocking set to
the fetched files before a dispatch is spent.

**A.17.4 [DISCLOSED LIMIT]** With gaps, indicators are computed on **bars**, not clock hours: "EMA50" is 50
candles, which after a hole spans more than 50 hours. The report must say so; nothing is resampled or filled.

**A.17.5 [VERIFIED by test]** Ragged data is handled end to end: a symbol that lists mid-run, a symbol whose data
ends early, and a symbol with a 40-hour hole all run through the pipeline without error, with the hole recorded
and the late listing in the survivorship log.

**A.17.6 [VERIFIED from code and by test, 2026-12-05 00:13]** No rule enforces a minimum bar count per
walk-forward window. `data/integrity.check_candles` checks per-bar sanity and gaps only, never a count.
`backtest/runner.run_walk_forward` skips a symbol for a period when the period holds no candle at or after its
start, or the window is empty; it never refuses the run. A trade needs 6 prior candles with turnover to price
slippage (17.7) and is skipped and counted otherwise. So a coin with a short history simply trades from the
moment it has data: BTWUSDT (1,037 bars from 2026-10-22) has **no candles inside the run window at all** and
therefore contributes zero trades and cannot affect any gate; it appears in the coverage table and in the
survivorship log as `listed_after_history_start`. Tested end to end with an empty symbol, a symbol entirely
after the window and a symbol entirely before it: the run completes.
