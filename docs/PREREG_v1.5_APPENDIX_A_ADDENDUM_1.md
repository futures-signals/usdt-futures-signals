# Appendix A, addendum 1 — owner decisions on the run plan and the app

Addendum to **Appendix A** of `PREREGISTRATION_v1.5_FROZEN.md` (SHA-256 `0ad567382122533ea9860e627788e2c5309b098d1b54b4da80048e500817905e`,
git tag `prereg-v1.5`). Section 14 and Appendix A ask for any confirmation of the run plan to be
recorded as an addendum with its own hash. This is that addendum, and it carries its own `.sha256` file.

Written: 2026-12-04, 22:38 EET.
Source of the decisions: the owner's answers, relayed to the working agent by main at 22:29 EET on
2026-12-04. The owner's own words were "choose yourself" plus five short picks; what is written below
is the picks as relayed, not an inference of mine.

Labels: **[OWNER]** the owner's decision · **[CHOICE]** a number the project picked, not a fact ·
**[RULE]** follows from the frozen document · **[OPEN]** still needs the owner.

## A.6 Run plan — answered

**A.6.1 [OWNER]** The assumed-funding repeats at 1x and 3x are **cost stress tests on the same
configuration**. They are logged as stress runs and are **not** added to N. N counts strategy
configurations, so for the first run N stays 3 (targets 1.5R, 2R, 3R), and `var_sr` for the Deflated
Sharpe is measured across those 3 trials only. This closes the open question in A.4.

**A.6.2 [OWNER]** The random-signal gate is built and tested **before** the run, not after. Status of
that work is in A.7.

**A.6.3 [OWNER]** The run plan as written in A.1 to A.3 is accepted, unchanged: OKX 1H candles, the
30-swap pool; strategy 1 (breakout and retest, 1H-only, long only, `TREND_UP` regime required) with
regime variant `v2_inputs_based`; targets 1.5R, 2R and 3R as three separate trials; Arm A only; periods
tune 2021-01-01 to 2024-01-01, validation 2024, judgment 2025 (UTC); 2020 warm-up only; 2026 in no
period. The short side is not in this run.

**A.6.4 [OPEN]** **The run itself is not yet authorised.** The owner accepted the plan; the explicit
go for the real-data run is still pending, and it is the owner's to give. Until it arrives: no
real-data run, and no number from any run appears in the app.

## A.7 What the random-signal gate now is

**[RULE, from 10.4]** Section 10.4 requires "the same trade count, same holding distribution, and same
costs". The gate is now built exactly that way:

- **A.7.1** The null is matched to the real result: the same number of trades per symbol and per
  period; the same side mix and the same stop-distance / target-R distribution, drawn from the real
  trades of that same symbol and period; random entry timing inside the same candle window the real
  run used; one open trade per symbol at a time, like the real position lock; and the same
  entry, exit, slippage, fee and funding functions as the real arm (`backtest/runner.py`), so costs
  cannot differ between the two arms.
- **A.7.2 [CHOICE]** 1000 null replications, fixed seed `20261204`. p is one-sided with the +1
  correction, so the smallest p it can report is 1/1001 = 0.000999.
- **A.7.3 [CHOICE]** The pass threshold is **p < 0.05**. The frozen document fixes no number in 10.4
  ("the strategy must beat random signals"), so this is a choice and it is recorded here before any
  run. A stricter Bonferroni reading (0.05 / N, N = 3, so 0.0167) is reported next to it as
  information and does not change the gate. Making the stricter number the gate is a decision to take
  before the run, never after a result is seen.
- **A.7.4 [RULE]** A missing or uncomputed random test fails the gate. It cannot pass by default.
- **A.7.5 [TESTED on synthetic data only]** The gate is wired into `backtest/pipeline.py` for every
  target R and feeds the gate table in `R.evaluate`. 15 dedicated tests plus a pipeline end-to-end
  test cover: matched count, matched composition, matched geometry, non-overlap, entry always at a
  real bar open, identical costs, holding-distribution closeness, seed determinism, a strategy whose
  timing carries information beating the null at the smallest possible p, a random strategy not
  beating it, and the threshold wiring.
- **A.7.6 [GUESS]** Cost: 1000 replications over 443 real trades took 31 s on synthetic candles of the
  same length as one symbol-period. The full run's cost scales with the real trade count and will be
  reported when it runs.

## A.8 App decisions

- **A.8.1 [OWNER]** Name: **إشارة**.
- **A.8.2 [OWNER]** Arabic only. No English in the interface.
- **A.8.3 [OWNER]** Manual refresh now. A Telegram bot for alerts comes later; it is not built and is
  not in this version.
- **A.8.4 [OWNER]** Android 8.0 or newer.
- **A.8.5 [OWNER]** A demo shell with fabricated signals, each labelled **تجريبي**, is allowed now.
- **A.8.6 [RULE]** No live signal before the gates pass. The engine writes the mode, and the app
  refuses to render a live signal unless the status says `mode = live` **and** `gates_passed = true`
  **and** `live_enabled = true`, and the signal itself is a live one. `mode = live` with the lock not
  open shows a `مقفل` banner and no signals at all; an unknown status shows nothing.
- **A.8.7 [RULE]** No execution, no exchange account, no keys, no order button in the app. The paper
  phase (18.4) comes only after the backtest gates.
- **A.8.8 [TESTED]** The demo shell has four screens (signals, paper, proof, about), a status banner,
  a `تجريبي` badge on every card, a manual refresh, and the gate table showing `—` / `لم تُشغّل` for
  every value. The lock is covered by 8 tests, and the rendered screens were checked visually.
- **A.8.9 [OPEN, GUESS]** The APK itself. What exists today is a web page that runs in a browser. The
  Capacitor build for GitHub Actions is a **draft that has never run**; wrapping the shell into an
  installable APK is the next step and is not proven.

## A.9 Labelling of this addendum

- **A.9.1 [RULE]** A.5 of the frozen Appendix A stands: no number from the run appears in the app
  before the paper phase. The demo signals are fabricated, not run output, and each one carries the
  `تجريبي` badge plus a banner that says so.
- **A.9.2 [RULE]** `PREREGISTRATION_v1.5_FROZEN.md` is unchanged; its hash still matches the tag
  `prereg-v1.5`. This addendum is a separate file with its own hash.
- **A.9.3 [RULE]** Code changed after the `prereg-v1.5-code` tag: `backtest/runner.py` (the entry,
  exit and cost path split into shared functions; behaviour bit-identical against the golden trade
  file), `backtest/random_gate.py` (new), `backtest/pipeline.py` (gate wired), and tests. No result
  exists under either version, so no trial is added and N is unchanged.
