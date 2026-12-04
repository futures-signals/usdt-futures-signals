import json
import math
import os
import random
import statistics

HOUR_MS = 3600 * 1000
DAY_MS = 24 * HOUR_MS

FEE_RATE = 0.00055
BASE_SLIPPAGE_LAMBDA = 0.0005

PERIODS = {
    "tune": (1609459200000, 1704067200000),
    "validation": (1704067200000, 1735689600000),
    "judgment": (1735689600000, 1767225600000),
}

def _load_universe_builder():
    try:
        from data.universe_pit import build_universe
    except ImportError:
        from universe_pit import build_universe
    return build_universe

def _load_funding_auto():
    try:
        from backtest.funding_v2 import funding_cost_auto
    except ImportError:
        try:
            from funding_v2 import funding_cost_auto
        except ImportError:
            from backtest.funding import funding_cost_auto
    return funding_cost_auto

def _load_dsr():
    try:
        from deflated_sharpe import deflated_sharpe_ratio
        return deflated_sharpe_ratio
    except ImportError:
        try:
            from backtest.deflated_sharpe import deflated_sharpe_ratio
            return deflated_sharpe_ratio
        except ImportError:
            return None

def _deflated_sharpe_value(sharpe_per_trade, n_trades, n_trials=1, returns=None, var_sr=None):
    """DSR via backtest/deflated_sharpe.py (Bailey & Lopez de Prado). Needs the returns (skew, kurtosis).
    n_trials == 1: probabilistic Sharpe vs 0 (no deflation). n_trials >= 2 needs var_sr = variance of Sharpe across trials,
    otherwise returns None (gate cannot pass). Never guesses var_sr."""
    import math
    import statistics as st
    if returns is None or len(returns) < 4 or n_trades < 4:
        return None
    mean = sum(returns) / len(returns)
    m2 = sum((x - mean) ** 2 for x in returns) / len(returns)
    if m2 <= 0:
        return None
    m3 = sum((x - mean) ** 3 for x in returns) / len(returns)
    m4 = sum((x - mean) ** 4 for x in returns) / len(returns)
    skew = m3 / (m2 ** 1.5)
    kurt = m4 / (m2 ** 2)
    sr = float(sharpe_per_trade)
    if int(n_trials) <= 1:
        inside = 1.0 - skew * sr + (kurt - 1.0) / 4.0 * sr * sr
        if inside <= 0:
            return None
        return float(st.NormalDist().cdf(sr * math.sqrt(n_trades - 1) / math.sqrt(inside)))
    if var_sr is None or var_sr <= 0:
        return None
    fn = _load_dsr()
    if fn is None:
        return None
    try:
        return float(fn(sr, int(n_trials), int(n_trades), float(var_sr), skew, kurt)[1])
    except Exception:
        return None

def _candle_ts(c):
    return int(c[0])

def _candle_open(c):
    return float(c[1])

def _candle_high(c):
    return float(c[2])

def _candle_low(c):
    return float(c[3])

def _candle_close(c):
    return float(c[4])

def _candle_quote(c):
    try:
        return float(c[7])
    except (IndexError, ValueError, TypeError):
        return 0.0

def _is_confirmed(c):
    if len(c) != 9:
        return False
    return c[8] == "1" or c[8] == 1

def _closed_candles_up_to(candles, t):
    out = []
    for c in candles:
        if not _is_confirmed(c):
            continue
        if _candle_ts(c) + HOUR_MS <= t:
            out.append(c)
    return out

MAX_SLIPPAGE_RATE_PER_SIDE = 0.00125

HALF_SPREAD_TIERS = (
    (500_000_000, 0.00005, 0.00002, 0.00010),
    (100_000_000, 0.00010, 0.00005, 0.00020),
    (60_000_000, 0.00020, 0.00010, 0.00040),
    (0, 0.00040, 0.00020, 0.00080),
)

def _candle_quote(candle):
    try:
        return float(candle[7])
    except (IndexError, ValueError, TypeError):
        return 0.0

def _half_spread_for_turnover(turnover_usd, bound="base"):
    if bound not in ("base", "low", "high"):
        raise ValueError("bound must be 'base', 'low', or 'high'")
    idx = {"base": 1, "low": 2, "high": 3}[bound]
    for threshold, base, low, high in HALF_SPREAD_TIERS:
        if turnover_usd >= threshold:
            return [base, low, high][idx - 1]
    return HALF_SPREAD_TIERS[-1][idx]

LIQ_WINDOW = 24
MIN_LIQ_HISTORY = 6

def tick_floor_rate(tick_size, price):
    """Minimum possible half-spread: the book spread is at least one tick, so half a tick / price."""
    if tick_size is None or price is None or float(price) <= 0 or float(tick_size) <= 0:
        return 0.0
    return 0.5 * float(tick_size) / float(price)

def _prior_median_turnover(prior):
    q = [_candle_quote(c) for c in prior[-LIQ_WINDOW:] if _candle_quote(c) > 0]
    if len(q) < MIN_LIQ_HISTORY:
        return None
    return float(statistics.median(q))

def _slippage_rate(candle, trade_size_usd, slippage_multiplier=1.0, lam=BASE_SLIPPAGE_LAMBDA, spread_bound="base", liq_turnover=None, reject_over_cap=False, tick_floor=0.0):
    if candle is None:
        raise ValueError("candle is required")
    if float(trade_size_usd) < 0:
        raise ValueError("trade_size_usd must be >= 0")
    if float(slippage_multiplier) < 0:
        raise ValueError("slippage_multiplier must be >= 0")
    turnover = _candle_quote(candle) if liq_turnover is None else float(liq_turnover)
    if turnover <= 0:
        half_spread = HALF_SPREAD_TIERS[-1][{"base": 1, "low": 2, "high": 3}[spread_bound]]
        impact = float(lam)
    else:
        half_spread = _half_spread_for_turnover(turnover, bound=spread_bound)
        impact = float(lam) * (float(trade_size_usd) / turnover)
    half_spread = max(half_spread, float(tick_floor))
    total = (half_spread + impact) * float(slippage_multiplier)
    if total > MAX_SLIPPAGE_RATE_PER_SIDE:
        if reject_over_cap:
            return None
        total = MAX_SLIPPAGE_RATE_PER_SIDE
    if total < 0:
        total = 0.0
    return total

def _window(candles, start_ts, end_ts, warmup_hours=0):
    """Confirmed candles in [start_ts - warmup_hours, end_ts), in time order. The single place this rule lives."""
    ordered = sorted([c for c in candles if _is_confirmed(c)], key=_candle_ts)
    lo = int(start_ts) - int(warmup_hours) * HOUR_MS
    return [c for c in ordered if lo <= _candle_ts(c) < int(end_ts)]

def entry_fill(sorted_candles, idx, side, trade_size_usd=1000.0, slippage_multiplier=2.0, tick_size=None):
    """Entry at the open of the bar after the signal bar, with the project's slippage model and its rejections.
    Returns {"ok": True, "entry_price", "entry_slip", "liq"} or {"ok": False, "reason": <stats key or None>}.
    Shared by the real arm (run_backtest) and the random arm (backtest/random_gate.py)."""
    if idx + 1 >= len(sorted_candles):
        return {"ok": False, "reason": None}
    entry_candle = sorted_candles[idx + 1]
    raw = _candle_open(entry_candle)
    if raw <= 0:
        return {"ok": False, "reason": None}
    liq = _prior_median_turnover(sorted_candles[:idx + 1])
    if liq is None:
        return {"ok": False, "reason": "rejected_no_liquidity_history"}
    floor = tick_floor_rate(tick_size, _candle_close(sorted_candles[idx]))
    slip = _slippage_rate(entry_candle, trade_size_usd, slippage_multiplier, liq_turnover=liq, reject_over_cap=True, tick_floor=floor)
    if slip is None:
        return {"ok": False, "reason": "rejected_slippage_cap"}
    price = raw * (1.0 + slip) if side == "long" else raw * (1.0 - slip)
    return {"ok": True, "entry_price": price, "entry_slip": slip, "liq": liq}

def simulate_exit(sorted_candles, idx, side, entry_price, stop, target, max_holding_hours=24):
    """Exit scan from the bar after the signal bar. Stop before target when one bar touches both."""
    if side == "long" and not (stop < entry_price < target):
        return {"ok": False, "reason": None}
    if side == "short" and not (target < entry_price < stop):
        return {"ok": False, "reason": None}
    exit_price = None
    exit_ts = None
    gap_fill = False
    exit_reason = "max_holding"
    max_idx = min(len(sorted_candles) - 1, idx + 1 + int(max_holding_hours))
    for j in range(idx + 1, max_idx + 1):
        c = sorted_candles[j]
        high = _candle_high(c)
        low = _candle_low(c)
        hit_stop = (low <= stop) if side == "long" else (high >= stop)
        hit_target = (high >= target) if side == "long" else (low <= target)
        if hit_stop:
            # A stop is a market order once triggered. If the bar OPENS beyond the stop (gap), the fill is at the open, not at the stop price.
            o_j = _candle_open(c)
            fill = stop
            if side == "long" and o_j < stop:
                fill = o_j
                gap_fill = True
            if side == "short" and o_j > stop:
                fill = o_j
                gap_fill = True
            exit_price = fill
            exit_ts = _candle_ts(c)
            exit_reason = "stop_first" if hit_target else "stop"
            break
        if hit_target:
            exit_price = target
            exit_ts = _candle_ts(c)
            exit_reason = "target"
            break
        if j == max_idx:
            exit_price = _candle_close(c)
            exit_ts = _candle_ts(c)
            exit_reason = "max_holding"
            break
    if exit_price is None or exit_ts is None:
        return {"ok": False, "reason": None}
    exit_k = None
    for k in range(idx + 1, max_idx + 1):
        if _candle_ts(sorted_candles[k]) == exit_ts:
            exit_k = k
            break
    if exit_k is None:
        exit_k = idx + 1
    return {"ok": True, "exit_price": float(exit_price), "exit_ts": exit_ts, "exit_reason": exit_reason,
            "gap_fill": gap_fill, "exit_k": exit_k}

def exit_fill(sorted_candles, exit_k, side, exit_price, exit_reason, trade_size_usd=1000.0,
              slippage_multiplier=2.0, tick_size=None, liq=None):
    """Execution price at exit: a target is a limit fill at the exact price, every other exit pays slippage."""
    liq_x = _prior_median_turnover(sorted_candles[:exit_k])
    if liq_x is None:
        liq_x = liq
    prev_close = _candle_close(sorted_candles[exit_k - 1]) if exit_k > 0 else None
    slip = _slippage_rate(sorted_candles[exit_k], trade_size_usd, slippage_multiplier, liq_turnover=liq_x,
                          tick_floor=tick_floor_rate(tick_size, prev_close))
    if exit_reason == "target":
        return float(exit_price)
    if side == "long":
        return float(exit_price) * (1.0 - slip)
    return float(exit_price) * (1.0 + slip)

def trade_record(side, entry_ts, entry_price, stop, target, exit_info, exec_exit, funding_auto,
                 settlements, assumed_rate_per_8h, funding_interval_hours, coverage_start_ts, coverage_end_ts):
    """One trade row with its costs. Shared by the real and the random arm so both are costed identically."""
    exit_ts = exit_info["exit_ts"]
    if side == "long":
        gross = (exec_exit - entry_price) / entry_price
    else:
        gross = (entry_price - exec_exit) / entry_price
    fees = 2.0 * FEE_RATE
    funding_result = funding_auto(
        side,
        entry_ts,
        exit_ts + HOUR_MS,
        settlements if settlements is not None else [],
        assumed_rate_per_8h,
        interval_hours=funding_interval_hours,
        coverage_start_ts=coverage_start_ts,
        coverage_end_ts=coverage_end_ts,
    )
    if isinstance(funding_result, dict):
        funding_cost = float(funding_result.get("cost", 0.0))
        funding_source = str(funding_result.get("funding_source", "assumed"))
    else:
        funding_cost = float(funding_result)
        funding_source = "assumed"
    return {
        "side": side,
        "entry_ts": entry_ts,
        "exit_ts": exit_ts + HOUR_MS,
        "entry_price": entry_price,
        "exit_price": exec_exit,
        "stop": stop,
        "target": target,
        "exit_reason": exit_info["exit_reason"],
        "gap_fill": exit_info["gap_fill"],
        "gross_return": gross,
        "fees": fees,
        "funding_cost": funding_cost,
        "funding_source": funding_source,
        "net_return": gross - fees - funding_cost,
    }

def run_backtest(
    candles,
    strategy,
    regime="RANGE",
    start_ts=None,
    end_ts=None,
    trade_size_usd=1000.0,
    max_holding_hours=24,
    slippage_multiplier=2.0,
    assumed_rate_per_8h=0.0001,
    funding_interval_hours=8,
    settlements=None,
    coverage_start_ts=None,
    coverage_end_ts=None,
    stats=None,
    universe_gate=None,
    tick_size=None,
    warmup_hours=0,
):
    if stats is None:
        stats = {}
    for k in ('rejected_slippage_cap', 'rejected_no_liquidity_history', 'skipped_busy', 'rejected_not_in_universe'):
        stats.setdefault(k, 0)
    busy_until_idx = -1
    if start_ts is None:
        start_ts = _candle_ts(candles[0]) if candles else 0
    if end_ts is None:
        end_ts = _candle_ts(candles[-1]) + HOUR_MS if candles else 0
    funding_auto = _load_funding_auto()
    trades = []
    sorted_candles = _window(candles, start_ts, end_ts, warmup_hours)
    for idx, candle in enumerate(sorted_candles):
        t = _candle_ts(candle)
        if t < start_ts:
            continue
        if t + HOUR_MS > end_ts:
            continue
        # sorted_candles holds only confirmed candles in time order, so the candles closed by t+1h with start <= t are exactly the first idx+1
        visible = sorted_candles[:idx + 1]
        if idx <= busy_until_idx - 1:
            stats['skipped_busy'] += 1
            continue
        if universe_gate is not None and not universe_gate(t + HOUR_MS):
            stats['rejected_not_in_universe'] += 1
            continue
        reg_t = regime(visible) if callable(regime) else regime
        sig = strategy.signal(visible, reg_t)
        if sig is None:
            continue
        side = str(sig.get("side", "")).strip().lower()
        if side not in ("long", "short"):
            continue
        stop = sig.get("stop")
        targets = sig.get("targets") or []
        if stop is None or not targets:
            continue
        stop = float(stop)
        target = float(targets[0])
        ent = entry_fill(sorted_candles, idx, side, trade_size_usd, slippage_multiplier, tick_size)
        if not ent["ok"]:
            if ent.get("reason"):
                stats[ent["reason"]] += 1
            continue
        ex = simulate_exit(sorted_candles, idx, side, ent["entry_price"], stop, target, max_holding_hours)
        if not ex["ok"]:
            continue
        busy_until_idx = ex["exit_k"] + 1
        exec_exit = exit_fill(sorted_candles, ex["exit_k"], side, ex["exit_price"], ex["exit_reason"],
                              trade_size_usd, slippage_multiplier, tick_size, liq=ent["liq"])
        tr = trade_record(side, _candle_ts(sorted_candles[idx + 1]), ent["entry_price"], stop, target, ex, exec_exit,
                          funding_auto, settlements, assumed_rate_per_8h, funding_interval_hours,
                          coverage_start_ts, coverage_end_ts)
        tr["regime"] = reg_t
        trades.append(tr)
    return trades

def scale_assumed_funding(trades, multiplier):
    """Cost stress on ASSUMED funding only (PREREG 10.8, 18.1). Real-funded trades are untouched.

    Funding enters a trade only as a subtraction from the gross return; it never moves the entry, the exit
    or the position size. Scaling the assumed rate therefore equals re-running the same signals with that
    rate, which is why the stress can be computed from the 1x trades instead of re-running the backtest.
    net_return is rebuilt from gross and fees rather than from the old net, so repeated scaling cannot drift.
    """
    m = float(multiplier)
    out = []
    for t in trades:
        tr = dict(t)
        if str(t.get("funding_source", "assumed")) == "assumed":
            tr["funding_cost"] = float(t.get("funding_cost", 0.0)) * m
            tr["net_return"] = float(t["gross_return"]) - float(t["fees"]) - tr["funding_cost"]
        out.append(tr)
    return out

def make_universe_gate_factory(candles_by_symbol, min_turnover_usd=60_000_000, lookback_hours=24):
    """Builds the point-in-time universe once per decision time and shares it across symbols. Returns gate_for(symbol) -> gate(decision_ts)."""
    import bisect
    build_universe = _load_universe_builder()
    ordered = {}
    for sym, cs in candles_by_symbol.items():
        ordered[sym] = sorted((c for c in (cs or []) if _is_confirmed(c)), key=_candle_ts)
    keys = {sym: [_candle_ts(c) for c in cs] for sym, cs in ordered.items()}
    cache = {}
    def members(decision_ts):
        if decision_ts not in cache:
            lo_ts = decision_ts - (lookback_hours + 1) * HOUR_MS
            window = {}
            for sym, cs in ordered.items():
                a = bisect.bisect_left(keys[sym], lo_ts)
                b = bisect.bisect_left(keys[sym], decision_ts)
                window[sym] = cs[a:b]
            res = build_universe(window, decision_ts, min_turnover_usd=min_turnover_usd, lookback_hours=lookback_hours)
            cache[decision_ts] = {x["symbol"] for x in res["included"]}
        return cache[decision_ts]
    def gate_for(symbol):
        return lambda decision_ts: symbol in members(decision_ts)
    return gate_for

def make_universe_gate(candles_by_symbol, symbol, min_turnover_usd=60_000_000, lookback_hours=24):
    """Returns gate(decision_ts) -> True if symbol is in the point-in-time universe."""
    return make_universe_gate_factory(candles_by_symbol, min_turnover_usd, lookback_hours)(symbol)

def run_walk_forward(
    candles_by_symbol,
    strategy_factory,
    trade_size_usd=1000.0,
    max_holding_hours=24,
    slippage_multiplier=2.0,
    assumed_rate_per_8h=0.0001,
    funding_interval_hours=8,
    settlements_by_symbol=None,
    coverage_start_ts=None,
    coverage_end_ts=None,
    tick_size_by_symbol=None,
    warmup_hours=240,
    periods=None,
    regime_fn_by_symbol=None,
):
    results = {}
    stats_by_period = {}
    run_walk_forward.last_stats = stats_by_period
    gate_for = make_universe_gate_factory(candles_by_symbol)   # one shared universe cache for all symbols and periods
    for period_name, (p_start, p_end) in (periods or PERIODS).items():
        period_trades = []
        for symbol in sorted(candles_by_symbol.keys()):
            candles = candles_by_symbol.get(symbol) or []
            in_period = [c for c in candles if _is_confirmed(c) and p_start - int(warmup_hours) * HOUR_MS <= _candle_ts(c) < p_end]
            if not any(_candle_ts(c) >= p_start for c in in_period):
                continue
            if not in_period:
                continue
            gate = gate_for(symbol)
            strategy = strategy_factory(symbol)
            trades = run_backtest(
                in_period,
                strategy,
                start_ts=p_start,
                end_ts=p_end,
                trade_size_usd=trade_size_usd,
                max_holding_hours=max_holding_hours,
                slippage_multiplier=slippage_multiplier,
                assumed_rate_per_8h=assumed_rate_per_8h,
                funding_interval_hours=funding_interval_hours,
                settlements=(settlements_by_symbol or {}).get(symbol),
                coverage_start_ts=coverage_start_ts,
                coverage_end_ts=coverage_end_ts,
                stats=stats_by_period.setdefault(period_name, {}),
                universe_gate=gate,
                tick_size=(tick_size_by_symbol or {}).get(symbol),
                warmup_hours=warmup_hours,
                **({"regime": regime_fn_by_symbol[symbol]} if regime_fn_by_symbol and symbol in regime_fn_by_symbol else {}),
            )
            for tr in trades:
                tr["symbol"] = symbol
                tr["period"] = period_name
            period_trades.extend(trades)
        results[period_name] = period_trades
    return results

def _max_drawdown(returns):
    if not returns:
        return 0.0
    equity = 1.0
    peak = 1.0
    max_dd = 0.0
    for r in returns:
        equity *= 1.0 + float(r)
        if equity > peak:
            peak = equity
        if peak > 0:
            dd = (peak - equity) / peak
            if dd > max_dd:
                max_dd = dd
    return max_dd

def _sharpe_per_trade(returns):
    if len(returns) < 2:
        return 0.0
    mean = statistics.mean(returns)
    stdev = statistics.stdev(returns)  # sample stdev (n-1), conservative
    if stdev == 0:
        return 0.0
    return mean / stdev

def _profit_factor(returns):
    wins = sum(r for r in returns if r > 0)
    losses = -sum(r for r in returns if r < 0)
    if losses == 0:
        return float("inf") if wins > 0 else 0.0
    return wins / losses

def bootstrap_mean_zero(returns, n_iter=5000, seed=12345):
    if len(returns) < 2:
        return {"p_value": 1.0, "observed_sharpe": 0.0, "n_iter": int(n_iter)}
    rng = random.Random(seed)
    observed = _sharpe_per_trade(returns)
    mean = statistics.mean(returns)
    centered = [r - mean for r in returns]
    n = len(centered)
    count_ge = 0
    for _ in range(int(n_iter)):
        sample = [rng.choice(centered) for _ in range(n)]
        s = _sharpe_per_trade(sample)
        if s >= observed:
            count_ge += 1
    p = (count_ge + 1) / (int(n_iter) + 1)
    return {"p_value": p, "observed_sharpe": observed, "n_iter": int(n_iter)}

def random_signal_test(candles, strategy, n_random=None, seed=None, trade_size_usd=1000.0,
                       max_holding_hours=24, slippage_multiplier=2.0, assumed_rate_per_8h=0.0001,
                       funding_interval_hours=8, settlements=None, coverage_start_ts=None,
                       coverage_end_ts=None, run_kwargs=None):
    """Single-symbol random-signal gate (PREREG 10.4). Thin wrapper over backtest/random_gate.py:
    the null uses the same candle window, the same costs and the same exit simulator as the real arm."""
    from backtest import random_gate
    kw = dict(
        trade_size_usd=trade_size_usd,
        max_holding_hours=max_holding_hours,
        slippage_multiplier=slippage_multiplier,
        assumed_rate_per_8h=assumed_rate_per_8h,
        funding_interval_hours=funding_interval_hours,
        settlements=settlements,
        coverage_start_ts=coverage_start_ts,
        coverage_end_ts=coverage_end_ts,
    )
    kw.update(run_kwargs or {})
    real_trades = run_backtest(candles, strategy, **kw)
    start_ts = kw.get("start_ts")
    if start_ts is None:
        start_ts = _candle_ts(candles[0]) if candles else 0
    end_ts = kw.get("end_ts")
    if end_ts is None:
        end_ts = _candle_ts(candles[-1]) + HOUR_MS if candles else 0
    symbol = "SINGLE"
    for t in real_trades:
        t["symbol"] = symbol
        t["period"] = "run"
    windows = random_gate.build_windows({symbol: candles}, {"run": (start_ts, end_ts)}, kw.get("warmup_hours", 0))
    costs = {
        "trade_size_usd": kw["trade_size_usd"],
        "max_holding_hours": kw["max_holding_hours"],
        "slippage_multiplier": kw["slippage_multiplier"],
        "assumed_rate_per_8h": kw["assumed_rate_per_8h"],
        "funding_interval_hours": kw["funding_interval_hours"],
        "coverage_start_ts": kw.get("coverage_start_ts"),
        "coverage_end_ts": kw.get("coverage_end_ts"),
        "tick_size_by_symbol": {symbol: kw.get("tick_size")},
        "settlements_by_symbol": {symbol: kw.get("settlements")},
    }
    draws = random_gate.DEFAULT_DRAWS if n_random is None else n_random
    sd = random_gate.DEFAULT_SEED if seed is None else seed
    return random_gate.random_signal_gate(real_trades, windows, n_random=draws, seed=sd, costs=costs)


def evaluate(trades, n_trials=1, bootstrap=None, random_test=None, gates=None, var_sr=None):
    returns = [float(t["net_return"]) for t in trades]
    n = len(returns)
    sharpe = _sharpe_per_trade(returns) if n >= 2 else 0.0
    pf = _profit_factor(returns)
    _ordered = sorted(trades, key=lambda t: (t.get("exit_ts", 0), t.get("entry_ts", 0)))
    _periods = sorted({t.get("period") for t in _ordered if t.get("period")})
    if _periods:
        max_dd = max(_max_drawdown([float(t["net_return"]) for t in _ordered if t.get("period") == p]) for p in _periods)
    else:
        max_dd = _max_drawdown([float(t["net_return"]) for t in _ordered])
    assumed = sum(1 for t in trades if str(t.get("funding_source", "assumed")) == "assumed")
    assumed_share = (assumed / n) if n else 0.0
    dsr = _deflated_sharpe_value(sharpe, n, n_trials=n_trials, returns=returns, var_sr=var_sr)
    if gates is None:
        gates = {
            "min_trades_total": 120,
            "min_trades_judgment": 40,
            "sharpe_per_trade_gt": 0.15,
            "dsr_gt": 0.95,
            "max_drawdown_lt": 0.25,
            "bootstrap_p_lt": 0.05,
            "random_p_lt": 0.05,
        }
    judgment_trades = [t for t in trades if t.get("period") == "judgment"]
    judgment_returns = [float(t["net_return"]) for t in judgment_trades]
    judgment_profitable = sum(judgment_returns) > 0 if judgment_returns else False
    gate_results = {}
    gate_results["min_trades_total"] = {
        "passed": n >= int(gates["min_trades_total"]),
        "value": n,
        "threshold": int(gates["min_trades_total"]),
        "reason": "total trades %d, need >= %d" % (n, int(gates["min_trades_total"])),
    }
    gate_results["min_trades_judgment"] = {
        "passed": len(judgment_trades) >= int(gates["min_trades_judgment"]),
        "value": len(judgment_trades),
        "threshold": int(gates["min_trades_judgment"]),
        "reason": "judgment trades %d, need >= %d" % (len(judgment_trades), int(gates["min_trades_judgment"])),
    }
    gate_results["sharpe_per_trade"] = {
        "passed": sharpe > float(gates["sharpe_per_trade_gt"]),
        "value": sharpe,
        "threshold": float(gates["sharpe_per_trade_gt"]),
        "reason": "sharpe per trade %.4f, need > %.4f" % (sharpe, float(gates["sharpe_per_trade_gt"])),
    }
    if dsr is None:
        gate_results["deflated_sharpe"] = {
            "passed": False,
            "value": None,
            "threshold": float(gates["dsr_gt"]),
            "reason": "deflated_sharpe unavailable, cannot pass",
        }
    else:
        gate_results["deflated_sharpe"] = {
            "passed": dsr > float(gates["dsr_gt"]),
            "value": dsr,
            "threshold": float(gates["dsr_gt"]),
            "reason": "DSR %.4f, need > %.4f" % (dsr, float(gates["dsr_gt"])),
        }
    gate_results["max_drawdown"] = {
        "passed": max_dd < float(gates["max_drawdown_lt"]),
        "value": max_dd,
        "threshold": float(gates["max_drawdown_lt"]),
        "reason": "max drawdown %.4f, need < %.4f" % (max_dd, float(gates["max_drawdown_lt"])),
    }
    gate_results["judgment_profitable"] = {
        "passed": bool(judgment_profitable),
        "value": sum(judgment_returns),
        "threshold": 0.0,
        "reason": "judgment net %.4f, need > 0" % sum(judgment_returns),
    }
    if bootstrap is not None:
        gate_results["bootstrap_mean_zero"] = {
            "passed": float(bootstrap.get("p_value", 1.0)) < float(gates["bootstrap_p_lt"]),
            "value": float(bootstrap.get("p_value", 1.0)),
            "threshold": float(gates["bootstrap_p_lt"]),
            "reason": "bootstrap p %.4f, need < %.4f" % (float(bootstrap.get("p_value", 1.0)), float(gates["bootstrap_p_lt"])),
        }
    else:
        gate_results["bootstrap_mean_zero"] = {
            "passed": False,
            "value": None,
            "threshold": float(gates["bootstrap_p_lt"]),
            "reason": "bootstrap not run, cannot pass",
        }
    if random_test is not None:
        gate_results["random_signal"] = {
            "passed": float(random_test.get("p_value", 1.0)) < float(gates["random_p_lt"]),
            "value": float(random_test.get("p_value", 1.0)),
            "threshold": float(gates["random_p_lt"]),
            "reason": "random-signal p %.4f, need < %.4f" % (float(random_test.get("p_value", 1.0)), float(gates["random_p_lt"])),
        }
    else:
        gate_results["random_signal"] = {
            "passed": False,
            "value": None,
            "threshold": float(gates["random_p_lt"]),
            "reason": "random-signal test not run, cannot pass",
        }
    overall = all(g["passed"] for g in gate_results.values())
    return {
        "n_trades": n,
        "n_trades_judgment": len(judgment_trades),
        "sharpe_per_trade": sharpe,
        "profit_factor": pf,
        "max_drawdown": max_dd,
        "total_net": sum(returns),
        "assumed_share": assumed_share,
        "assumed_count": assumed,
        "deflated_sharpe": dsr,
        "gates": gate_results,
        "verdict": "PASS" if overall else "FAIL",
    }

def append_trial_log(entry, trial_log_path):
    if not trial_log_path:
        raise ValueError("trial_log_path is required: evaluation cannot run without logging")
    directory = os.path.dirname(os.path.abspath(trial_log_path))
    if directory:
        os.makedirs(directory, exist_ok=True)
    existing = []
    if os.path.exists(trial_log_path):
        try:
            with open(trial_log_path, "r", encoding="utf-8") as f:
                existing = json.load(f)
        except (json.JSONDecodeError, OSError):
            existing = []
    if not isinstance(existing, list):
        existing = [existing]
    existing.append(entry)
    with open(trial_log_path, "w", encoding="utf-8") as f:
        json.dump(existing, f, indent=2, ensure_ascii=False)
    return entry

def evaluate_and_log(
    trades,
    candidate,
    trial_log_path,
    n_trials=1,
    bootstrap=None,
    random_test=None,
    gates=None,
    extra=None,
):
    if not trial_log_path:
        raise ValueError("trial_log_path is required: evaluation cannot run without logging")
    if not candidate:
        raise ValueError("candidate is required for trial log")
    result = evaluate(trades, n_trials=n_trials, bootstrap=bootstrap, random_test=random_test, gates=gates)
    entry = {
        "candidate": str(candidate),
        "verdict": result["verdict"],
        "n_trades": result["n_trades"],
        "n_trades_judgment": result["n_trades_judgment"],
        "sharpe_per_trade": result["sharpe_per_trade"],
        "profit_factor": result["profit_factor"],
        "max_drawdown": result["max_drawdown"],
        "total_net": result["total_net"],
        "assumed_share": result["assumed_share"],
        "deflated_sharpe": result["deflated_sharpe"],
        "gates": result["gates"],
        "extra": extra or {},
    }
    append_trial_log(entry, trial_log_path)
    return result

class RandomSignalStrategy:
    def __init__(self, seed=12345, every_n=50, stop_pct=0.01, target_pct=0.01):
        self._stop_pct = float(stop_pct)
        self._target_pct = float(target_pct)
        self._rng = random.Random(seed)
        self._every_n = int(every_n)
        self._count = 0

    def signal(self, candles_up_to_t, regime):
        self._count += 1
        if self._count % self._every_n != 0:
            return None
        if not candles_up_to_t:
            return None
        last = candles_up_to_t[-1]
        close = _candle_close(last)
        side = self._rng.choice(["long", "short"])
        if side == "long":
            stop = close * (1.0 - self._stop_pct)
            targets = [close * (1.0 + self._target_pct)]
        else:
            stop = close * (1.0 + self._stop_pct)
            targets = [close * (1.0 - self._target_pct)]
        return {"side": side, "entry_ts": _candle_ts(last) + HOUR_MS, "stop": stop, "targets": targets}

class DummyRandomStrategy(RandomSignalStrategy):
    pass
