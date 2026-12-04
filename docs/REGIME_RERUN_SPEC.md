# Descriptive re-run spec: regime share under v2_inputs_based (no strategy, no trades, no P&L)

Purpose: show how often each market regime occurs under the new thresholds, so the user can judge them before any freeze. Nothing here evaluates a strategy.

Command (same candle file the first report used; no new fetch needed):
    python -m tools.regime_inputs_report --candles CANDLES.json --variant v2_inputs_based --out regime_inputs_report_v2.md
    python -m tools.regime_inputs_report --candles CANDLES.json --variant v1_draft --out regime_inputs_report_v1.md   # reproduce the old numbers as a check

Checks before reading the v2 output:
1. The v1_draft run must reproduce the earlier report (60,459 hours; NO_TRADE 0.688, RANGE 0.312; slope p99 0.18). If not, stop and report the difference.
2. Use backtest/regime_fast.py (the incremental table). Runtime should be minutes.

What to report from v2 (all descriptive):
- Variant, trend threshold, hours, share of hours with breadth known (expect below 1.0 in 2020-2021 because of the 15-coin rule).
- Market regime share (TREND_UP, TREND_DOWN, RANGE, NO_TRADE) overall and per year, and median run length in hours.
- Share of hours with the joint conditions (ADX above 25, slope beyond +-0.10, breadth above 60 / below 40) before hysteresis.
- Per-year table (already in the script).
Read-out rule fixed now: this is looked at once. No threshold is changed after seeing it, unless the user asks and the change is logged as a new variant (PREREG 18.9). A TREND share near 0% or near 100% is reported to the user as a finding, not silently fixed.
Do not import or run any strategy, runner or pipeline. The script's test checks this.
