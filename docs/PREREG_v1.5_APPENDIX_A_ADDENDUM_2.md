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

**A.14.1 [OPEN]** The **30-symbol pool**. The run needs the same pool that the regime report used
(PREREG 7.1: 30 swaps, 2020 to Dec 2026). The list has to come from the repository as it stands, not be
re-chosen now: choosing coins today by 2026 turnover would be look-ahead and would also change the breadth
series the regime table was frozen with.

**A.14.2 [OPEN]** The paper-trading phase (18.4) and the app's APK build (A.8.9). Neither is started.
No number from the run may appear in the app before the paper phase (A.5).
