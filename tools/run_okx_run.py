"""The single entry point for a real-data run.

Two separate steps, on purpose:

  fetch  downloads OKX 1H candles for the pool, plus the per-symbol tick size. Network only. Writes
         data files, produces no result.
  run    runs the frozen pipeline on those files, writes results and a summary, and appends the run
         ledger.

Guards on `run`:
  * it refuses without --confirm-owner-go and without --commit;
  * it refuses when the checkout is dirty, or when --commit does not match git HEAD;
  * the ledger refuses a second completed run on the same judgment year (owner: one run only);
  * a failing data-integrity check aborts before anything is evaluated.

Usage
  python -m tools.run_okx_run fetch --symbols symbols.txt --data-dir data/okx --start 1577836800000 --end 1798761600000
  python -m tools.run_okx_run run --candles data/candles.json --tick-sizes data/tick_sizes.json \\
      --commit <sha> --confirm-owner-go --out runs/2026-12-05

Nothing here is a result by itself. No number produced by this script may be shown in the app before
the paper-trading phase (PREREG A.5).
"""
import argparse
import json
import os
import subprocess
import sys
import time

from backtest import runner as R
from backtest import pipeline as P

JUDGMENT_YEAR = 2025
PERIODS = dict(R.PERIODS)

class GuardError(RuntimeError):
    pass

def _stringify_keys(obj):
    if isinstance(obj, dict):
        return {str(k): _stringify_keys(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_stringify_keys(v) for v in obj]
    return obj

def load_candles(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except OSError as e:
        raise GuardError("cannot read candles file: %s" % e)
    except json.JSONDecodeError as e:
        raise GuardError("candles file is not valid JSON: %s" % e)
    if not isinstance(data, dict) or not data:
        raise GuardError("candles file must be a non-empty object of symbol -> candle rows")
    if "BTCUSDT" not in data:
        raise GuardError("BTCUSDT is required: the regime classifier uses it as the market series")
    return data

def load_tick_sizes(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except OSError as e:
        raise GuardError("cannot read tick size file: %s" % e)
    except json.JSONDecodeError as e:
        raise GuardError("tick size file is not valid JSON: %s" % e)
    if not isinstance(data, dict) or not data:
        raise GuardError("tick size file must be a non-empty object of symbol -> tick size")
    return data

def check_commit(commit, repo_dir="."):
    """Records the exact code commit. If a git checkout is present it must be clean and must match."""
    info = {"commit": str(commit or ""), "git_head": None, "clean": None, "checked": False}
    if not info["commit"]:
        raise GuardError("--commit is required: the run must record the exact code commit it uses")
    try:
        head = subprocess.check_output(["git", "-C", repo_dir, "rev-parse", "HEAD"], stderr=subprocess.DEVNULL).decode().strip()
        dirty = subprocess.check_output(["git", "-C", repo_dir, "status", "--porcelain", "--untracked-files=no"], stderr=subprocess.DEVNULL).decode().strip()
    except (OSError, subprocess.CalledProcessError):
        return info          # not a git checkout: the caller's commit string is all we have, and it is recorded
    info["git_head"] = head
    info["clean"] = (dirty == "")
    info["checked"] = True
    if not info["clean"]:
        raise GuardError("working tree is dirty: commit first, then run, so the commit hash means something")
    if not (head.startswith(info["commit"]) or info["commit"].startswith(head)):
        raise GuardError("--commit %s does not match git HEAD %s" % (info["commit"], head))
    return info

def ledger_guard(ledger_path, judgment_year=JUDGMENT_YEAR):
    """One run only on the judgment year. Reads the append-only ledger."""
    if not ledger_path or not os.path.exists(ledger_path):
        return []
    with open(ledger_path, "r", encoding="utf-8") as f:
        try:
            entries = json.load(f)
        except json.JSONDecodeError:
            raise GuardError("run ledger is unreadable: refusing to guess whether a run already happened")
    if not isinstance(entries, list):
        raise GuardError("run ledger is not a list: refusing to continue")
    for e in entries:
        if int(e.get("judgment_year", -1)) == int(judgment_year) and e.get("status") == "completed":
            raise GuardError("a completed run already exists for judgment year %s (run id %s, commit %s)"
                             % (judgment_year, e.get("run_id"), e.get("commit")))
    return entries

def append_ledger(ledger_path, entry):
    if not ledger_path:
        raise GuardError("a ledger path is required: a run that is not logged does not exist")
    entries = []
    if os.path.exists(ledger_path):
        with open(ledger_path, "r", encoding="utf-8") as f:
            entries = json.load(f)
        if not isinstance(entries, list):
            entries = []
    entries.append(entry)
    os.makedirs(os.path.dirname(os.path.abspath(ledger_path)), exist_ok=True)
    with open(ledger_path, "w", encoding="utf-8") as f:
        json.dump(entries, f, indent=2, ensure_ascii=False)
    return entry

def _pct(x):
    return "%.4f" % float(x) if isinstance(x, (int, float)) else "n/a"

def summary_markdown(out, meta):
    lines = []
    lines.append("# Real-data run summary")
    lines.append("")
    lines.append("Commit: `%s`  " % meta.get("commit"))
    lines.append("Git HEAD: `%s` (clean: %s)  " % (meta.get("git_head"), meta.get("clean")))
    lines.append("Run id: %s  " % meta.get("run_id"))
    lines.append("Data source: OKX 1H candles. Symbols: %s.  " " " % meta.get("n_symbols"))
    lines.append("Periods (UTC): %s  " % meta.get("periods"))
    lines.append("Trials N: %s (stress runs are not trials)  " % out.get("n_trials"))
    lines.append("")
    lines.append("Wording: **%s**" % out.get("wording"))
    lines.append("")
    lines.append("| target | trades | judgment trades | Sharpe/trade | DSR | bootstrap p | random p | sized max DD | judgment net | assumed share | verdict 1x | verdict 3x |")
    lines.append("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for r in sorted(out.get("targets", {}), key=lambda x: float(x)):
        v = out["targets"][r]
        ev = v["evaluation"]
        g = ev["gates"]
        s3 = v.get("funding_stress", {}).get("3.0x", {}).get("evaluation", {})
        lines.append("| %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
            r, ev["n_trades"], ev["n_trades_judgment"], _pct(ev["sharpe_per_trade"]),
            _pct(ev["deflated_sharpe"]), _pct(g["bootstrap_mean_zero"]["value"]), _pct(g["random_signal"]["value"]),
            _pct(v["sized_max_drawdown"]), _pct(g["judgment_profitable"]["value"]), _pct(ev["assumed_share"]),
            ev["verdict"], s3.get("verdict", "n/a")))
    lines.append("")
    surv = out.get("survivorship") or {}
    cov = out.get("coverage") or {}
    rs = out.get("regime_stats") or {}
    listed_late = [x["symbol"] for x in surv.get("listing", []) if x.get("note") == "listed_after_history_start"]
    ended_early = [x["symbol"] for x in surv.get("ended", []) if x.get("note") == "data_ended_before_history_end"]
    skipped_universe = sum(int(v.get("rejected_not_in_universe", 0)) for v in rs.values() if isinstance(v, dict))
    dq = out.get("data_quality") or {}
    lines.append("## Data quality")
    lines.append("")
    lines.append("- Gaps: %s symbols, %s gaps in total, worst %s bars (%s)." % (dq.get("symbols_with_gaps"),
                 dq.get("total_gaps"), dq.get("worst_gap_bars"), dq.get("worst_gap_symbol")))
    lines.append("- Policy: %s" % dq.get("gap_policy"))
    lines.append("")
    lines.append("## Drawdown by walk-forward window (PREREG 13)")
    lines.append("")
    for _r in sorted(out.get("targets", {}), key=lambda x: float(x)):
        _pp = out["targets"][_r].get("per_period", {})
        _parts = ["%s: dd %.4f, n %s, net %s" % (_k, _v.get("max_drawdown", 0.0), _v.get("n"), _pct(_v.get("net_sum"))) for _k, _v in _pp.items()]
        lines.append("- R%s - %s" % (_r, "; ".join(_parts) or "n/a"))
    lines.append("")
    lines.append("## Universe coverage (PREREG 4, 6, 17.2)")
    lines.append("")
    lines.append("- Symbols that listed after history start: %s" % (", ".join(listed_late) or "none"))
    lines.append("- Symbols whose data ended before history end: %s" % (", ".join(ended_early) or "none"))
    lines.append("- Signals skipped because the symbol was outside the point-in-time universe: %s" % skipped_universe)
    lines.append("- Coins absent from OKX entirely (delisted, no candles) cannot be recovered and are not in this table.")
    lines.append("")
    lines.append("| symbol | first candle | last candle | candles in judgment year |")
    lines.append("|---|---|---|---|")
    for _s in sorted(cov):
        _c = cov[_s]
        _first = time.strftime("%Y-%m-%d", time.gmtime(_c["first_candle_ts"] / 1000)) if _c.get("first_candle_ts") else "n/a"
        _last = time.strftime("%Y-%m-%d", time.gmtime(_c["last_candle_ts"] / 1000)) if _c.get("last_candle_ts") else "n/a"
        lines.append("| %s | %s | %s | %s |" % (_s, _first, _last, _c.get("per_period", {}).get("judgment", "n/a")))
    lines.append("")
    lines.append("A symbol with no candles before its listing cannot be traded before it lists: the point-in-time universe gate excludes it, and those skips are counted above.")
    lines.append("")
    lines.append("## What this is not")
    lines.append("")
    lines.append("- Not proof of edge. The only allowed wording is \"passed pre-registered gates, not yet proven\" (PREREG 18.11).")
    lines.append("- No paper trading yet. No live signal. Nothing from this run may be shown in the app before the paper phase (PREREG A.5).")
    lines.append("- The regime thresholds were set while looking at 2020-2026 candles, so the Judgment year is held out for strategy results and parameters but not for the regime thresholds (PREREG 21.4).")
    lines.append("- Survivorship: FTT and SRM are unavailable on OKX, so the result is optimistic by an unknown amount (PREREG 6).")
    lines.append("- Funding: OKX funding history starts about 2026-09-02, so every trade in this run is assumed funding; the 3x stress is reported next to the base result (PREREG 10.8).")
    lines.append("")
    return "\n".join(lines)

def file_hashes(paths):
    import hashlib
    out = {}
    for name, path in (paths or {}).items():
        try:
            h = hashlib.sha256()
            with open(path, "rb") as f:
                for chunk in iter(lambda: f.read(1 << 20), b""):
                    h.update(chunk)
            out[name] = {"path": os.path.abspath(path), "sha256": h.hexdigest(), "bytes": os.path.getsize(path)}
        except OSError as e:
            out[name] = {"path": os.path.abspath(path), "error": str(e)}
    return out

def run_real(candles_by_symbol, tick_size_by_symbol, out_dir, commit, judgment_year=JUDGMENT_YEAR,
             trial_log_path=None, ledger_path=None, repo_dir=".", bootstrap_iter=2000, random_draws=None,
             funding_stress=(1.0, 3.0), confirm=False, input_files=None):
    if not confirm:
        raise GuardError("refusing to run: the owner's explicit go (--confirm-owner-go) is required")
    commit_info = check_commit(commit, repo_dir=repo_dir)
    if int(judgment_year) != JUDGMENT_YEAR:
        raise GuardError("judgment year must be %s: the frozen periods define it" % JUDGMENT_YEAR)
    ledger_path = ledger_path or os.path.join(out_dir, "..", "ledger.json")
    ledger_guard(ledger_path, judgment_year)
    os.makedirs(out_dir, exist_ok=True)
    trial_log_path = trial_log_path or os.path.join(out_dir, "trial_log.json")
    run_id = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    started = time.time()
    out = P.run_pipeline(
        candles_by_symbol, tick_size_by_symbol, trial_log_path,
        periods=PERIODS, allow_real_run=True, bootstrap_iter=bootstrap_iter,
        random_draws=random_draws, funding_stress=funding_stress,
    )
    meta = {
        "commit": commit_info["commit"], "git_head": commit_info["git_head"], "clean": commit_info["clean"],
        "run_id": run_id, "judgment_year": int(judgment_year), "n_symbols": len(candles_by_symbol),
        "periods": {k: list(v) for k, v in PERIODS.items()}, "seconds": round(time.time() - started, 1),
        "funding_stress": list(funding_stress), "data_source": "OKX 1H",
        "input_files": file_hashes(input_files),
    }
    payload = {"meta": meta, "result": out}
    with open(os.path.join(out_dir, "results.json"), "w", encoding="utf-8") as f:
        json.dump(_stringify_keys(payload), f, indent=2, ensure_ascii=False)
    with open(os.path.join(out_dir, "survivorship.json"), "w", encoding="utf-8") as f:
        json.dump({"survivorship": out.get("survivorship"), "coverage": out.get("coverage")}, f, indent=2, ensure_ascii=False)
    with open(os.path.join(out_dir, "summary.md"), "w", encoding="utf-8") as f:
        f.write(summary_markdown(out, meta))
    append_ledger(ledger_path, {
        "run_id": run_id, "status": "completed", "commit": meta["commit"], "git_head": meta["git_head"],
        "judgment_year": int(judgment_year), "n_trials": out.get("n_trials"),
        "n_symbols": meta["n_symbols"], "out_dir": os.path.abspath(out_dir),
        "verdicts": {str(r): v.get("verdict_all_stress") for r, v in out.get("targets", {}).items()},
        "wording": out.get("wording"), "finished_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    })
    return out, meta

def canonical_symbols(raw_symbols):
    """Any accepted spelling (BTCUSDT, BTC-USDT-SWAP, lowercase) becomes the one key used everywhere."""
    from data import okx_client
    out = []
    for s in raw_symbols:
        try:
            canon = okx_client.from_okx_symbol(okx_client.to_okx_symbol(s))
        except ValueError as e:
            raise GuardError("bad symbol %r: %s" % (s, e))
        if canon not in out:
            out.append(canon)
    return out

def tick_map_from_instruments(instruments):
    """OKX /public/instruments returns a LIST of dicts (get_instruments already unwraps .data).
    Accepts either shape so this cannot break the run again."""
    from data import okx_client
    items = instruments.get("data", []) if isinstance(instruments, dict) else (instruments or [])
    tick = {}
    for item in items:
        if not isinstance(item, dict):
            continue
        try:
            sym = okx_client.from_okx_symbol(item["instId"])
            tick[sym] = float(item["tickSz"])
        except (ValueError, KeyError, TypeError):
            continue
    return tick

def cmd_fetch(args):
    from data import okx_client
    raw = []
    with open(args.symbols, "r", encoding="utf-8") as f:
        for line in f:
            s = line.strip()
            if s and not s.startswith("#"):
                raw.append(s)
    if not raw:
        raise GuardError("no symbols in %s" % args.symbols)
    symbols = canonical_symbols(raw)
    if "BTCUSDT" not in symbols:
        raise GuardError("BTCUSDT is required: the regime classifier uses it as the market series")
    os.makedirs(args.data_dir, exist_ok=True)
    candles = {}
    report = []
    for sym in symbols:
        inst = okx_client.to_okx_symbol(sym)
        res = okx_client.candles_history(inst, "1H", int(args.start), int(args.end), data_dir=args.data_dir)
        candles[sym] = res["candles"]
        report.append({"symbol": sym, "candles": len(res["candles"]), "gaps": len(res["gaps"]), "complete": res["complete"]})
        print("%-12s candles=%5d gaps=%d complete=%s" % (sym, len(res["candles"]), len(res["gaps"]), res["complete"]))
    tick = tick_map_from_instruments(okx_client.get_instruments("SWAP"))
    missing = [s for s in symbols if s not in tick]
    if missing:
        raise GuardError("no tick size for: %s" % ", ".join(missing))
    with open(os.path.join(args.data_dir, "candles.json"), "w", encoding="utf-8") as f:
        json.dump(candles, f)
    with open(os.path.join(args.data_dir, "tick_sizes.json"), "w", encoding="utf-8") as f:
        json.dump({s: tick[s] for s in symbols}, f, indent=2)
    incomplete = [r["symbol"] for r in report if not r["complete"]]
    print(json.dumps({"symbols": len(symbols), "candles_file": os.path.join(args.data_dir, "candles.json"),
                      "incomplete": incomplete}, indent=2))
    return 0

def cmd_run(args):
    candles = load_candles(args.candles)
    tick = load_tick_sizes(args.tick_sizes)
    try:
        out, meta = run_real(candles, tick, args.out, args.commit, trial_log_path=args.trial_log,
                             ledger_path=args.ledger, repo_dir=args.repo_dir, bootstrap_iter=args.bootstrap_iter,
                             random_draws=args.random_draws, confirm=args.confirm_owner_go,
                             input_files={"candles": args.candles, "tick_sizes": args.tick_sizes})
    except P.IntegrityError as e:
        raise GuardError("data integrity check failed, run aborted before any evaluation: %s" % str(e)[:2000])
    print(summary_markdown(out, meta))
    return 0

def main(argv=None):
    ap = argparse.ArgumentParser(prog="run_okx_run", description="OKX real-data run entry point (see PREREG Appendix A).")
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fetch", help="download OKX 1H candles and tick sizes")
    f.add_argument("--symbols", required=True)
    f.add_argument("--data-dir", default="data/okx")
    f.add_argument("--start", required=True)
    f.add_argument("--end", required=True)
    f.set_defaults(func=cmd_fetch)
    r = sub.add_parser("run", help="run the frozen pipeline on downloaded data")
    r.add_argument("--candles", required=True)
    r.add_argument("--tick-sizes", required=True)
    r.add_argument("--commit", required=True)
    r.add_argument("--confirm-owner-go", action="store_true")
    r.add_argument("--out", required=True)
    r.add_argument("--trial-log", default=None)
    r.add_argument("--ledger", default="runs/ledger.json")
    r.add_argument("--repo-dir", default=".")
    r.add_argument("--bootstrap-iter", type=int, default=2000)
    r.add_argument("--random-draws", type=int, default=None)
    r.set_defaults(func=cmd_run)
    args = ap.parse_args(argv)
    try:
        return args.func(args)
    except GuardError as e:
        print("REFUSED: %s" % e, file=sys.stderr)
        return 2

if __name__ == "__main__":
    sys.exit(main())
