PREREGISTRATION.md — v1.5 (FROZEN 2026-12-04 18:17 EET by owner approval; see section 14 and 21)
1. Purpose

This document pre-registers the design, data, costs, gates, and decision rules for the USDT perpetual futures recommendation app before any strategy is accepted.

No strategy enters the app unless it passes every gate in this document.

No displayed number in the app may come from a source other than a real backtest on real data, run under the rules in this document.

No profit is promised. No result is guaranteed.

2. Product scope
Mobile app, Android 64-bit.
Recommendations only.
No order execution in v1.
No API keys on the phone in v1.
Each recommendation shows: direction, entry zone, stop, targets, confidence, and reason.
Fully free: no paid server, no paid API, no subscription.
Public repository accepted.
Language: Arabic, RTL.
3. Data source — OKX only
Primary and only backtest data source: OKX.
Bybit returns 403 from GitHub Actions.
Binance Futures returns 451 from GitHub Actions.
Both are therefore excluded. They are not used as fallback sources for backtest data.
Binance Spot is used only for candle verification, never as backtest data.
3.1 Candles
OKX history-candles endpoint.
Coverage: 2020 to present for 1H and 15m.
Limit: 100 candles per request.
Rate limit observed: about 20 requests per 2 seconds.
Filling 1H 2021–2025 requires about 438 requests.
Filling 15m 2021–2025 requires about 1750 requests.
One GitHub Actions run has a 15-minute limit, so 15m filling must be split across runs.
3.1b Binance archive (owner decision 2026-12-04 15:01 EET): Binance public archive data (data.binance.vision) is used for CONFIRMATION AND REPLICATION ONLY. OKX stays the primary and only source for the backtest result, the universe, the gates and the costs. A result that passes on OKX may be replicated on Binance data as a check; a result on Binance data alone never counts, and Binance data never replaces OKX candles. See section 20.
3.2 Candle field order — verified live

The OKX candle field order is:

Code
[ts, o, h, l, c, vol, volCcy, volCcyQuote, confirm]
Index 7 is volCcyQuote, in USDT.
Index 8 is confirm.
Only candles with confirm = 1 are used.
A candle with confirm = 0 is not closed and is never used.
A candle that starts at the decision time is not closed and is never used.
3.3 Decision times
Universe and signal decisions happen only at the close of a 1H candle.
A decision timestamp must be aligned exactly to the start of a 1H candle.
A decision timestamp that is not aligned to the start of an hour is rejected with a clear error.
There are no decisions in the middle of an hour.
4. Universe — point-in-time
4.1 Rule
The universe is rebuilt at every decision time, using only information available at that time.
No future information is used.
No instrument that lists later may appear earlier.
No instrument that is delisted later may be removed from earlier history.
4.2 Turnover rule

Turnover is defined as:

Turnover = sum of volCcyQuote over the last 24 closed 1H candles.

Last 24 closed candles means the candles starting at decision - 24h through decision - 1h.
It is not volCcy24h × last.
It is not a time window [decision - 24h, decision) when the decision is not on an hour boundary, because that window can include a partially closed candle and exclude the first fully closed candle.
Since decisions happen only on the hour, the two formulations agree at decision time. The candle-based rule is the canonical rule.
Verified difference: using volCcy24h × last instead of the 24-candle volCcyQuote sum differs by 0.9% to 26%.
4.3 Threshold
Minimum turnover: $60M over the last 24 closed 1H candles.
A coin below $60M is excluded from the universe at that decision time.
A coin at exactly $60M is included.
4.4 Missing candles
Up to 2 missing candles in the last 24 are allowed.
Turnover is then computed from the available candles in the window.
More than 2 missing candles excludes the coin at that decision time, with reason missing_candles.
Missing means: no confirmed closed candle for that hour in the window.
4.5 Scanner
Two-stage design.
Stage 1, scanner: all USDT perpetuals with 24h turnover at or above $60M.
Stage 2, trigger: signal on 1H, entry timing on 15m.
The app is not tied to one coin and not tied to one strategy.
Weights are fixed on Validation. Weights are not re-tuned on Judgment.
5. Funding
5.1 Published rate is per settlement period
The published OKX funding rate is per actual settlement period.
It is not a fixed 8h rate.
For a 4h coin such as AKE or GRAM, the published rate is for that 4h settlement.
OKX prints with a factor of 8 on N, meaning the rate is per settlement.
Trade funding cost = sum of the rates of the settlements actually crossed by the trade.
5.2 Settlement crossing rule

A settlement at time t is charged if and only if:

Code
entry_ts < t <= exit_ts
A settlement exactly at entry time is not charged.
A settlement exactly at exit time is charged.
Rationale: a trade that enters exactly at t was not open just before t, so it did not carry that settlement. A trade that exits exactly at t was open just before t, so it did carry that settlement.
5.3 Real settlement times — per coin
Real settlement times are read from funding-rate-history for each coin.
The settlement interval is not assumed fixed.
Supported intervals: 1, 2, 4, 8 hours.
The interval can escalate automatically: 8 → 4 → 2 → 1 hour when the rate touches the upper or lower cap.
The interval can change in the middle of a backtest, and even in the middle of a trade.
The funding calculation must therefore use the actual list of settlements for that coin, each with its own timestamp and its own per-settlement rate. It must not assume a fixed interval.
5.4 Historical funding coverage
funding-rate-history returns data only back to about 2026-09-02.
There is no historical funding for 2021–2025 from this endpoint.
All backtest trades before 2026-09-02 therefore use assumed funding.
5.5 Assumed funding — pre-registered
For trades without real funding history, a fixed assumed rate is used.
The assumed rate is pre-registered before testing and is not fitted to results.
Base assumed rate: fixed per-8h rate, recorded in the backtest configuration before the run.
Sensitivity: every result that uses assumed funding is reported at 1x and 3x the base assumed rate.
The assumed per-period rate is scaled by interval_hours / 8, so that the implied daily funding stays constant across intervals. Example: a base of 0.01% per 8h becomes 0.005% per 4h, 0.0025% per 2h, and 0.00125% per 1h.
This scaling applies only to the assumed path. The real path uses the published per-settlement rate with no scaling.
5.6 Funding source labelling
Every trade is labelled with funding_source:
real: the trade is fully covered by real settlement data.
assumed: the trade is not fully covered by real settlement data.
A trade that is only partly covered by real data is treated as fully assumed.
Rationale: mixing real rates for part of a trade and assumed rates for the rest hides how much the result depends on assumption. A binary label keeps the final report honest.
The final report must state the share of trades labelled assumed.
The final report must state the share of trades labelled real.
5.7 No decision on assumed funding alone
No accept or reject decision may be based on assumed-funding numbers alone without the sensitivity test.
A strategy that passes at 1x but fails at 3x is not accepted on the basis of the 1x result.
The sensitivity result must be reported alongside the base result.
6. Survivorship bias — declared limit
Permanently delisted contracts such as FTT and SRM return error 51001 and return no candles.
They cannot be recovered from OKX history.
They are therefore absent from backtest history.
This creates survivorship bias: the backtest universe contains only coins that survived long enough to still have data.
The bias is optimistic.
It is disclosed as a limit of the backtest. It is not corrected by inventing data.
The survivorship log must record, for each coin in the available data:
Whether it listed after history start.
Whether its data ended before history end.
A coin whose last candle closes exactly at history end is classified as present_at_history_end, not as ended early.
7. Regime engine
Regime first, then strategy.
7.1 Regime threshold decisions, made from INPUT distributions only (descriptive report on OKX 1H candles, 30 swaps, 2020 to Dec 2026, 60,459 hours; no strategy result was used) [CHOICE, owner approved 3:37 PM Dec 4 2026 as "slope option A, breadth option 1 plus 3"].
a) Unit [VERIFIED by test]: slope = (EMA50[i] - EMA50[i-20]) / (ATR14[i] x 20), in ATR per bar. There is no arithmetic bug. The draft value 0.8 would need the EMA to move 16 ATR in 20 hours. Measured BTC |slope|: p50 0.05, p90 0.13, p99 0.19; share of hours with slope at or above 0.8: 0.0%. With 0.8 the market regime was NO_TRADE 68.8% and RANGE 31.2%, TREND 0%. [INFERENCE, not a fact: the original author probably meant total change over 20 bars in ATR, where 0.8 is about p45 of |slope|.]
b) EMA_SLOPE_TREND = 0.10 ATR per bar [CHOICE]. Rule fixed in advance: "about the 90th percentile of the signed slope on the up side and the 10th on the down side" (measured signed p90 = 0.10, p10 = -0.09; 11.1% of hours at or above +0.10 and 7.7% at or below -0.10, 18.8% beyond in either direction, before ADX and breadth filters). The number follows from the percentile rule; it is not tuned further.
c) EMA_SLOPE_EXIT = 0.05 [CHOICE]. NOTE [VERIFIED by code search]: the classifier declares EMA_SLOPE_EXIT but never uses it; regime exits use the confirm-candle hysteresis only. This version does not implement a slope exit. The value is not part of any run and is not counted.
d) Breadth extreme-high rule (NO_TRADE above 85%) is REMOVED [CHOICE]. Reason: measured share of hours above 85 was 29.8% and 100% breadth is the strongest broad uptrend. Breadth is still a direction filter (TREND_UP needs above 60, TREND_DOWN below 40). The low extreme (below 20, 29.6% of hours) stays as in the draft [CHOICE, guess about capitulation risk]. [GUESS: market logic, not measured.]
e) Minimum breadth universe [CHOICE]: breadth is used only when at least 15 coins are in the top-20 universe at that hour; otherwise breadth is unknown and the classifier returns RANGE ("metric unknown"). Reason: 2020 to 2021 had only 5 to 14 coins, so breadth values were coarse and not comparable with later years.
f) In-sample caveat [DISCLOSED LIMIT]: the percentile came from the same 2020 to 2026 candles the backtest will use. It used inputs, not results, but it is still in-sample. Results must be read with this in mind. If 2020 to 2021 is excluded for universe size, the report must say so.
g) Nothing else in the classifier changes (ADX 25/20, ATR percentile 80, Bollinger 15, breadth 60/40, confirm candles). Maximum 8 tunable parameters still holds (values changed, none added).
No strategy runs outside its permitted regime.
Regimes: TREND_UP, TREND_DOWN, RANGE, NO_TRADE.
Maximum 8 tunable parameters for the regime classifier.
Bollinger and ATR thresholds are set by percentile, not by fixed absolute values.
Breadth is measured on the top 20 coins.
Funding is used for BTC and the top 10 coins.
All measures are computed from closed candle i-1, never from the current unclosed candle.
Hysteresis is applied so the regime does not flip on a single marginal candle.
The regime is rechecked every 15 minutes.
8. Candidate strategies
Candidate
	
Status
	
Rule


1
	
Test
	
Enters testing under the gates in Section 10.


2
	
Test
	
Enters testing under the gates in Section 10.


3
	
Test
	
Enters testing under the gates in Section 10. Not deleted by opinion.


4
	
Test
	
Enters testing under the gates in Section 10.


5
	
Test
	
Enters testing under the gates in Section 10.


6
	
Test
	
Enters testing under the gates in Section 10. Not deleted by opinion.


7
	
Deleted
	
Deleted by written pre-registered economic rationale. See Section 8.1.


8
	
Deleted
	
Deleted by written pre-registered economic rationale. See Section 8.1.


9
	
NOT TESTABLE — Paper only
	
See Section 8.2.

No candidate is deleted by opinion. Deletion requires either a pre-registered test gate failure or a written pre-registered economic rationale.

8.1 Candidates 7 and 8 — deleted, written rationale

Candidate 7 — Deleted. No testable edge can be stated without assuming a predictor that is not available at decision time from closed candles, turnover, regime, funding, or open interest as defined in this document. A strategy that cannot state its entry condition from available point-in-time data at decision time is not testable under the no-lookahead rule. It is therefore deleted before testing, rather than tested with a fitted proxy that would not match live behaviour.

Candidate 8 — Deleted. Its edge, as stated, requires persistent execution at a price that is not available at the decision close after costs and doubled slippage. The edge disappears once realistic execution cost is applied. Since execution cost is a pre-registered part of every gate, a candidate whose stated edge exists only before costs has no economic basis to test. It is therefore deleted before testing.

8.2 Candidate 9 — NOT TESTABLE, Paper only
Candidate 9 is Fade Funding / Open Interest.
Status: NOT TESTABLE.
Reason: it requires real historical funding. Real funding history from OKX starts only about 2026-09-02. There is no historical funding for 2021–2025 to test it on.
Assumed funding cannot be used to test Candidate 9, because funding is the signal itself, not just a cost. Testing a funding signal on assumed funding would test the assumption, not the signal.
Candidate 9 stays Paper only until about 12 months of real funding have been collected.
Paper only means: no backtest claim, no live signal, no displayed performance number.
After 12 months of real funding are collected, Candidate 9 may enter testing under the same gates as other candidates, with real funding only.
9. 15m side test — pre-registered
9.1 Question

Does 15m entry timing add value over entering at the next 1H open?

9.2 Design
Same 1H signal, same universe, same costs, same gates.
Arm A: enter at next 1H open.
Arm B: enter on 15m trigger within the same 1H window.
All other rules identical.
The comparison is pre-registered before either arm is run.
9.3 Deletion rule
If Arm B does not add value over Arm A under the gates in Section 10, the 15m trigger is deleted.
"Adds value" means: Arm B passes the same gates and improves net result after costs and doubled slippage by a margin that survives the bootstrap and random-signal tests. A marginal improvement that does not survive those tests does not count.
If the 15m trigger is deleted, the app uses Arm A only: signal on 1H, entry at next 1H open.
The 15m test is a side test. It does not change the 1H signal definition.
10. Acceptance gates

A strategy is accepted only if it passes all gates below. Failure on any gate is failure.

10.1 Trade count
At least 120 trades in total across the backtest.
At least 40 trades in Judgment.
Fewer trades means insufficient evidence. The strategy is not accepted with fewer trades.
10.2 Sharpe per trade
Sharpe per trade > 0.15.
Computed after costs and after doubled slippage.
Doubled slippage means: the slippage assumption used in the backtest is twice the base slippage estimate. A strategy that passes only at base slippage does not pass.
10.3 Bootstrap — mean-zero
Mean-zero bootstrap test is run.
The observed result must survive resampling under the null of zero mean.
A result that is explained by resampling noise does not pass.
10.4 Random-signal test
A random-signal test is run with the same trade count, same holding distribution, and same costs.
The strategy must beat random signals.
A strategy that does not beat random signals does not pass, even if its raw return is positive.
10.5 Deflated Sharpe Ratio
Deflated Sharpe Ratio > 0.95.
Computed with the existing code.
The Deflated Sharpe accounts for multiple testing across candidates. A strategy that looks good only because many candidates were tried does not pass.
10.6 Drawdown
Maximum drawdown < 25% in each walk-forward window.
A single window above 25% is failure, even if the overall backtest drawdown is below 25%.
10.7 Judgment profitability
The strategy must be profitable in Judgment.
Judgment is the held-out final stage. It is not used for tuning.
Profitability in Validation alone is not acceptance.
10.8 Costs
All gates are evaluated after:
Trading fees.
Funding, real where available, assumed with 1x and 3x sensitivity where not.
Doubled slippage.
No gate is evaluated on gross return.
11. Walk-forward
Validation is used to fix weights and parameters.
Judgment is held out and used only for the final acceptance check.
Weights fixed on Validation do not change in Judgment.
If a strategy fails in Judgment, the project stops for that strategy. It is not re-tuned on Judgment and re-tested as if Judgment were fresh.
12. Attempts counter

Every test run that uses the gates in Section 10 is counted. No run is hidden. No run is re-labelled as a "warm-up" after seeing its result.

Attempt
	
Date
	
Candidate
	
Stage
	
Result
	
Notes


—
	
—
	
—
	
—
	
—
	
No counted attempt yet under v1.2.

Rules for the counter:

Each counted attempt adds one row.
The row is added before the result is known, or immediately after the run, with the result as observed.
Failed attempts stay in the table. They are not deleted.
Re-running the same configuration after seeing a failure counts as a new attempt.
13. Reporting

The final report for any accepted strategy must include:

Universe definition and turnover rule used.
Data source: OKX only.
Number of trades, total and in Judgment.
Sharpe per trade after costs and doubled slippage.
Bootstrap result.
Random-signal result.
Deflated Sharpe Ratio.
Max drawdown in each walk-forward window.
Judgment profitability.
Funding source share: percentage of trades labelled real and percentage labelled assumed.
Assumed-funding sensitivity: results at 1x and 3x.
Survivorship limitation: FTT and SRM unavailable, error 51001, optimistic bias disclosed.
15m side-test result, if applicable.
14. Freeze
Code
Freeze: v1.5, 2026-12-04 18:17 EET.
Owner approval: the owner answered "جمد خلينا نشوف" ("freeze, let's see") at 18:17 EET to the question at 17:44 EET asking whether to freeze PREREG v1.5 with: the 15m margin (+0.10% per signal), the breadth definition (top 20 above EMA50, used only when the pool has 15 or more coins), trend slope 0.10 per bar, and reward:risk 1.5, 2 and 3 as separate trials. (An earlier "do not freeze" at 17:44:42 was superseded by this answer.)
What the freeze covers: this document as written, including section 21 (scope). What it does not cover: Appendix A in section 21 (run specification) until the owner confirms the run plan; any such confirmation is recorded as an addendum with its own hash.
The hash of this file is recorded outside the file (a file cannot contain its own hash): see PREREGISTRATION_v1.5_FROZEN.sha256 and the git tag prereg-v1.5.
Any change after this point is a new version (v1.6 or later) and every run under it is a new trial in the counter (section 12, 18.1).
15. Changes from 1.1 to 1.2
Data source clarified as OKX only. Bybit 403 and Binance Futures 451 are recorded as exclusions, not as fallbacks.
Candle field order recorded as verified live: [ts, o, h, l, c, vol, volCcy, volCcyQuote, confirm], index 7 is volCcyQuote in USDT.
Turnover rule clarified as sum of volCcyQuote over the last 24 closed 1H candles. The candle-based rule is canonical. The volCcy24h × last formulation is rejected.
Decision-time rule added: decisions only on the hour, non-aligned timestamps rejected.
Funding corrected: published rate is per actual settlement period. Trade cost is the sum of the rates of the settlements actually crossed.
Funding settlement intervals corrected to {1, 2, 4, 8} hours, with escalation 8 → 4 → 2 → 1 possible mid-backtest and mid-trade. Settlement tables must be read from funding-rate-history per coin.
Funding history limit recorded: no data before about 2026-09-02. All earlier trades use pre-registered assumed funding with 1x and 3x sensitivity.
Funding source labelling added: every trade labelled real or assumed. Partly covered trades are fully assumed. Final report must state the assumed share.
Rule added: no accept/reject decision on assumed-funding numbers alone without the sensitivity test.
Survivorship limit made explicit: FTT and SRM return 51001 with no candles. Optimistic bias disclosed as a backtest limit.
Candidate 9 status fixed as NOT TESTABLE, Paper only until about 12 months of real funding are collected. Assumed funding cannot be used to test a funding signal.
15m side test formalised with a pre-registered deletion rule.
Gates restated in full: 120 trades minimum, 40 in Judgment, Sharpe per trade > 0.15 after costs and doubled slippage, mean-zero bootstrap, random-signal test, DSR > 0.95, max drawdown < 25% in each walk-forward window, profitable in Judgment.
Candidates 7 and 8 deletion rationales written explicitly.
Candidates 3 and 6 confirmed as entering testing, not deleted by opinion.
Attempts counter table added.
Freeze field confirmed empty. No freeze except by explicit owner approval.

17. Amendments in v1.3 (proposed then; frozen with v1.5 on 2026-12-04 18:17 EET, see 21)
17.1 Slippage model (replaces any high-low spread)
Half-spread per side = max(tier value, 0.5 * tickSz / price).
Tier value by median volCcyQuote of the last 24 closed 1H candles BEFORE entry: >= 500M: 0.5 bp, >= 100M: 1 bp, >= 60M: 2 bp, below: 4 bp. These tier values are hypotheses.
Tick floor: the best bid and ask differ by at least one tick, so half a tick over price is a lower bound. tickSz comes per symbol from /public/instruments; price is the prior closed candle close. Checked against live snapshots on 2026-12-04 (13:50-13:53 EET, quiet hour only): ADA 3.635 bp formula vs 3.631 measured, BTC 0.0098 vs 0.010. SUI measured 0.795 bp, with thin top of book giving fills of about 2.3 bp sometimes.
Impact = 0.0005 * trade size / median turnover. Multiplier 2.0 applies to the sum.
Cap 12.5 bp per side: at ENTRY a trade over the cap is REJECTED and counted (rejected_slippage_cap), never truncated. At EXIT the cost is truncated at the cap because an open position must be closed; this is optimistic and disclosed.
Stop exits pay slippage. Only target (limit) exits fill at the exact price.
Stress-hour widening is UNMEASURED. No stress multiplier is used until live snapshots in volatile hours exist.
17.2 Universe gate: a signal is skipped unless the symbol is in the point-in-time universe at the decision time (build_universe at t+1h). Skips are counted (rejected_not_in_universe).
17.3 Warm-up: each walk-forward period may use up to 240h of earlier candles as visible history. No trade is opened before the period start.
17.4 Sharpe per trade uses the sample standard deviation (n-1).
17.5 Position lock: one open position per symbol and strategy. Signals while a position is open are skipped and counted (skipped_busy).
17.6 Funding gap rule: if any gap longer than 8h exists between entry, the settlements listed, and exit, the whole trade is labelled assumed.
17.7 Liquidity history: a trade needs at least 6 prior candles with turnover to estimate slippage, else it is skipped and counted.
17.8 Regime wiring: a point-in-time regime table is computed with the classifier in memory (no state files), at each decision time, using only closed candles; a copy of the last closed candle stands in for the forming candle the classifier expects. Breadth = share of the top 20 universe coins by turnover with close above EMA50 (HYPOTHESIS, because the original definition was not written down), known only when at least 15 coins are in that universe (section 7.1e). The regime table is built by the incremental backtest/regime_fast.py with variant v2_inputs_based [TESTED: equals the windowed classifier on synthetic data, 100%]. Funding inputs are unknown in the backtest, so the funding-extreme rule is inactive and this is disclosed.
17.9 Strategy 1 is tested as a 1H-only variant (retest candle closes above the level and above its open). The 15m confirmation is the side test. Target 2 is not used. Position sizing 1% risk is not modeled.
17.10 15m side test, numeric margin (FROZEN: owner approved at 18:17 EET on 2026-12-04, margin +0.10% per signal)
Compare Arm A and Arm B over ALL 1H signals, same signals in both arms. A signal where Arm B never triggers counts as zero return in B (so skipping bad entries is not free credit).
Arm B is kept only if all hold: (a) B passes every gate in section 10; (b) mean net return per signal of B minus A is at least +0.10% (10 bp); (c) one-sided paired bootstrap on per-signal differences gives p < 0.05; (d) the same holds in Validation and Judgment separately in sign (difference > 0 in both).
Otherwise the 15m trigger is deleted. Muse's suggested alternatives: Sharpe +0.02 per trade, or Sharpe +0.05 plus 10% more net profit. The margin is a [CHOICE], not a fact. It is now decided and fixed. Muse's alternatives were not chosen. Status of code: Arm B (the 15m trigger) is NOT implemented; the first run is Arm A only (section 21, Appendix A). Running Arm B later is a separate set of trials counted in N.
17.11 Bugs found in verification that previous results (none exist) would have suffered from: entry slippage used the entry candle's own full-hour turnover (lookahead), OKX error responses were treated as end of data, funding gaps counted as zero, no position lock, universe not applied in backtest. All fixed with tests. No real backtest has been run.
17.12 Freeze: see section 14 (v1.5 frozen 2026-12-04 18:17 EET).


18. Additions in v1.4 (owner approved the direction on 2026-12-04 14:36 EET; frozen with v1.5 on 2026-12-04 18:17 EET, see 21)
Labels used below: [RULE] = a rule that follows from the sources; [CHOICE] = a number the project picked, not a fact (it can be changed only before freeze); [VERIFIED] / [TESTED] / [GUESS] = how the supporting claim was checked.
Source note: the literature points come from the research task (Bailey and Lopez de Prado on the Deflated Sharpe, Harvey-Liu-Zhu t > 3, Falck et al. on strategy decay about 5 percentage points a year, Ammann on survivorship, Moskowitz on time-series momentum, Almgren on impact, ML4Trading on costs). I did not re-open those papers. Only the DSR formula was cross-checked (second implementation plus Monte Carlo): [VERIFIED].
18.1 Trial counting and no tuning [RULE]. N for the Deflated Sharpe counts EVERY configuration ever evaluated in this project: all strategies, all parameter and regime variants, the 15m arm, rejected candidates, and any run that was repeated. Each is logged in the attempts table (section 12) before its result is read. var_sr is the measured variance of Sharpe across the logged trials. If var_sr is missing, the DSR gate fails (runner returns None, [TESTED]). All parameters are fixed up front in this document and nothing is tuned on any data. Consequence: Validation is used only for reporting, not for choosing parameters. If tuning is ever added, PBO by combinatorially symmetric cross-validation on the tune period becomes mandatory first, and N rises by the number of tuned configurations. [GUESS: this removes tuning risk but may leave parameters that are not good.]
18.2 Purge and embargo [RULE] for the rule, [CHOICE] for the sizes. Trades last hours, so labels overlap boundaries. Purge: any trade whose holding window (entry to exit) overlaps a boundary between periods is removed from both sides. Embargo: no trade may enter within 24 hours after a boundary (equal to the maximum holding time of 24 hours). Not implemented yet in the runner (today a trade near a period end is only cut by the period end). Needs code and a leakage test before any run.
18.3 Sizing [RULE] for the structure, [CHOICE] for the numbers. Volatility-scaled size so that the stop distance risks a small fixed fraction of equity. Proposed values: 0.5% of equity at risk per signal, no more than 3 open positions at once, daily loss cap 2% of equity (no new entries for the rest of the day), drawdown stop at 10% of equity (all new entries paused until the owner reviews). Never full Kelly. No compounding up: size is computed from the starting equity of each walk-forward window, not from grown equity. Not implemented: the runner currently reports per-trade returns at full size and compounds them in the drawdown, so drawdown numbers in the gates are overstated relative to this sizing until it is implemented. The gates in section 10 will be recomputed on the sized equity curve.
18.4 Paper-trading phase [RULE] for the purpose, [CHOICE] for the length. After the backtest gates, the frozen code runs live in paper mode for 8 to 12 weeks (proposed: minimum 8 weeks and at least 30 paper trades, whichever is later). This is a failure detector, not proof of edge: passing it means no failure was found, not that an edge exists. Tracking-error band [CHOICE]: mean net return per paper trade must not be more than one standard error below the backtest mean, and paper trade count within 50% of expectation. The app labels signals "experimental" until then, and never "recommended".
18.5 Costs from order-book snapshots [RULE] for the method. The collector on branch "data" records order-book snapshots, including volatile hours and different times of day. The slippage tiers and the tick floor are then re-fit or re-checked against that data before freeze, and the funding cost is real where available (section 5). Today: three coins, five snapshots each, one quiet 3-minute window [VERIFIED as a measurement by the GitHub agent, not independently repeated by me]. Tick floor formula matches ADA and BTC [TESTED]. Stress widening is [GUESS] and stays unused.
18.6 Kill switch and decay floors [RULE] for the existence, [CHOICE] for the numbers. Live (paper and later) trading is paused automatically if any of these occurs: the rolling 30-trade mean net return is below 0 and the rolling 30-trade per-trade Sharpe is below 0; or the drawdown stop in 18.3 triggers; or fewer than half of expected signals appear for 4 weeks (data or logic fault); or any data-integrity check in 18.9 fails. A paused strategy needs the owner's decision to resume. Decay awareness: the research task reports about 5 percentage points a year of decay after publication; the floors above are not derived from that number.
18.7 Portfolio rules [RULE] for the structure, [CHOICE] for numbers. Report the signal correlation matrix and each strategy's marginal contribution. Surviving strategies get equal-risk fixed weights, never optimised weights. Cap same-direction exposure: at most 2 open long and 2 open short positions, and total risk in one direction at most 1.5% of equity. Not implemented.
18.8 Fewer strategies [RULE]. The candidate list stays at 9 as logged (7 and 8 deleted, 9 not testable). Strategies are tested in the order of their pre-registered priors, one trial each, and the project prefers shipping one or two strategies that pass over many. No new candidate is added after the freeze without a new trial count and a new pre-registered version.
18.8a Regime variant counting [RULE]. A regime variant is one full set of regime thresholds. Variant v2_inputs_based (section 7.1) was chosen from input distributions before any strategy result, so it counts as 1 variant. v1_draft (0.8, breadth 85) is logged as variant 0 because it was looked at descriptively, but it is not run with any strategy. Each variant that is later run with a strategy adds 1 trial per strategy configuration to N (section 18.1). Same rule in a different unit (per bar vs total over 20 bars) is the same variant and counts once. A variant added after any strategy result is read is a new trial and a new pre-registered version, never a silent change.
18.8b Descriptive look at inputs is logged [RULE]. The input report (7.1) is listed in the attempts table as "descriptive, no strategy". It does not add to N because no strategy configuration was evaluated, but the in-sample caveat (7.1f) stands.
18.9 Data-integrity tests [RULE] for the existence. Run at every data build and before every backtest: duplicate bars, out-of-order timestamps, misaligned timestamps, gaps beyond 2 bars, non-positive prices, impossible OHLC (high below open, close or low, or low above them), negative volume, bad confirm flag. Implemented as data/integrity.py with 7 tests [TESTED]. A failing check blocks the run and is logged. Wash-trading check: tools/wash_volume_check.py exists [TESTED on synthetic data only, not run on real data]. It gives indicators only (OKX/Binance turnover ratio, volume correlation across venues, volume-to-|return| correlation) and makes no exclusion decision, so it is NOT a gate and does not change the universe. Its real-data result, if run, is reported next to the main result. [GUESS that it matters on OKX]. Existing earlier checks: candle field order verified live, unit tests for okx_client (API error code now raises, [TESTED]).
18.10 Per-regime and per-sub-period reporting [RULE] for the reporting, [CHOICE] for k. Every result is also reported per regime (TREND_UP, TREND_DOWN, RANGE) and per sub-period. Sub-periods are the three walk-forward periods split into halves (6 blocks, defined by calendar now, before results). Proposed requirement [CHOICE]: net result positive in at least 4 of the 6 blocks, and no single block provides more than half of total net profit. Not implemented in the runner.
18.11 Stated limits [RULE]. OKX history is 3 to 6 years, which is short for deciding about a strategy, and every number is only valid for that sample. The only allowed wording of a successful result is "passed pre-registered gates, not yet proven". The 1H/15m breakout and retest idea has no direct peer-reviewed support found by the research task, so it is a hypothesis. Time-series momentum (Moskowitz) is related but is not the same strategy and used daily or monthly horizons. Survivorship bias is disclosed and unbounded (section 6). A strategy that fails is deleted, not re-tuned.
18.12 Governance [RULE]. Each strategy gets a model card (logic, parameters, data, weaknesses, results). An experiment log records every run. The frozen PREREG version is a git tag. Before acceptance an independent re-run from a clean checkout is done by a second agent or person.
18.13 Verification status of the code behind this document (updated 2026-12-04 14:57 EET; see the update at the end of this item for 18:2x). [TESTED] with adversarial or independent tests: signal visibility, entry slippage independence from the entry candle, universe gate, regime table (truncation and garbage-future tests), position lock, stop slippage, drawdown ordering, DSR wiring, random-signal comparability, per-window drawdown, data integrity, funding gap rule, okx error handling, and now: purge/embargo, sizing (loss equals the risk fraction, no compounding up, leverage cap, open and direction caps, daily loss cap, drawdown stop), per-regime report, 6-block sub-period rule, correlation matrix (checked against Python's statistics.correlation), break-even win rate (algebra plus a 200,000-trade Monte Carlo). [VERIFIED] by a second implementation: DSR. [NOT DONE]: wiring of sizing, purge and reports into one run script, wash-trading check, collector-based cost calibration, paper trading, Binance loader code. No real-data result exists.
18.13a Status update (2026-12-04 evening, before the freeze). Independent audit of the repo (commit a97adc5) found no lookahead and its recomputation of Sharpe, drawdown and DSR matched to about 1e-16 [VERIFIED by a second implementation]. Fixes made after the audit, each with tests, none run on real data: (1) a stop fills at the bar open when the bar opens beyond the stop (gap), with a gap_fill flag [TESTED]; a target gap still fills at the target, not better [CHOICE]; (2) funding: a settlement list is accepted as real only if no hole is visible around the trade, with the interval read from the data (1h, 2h, 4h, 8h) instead of a fixed 8h [TESTED on synthetic cases; may label some trades assumed at schedule changes, which is the conservative side] (this refines rule 17.6); (3) okx_client: retry with backoff on 429, 5xx, timeouts; nonzero OKX code raises; confirmed rows beat unconfirmed duplicates; unfinished history fetches resume; 0.15 s pacing [TESTED with fake HTTP; the retried OKX codes and the rate limit are [GUESS] from memory and the audit, not verified live]. (4) The regime table in the pipeline now uses backtest/regime_fast.py with variant v2_inputs_based [TESTED equal to the windowed classifier on synthetic data]. (5) Speed: the runner and strategy were made linear instead of quadratic with bit-identical output [TESTED against a golden trade file produced by the slow version]. Items 18.2, 18.3, 18.7 and 18.10 above say "not implemented" in the runner; they are implemented in backtest/risk.py and wired in backtest/pipeline.py [TESTED on synthetic data]. Still NOT wired: the random-signal gate in the pipeline (so that gate fails by design until it is wired), Arm B (15m), assumed-funding 1x/3x sensitivity runs, per-period results by calendar year in the final report. Known and unchanged: drawdown compounds trades sequentially (the gate uses the sized, per-period version); Sharpe uses n-1 while the DSR skew and kurtosis use population moments; engine.py is unused and must not be used.
18.14 Freeze: see section 14. The freeze does not by itself start any real-data run. The first real-data run needs the owner's confirmation of the run plan (section 21, Appendix A).

19. Reward:risk targets (owner approved 2026-12-04 14:55 EET)
19.1 Pre-registered configurations: strategy 1 is tested with a fixed stop and a fixed target of 1.5R, 2R and 3R. These are three separate trials, all counted in N (section 18.1), with no choosing a target after seeing results. Stop stays retest low minus 0.5 ATR. The best of the three is NOT picked silently: all three are reported with their gates, and DSR uses N including all three (and all other trials).
19.2 Break-even win rate (algebra checked, [TESTED]): a win pays R minus c, a loss costs 1 plus c, where c = round-trip cost divided by stop distance (both as fractions of price). Break-even win rate = (1 + c) / (R + 1).
Table, round-trip cost 0.20% of price (fees 0.11% is from the fee constant; slippage 0.08% and funding 0.01% are [GUESS], real costs come from the order-book snapshots and funding data):
 stop distance 0.5%: 1.5R 56.0%, 2R 46.7%, 3R 35.0%
 stop distance 1.0%: 1.5R 48.0%, 2R 40.0%, 3R 30.0%
 stop distance 1.5%: 1.5R 45.3%, 2R 37.8%, 3R 28.3%
 with zero cost: 1.5R 40.0%, 2R 33.3%, 3R 25.0%
Meaning: a tight stop makes costs eat far more of each R, and the gates are evaluated on real per-trade costs, not on this table. The table only tells what win rate each target needs.
20. Binance public history loader (status: code data/binance_loader.py exists, tested offline on synthetic zips only, never run on real files). OWNER DECISION 2026-12-04 15:01 EET: Binance archive data is for confirmation and replication only; OKX stays primary (section 3.1b).
20.1 Source: static files at https://data.binance.vision (no API key, no rate-limited API). USD-M futures klines: data/futures/um/daily/klines/<SYMBOL>/1h/<SYMBOL>-1h-<YYYY-MM-DD>.zip (monthly files also exist). Columns (checked on a downloaded file): open_time, open, high, low, close, volume, close_time, quote_volume, count, taker_buy_volume, taker_buy_quote_volume, ignore. Metrics files: data/futures/um/daily/metrics/<SYMBOL>/<SYMBOL>-metrics-<YYYY-MM-DD>.zip with 5-minute rows: create_time, symbol, sum_open_interest, sum_open_interest_value, count_toptrader_long_short_ratio, sum_toptrader_long_short_ratio, count_long_short_ratio, sum_taker_long_short_vol_ratio. A .CHECKSUM file sits next to each zip (returned HTTP 200 for a klines zip).
20.2 Checked by me [VERIFIED from my environment, NOT from GitHub Actions]: HTTP 200 for BTCUSDT 1h daily and monthly klines and daily metrics (2024-01-02 downloaded, 24 hourly rows, 288 five-minute rows); metrics exist from at least 2020-12-01; BTCUSDT 1h at 2021-01-05 exists, at 2019-10-01 returned 404; archives for delisted contracts exist (SRMUSDT 2022-06-01, FTTUSDT 2022-10-01, LUNAUSDT 2022-05-10 all HTTP 200), so part of the survivorship gap seen on OKX could be filled. Reachability from GitHub Actions was verified by the GitHub agent (reported to me by main, not re-run by me): archive files (klines, metrics) and the spot data mirror return 200 from the runner, fapi returns 451, websocket handshake accepted.
20.3 Use (owner decision, not a choice of mine): (a) cross-exchange replication of the same pre-registered rules on the same frozen code, run only after the OKX result exists; (b) survivorship cross-check with delisted symbols; (c) taker_buy_volume and open-interest metrics only if a strategy that uses them is pre-registered first (none is today). Binance data is never used to tune, to choose a strategy, to replace OKX candles, or to produce a number shown in the app. Replication results are reported next to the OKX result with the label "confirmation on another exchange". The execution venue assumption stays OKX costs.
20.4 Loader design: list symbols from the S3 listing (https://s3-ap-northeast-1.amazonaws.com/data.binance.vision, prefix, delimiter), download zip and CHECKSUM, verify SHA-256, parse, convert to the project candle format [ts, o, h, l, c, vol, volCcy, volCcyQuote, confirm] with confirm = 1 for archived rows, run data/integrity.py (duplicates, gaps, impossible OHLC), store with a manifest; header row present in daily files (checked) and absent in some older files (not checked, must handle both). Time zone is UTC in both file types. Timestamps in newer files may be in microseconds for spot, not for futures (not checked; the loader must test the digit count). No loader tests exist yet.
20.5 Known limits: Binance volume and spreads differ from OKX; a result on Binance data is not a result on OKX; the $60M turnover rule would select different coins.

16. Self-critique — weakest 5 points

Turnover window still depends on correct hour alignment. The rule is now explicit, but if any caller passes a non-aligned timestamp and the check is bypassed, the turnover window silently shifts. The check must stay in every path, not only in the main builder.

Assumed funding dominates the backtest. Most trades before 2026-09-02 will be labelled assumed. The gates therefore rest heavily on an assumption, even with 1x/3x sensitivity. A strategy that passes at 1x and 3x is still not proven on real funding. The 12-month wait for Candidate 9 acknowledges this, but other candidates share the same weakness for the cost side.

Survivorship bias is disclosed but not bounded. Stating that FTT and SRM are missing does not quantify how much the bias inflates results. No bound is given for how much worse the true result could be. The backtest remains optimistic by an unknown amount.

The 15m deletion rule uses "adds value" without a numeric margin. The document requires survival of bootstrap and random-signal tests, but does not pre-register a minimum numeric improvement. This leaves room for argument after results are seen about whether a small improvement counts.

Attempts counter relies on honest logging. The table prevents hiding runs only if every run is logged. There is no technical enforcement. A run that is not logged is invisible, and the Deflated Sharpe correction then understates the true number of trials.

Confidence: 71%

Confidence is 71% that this document, as written, would prevent the known failure modes: lookahead, wrong turnover, wrong funding scaling, hidden assumption dependence, and silent deletion of candidates. It would rise to 85% if the turnover field order and the funding history limit were re-verified live on a second date, and if the 15m "adds value" margin were fixed to a number (done at the freeze: +0.10% per signal). It would fall to 40% if live verification showed the published funding rate is not per settlement period for some coin, because that would invalidate the funding cost for that coin class.

21. Freeze scope, run specification and what is not frozen (written at the freeze, 2026-12-04)
21.1 Frozen by owner decision at 18:17 EET: the 15m margin (17.10); the breadth definition and minimum pool of 15 coins (7.1, 17.8); trend slope 0.10 per bar (7.1); reward:risk 1.5, 2 and 3 as three separate trials all counted in N (19.1); the regime variant v2_inputs_based and its counting rule (18.8a); the audit fixes listed in 18.13a.
21.2 Frozen as part of the document but never individually shown to the owner (values from v1.4 that the owner approved as a direction on 2026-12-04 14:36 EET): sizing numbers in 18.3 (0.5% risk, 3 open positions, 2% daily loss cap, 10% drawdown stop), embargo 24h and purge (18.2), 4 of 6 blocks and half-of-profit rule (18.10), paper-trading length 8 to 12 weeks and 30 trades (18.4), kill-switch numbers (18.6), direction caps (18.7). Marked [CHOICE]. Changing any of them is a new version.
21.3 Not frozen, not part of any gate: the paper-trading plan (PAPER_TRADING_PLAN.md, proposal only), the wash-volume check (indicator only), the Binance loader (confirmation only).
21.4 Descriptive (non-strategy) work already done on real OKX candles and logged: regime input distributions, coin regime shares, NO_TRADE causes. It did not evaluate any strategy configuration, so it adds nothing to N, but the in-sample caveat in 7.1f stands. In particular the regime thresholds were set while looking at all candles from 2020 to 2026, which includes the Judgment period; the Judgment result is therefore held out for strategy results and parameters, but not for the regime thresholds.
Appendix A. Run specification for the first real-data run. NOT FROZEN until the owner confirms the run plan (then recorded as an addendum with its own hash).
A.1 Data: OKX 1H candles, the 30-swap pool, 2020 to date. Periods as coded in backtest/runner.py: tune 2021-01-01 to 2024-01-01, validation 2024-01-01 to 2025-01-01, judgment 2025-01-01 to 2026-01-01 (UTC). 2020 is warm-up only; 2026 is not in any period. No parameter is tuned, so the tune period is reported, not used to choose anything (11, 18.1).
A.2 What runs first: strategy 1 (breakout and retest, 1H-only, long only, TREND_UP coin regime required) with regime variant v2_inputs_based, target 1.5R, 2R and 3R: 3 trials, one regime variant. Arm A only (enter at the next 1H open). N for the DSR is 3 (no earlier trial exists; v1_draft was never run with a strategy). var_sr is measured across those trials only.
A.3 Not in the first run: strategies 2 to 6 (not implemented), Arm B (not implemented), candidate 9 (not testable), short side.
A.4 Funding: almost all trades are labelled assumed (OKX funding history starts about 2026-09-02); results at 1x and 3x assumed rate; the sensitivity result is reported next to the base result (5.7). Whether the 1x/3x repeats count as extra trials is OPEN: proposal is that they are cost stress on the same configuration, logged but not added to N.
A.5 Labelling: every result is labelled with its funding source share, its trial count N, the in-sample caveat (7.1f, 21.4), and the wording "passed pre-registered gates, not yet proven" or "did not pass the pre-registered gates" (18.11). No number from the run is shown in the app before the paper-trading phase.

