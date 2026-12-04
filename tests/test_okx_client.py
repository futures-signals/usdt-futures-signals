import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from data.okx_client import (
    BAR_INTERVAL_MS,
    from_okx_symbol,
    normalize_candles,
    to_okx_symbol,
    candles_history,
)

def _candle(ts, close=100.0):
    return [str(ts), str(close), str(close + 1), str(close - 1), str(close), "10", "1000", "100000", "1"]

class TestSymbolMapping(unittest.TestCase):
    def test_to_okx(self):
        self.assertEqual(to_okx_symbol("BTCUSDT"), "BTC-USDT-SWAP")
        self.assertEqual(to_okx_symbol("ethusdt"), "ETH-USDT-SWAP")
        self.assertEqual(to_okx_symbol("BTC-USDT-SWAP"), "BTC-USDT-SWAP")

    def test_from_okx(self):
        self.assertEqual(from_okx_symbol("BTC-USDT-SWAP"), "BTCUSDT")
        self.assertEqual(from_okx_symbol("SOL-USDT-SWAP"), "SOLUSDT")

    def test_roundtrip(self):
        for sym in ["BTCUSDT", "ETHUSDT", "SOLUSDT", "DOGEUSDT"]:
            self.assertEqual(from_okx_symbol(to_okx_symbol(sym)), sym)

class TestNormalizeCandles(unittest.TestCase):
    def test_reverses_newest_first_order(self):
        interval = BAR_INTERVAL_MS["1H"]
        base = 1700000000000
        newest_first = [_candle(base + 2 * interval), _candle(base + interval), _candle(base)]
        candles, gaps = normalize_candles(newest_first, interval)
        self.assertEqual([int(c[0]) for c in candles], [base, base + interval, base + 2 * interval])
        self.assertEqual(gaps, [])

    def test_removes_duplicates_keeps_first(self):
        interval = BAR_INTERVAL_MS["1H"]
        base = 1700000000000
        raw = [_candle(base + interval, close=101.0), _candle(base + interval, close=999.0), _candle(base, close=100.0)]
        candles, gaps = normalize_candles(raw, interval)
        self.assertEqual(len(candles), 2)
        self.assertEqual(candles[1][1], "101.0")
        self.assertEqual(gaps, [])

    def test_detects_gap(self):
        interval = BAR_INTERVAL_MS["1H"]
        base = 1700000000000
        raw = [_candle(base), _candle(base + 3 * interval)]
        candles, gaps = normalize_candles(raw, interval)
        self.assertEqual(len(candles), 2)
        self.assertEqual(len(gaps), 1)
        self.assertEqual(gaps[0]["from_ts"], base)
        self.assertEqual(gaps[0]["to_ts"], base + 3 * interval)
        self.assertEqual(gaps[0]["missing_bars"], 2)

    def test_detects_gap_in_15m(self):
        interval = BAR_INTERVAL_MS["15m"]
        base = 1700000000000
        raw = [_candle(base), _candle(base + 2 * interval)]
        _, gaps = normalize_candles(raw, interval)
        self.assertEqual(len(gaps), 1)
        self.assertEqual(gaps[0]["missing_bars"], 1)

    def test_no_gap_for_exact_interval(self):
        interval = BAR_INTERVAL_MS["1H"]
        base = 1700000000000
        raw = [_candle(base + i * interval) for i in range(5)]
        _, gaps = normalize_candles(raw, interval)
        self.assertEqual(gaps, [])

class TestCandlesHistoryNoNetwork(unittest.TestCase):
    def test_uses_after_paging_and_saves_and_skips_second_run(self):
        interval = BAR_INTERVAL_MS["1H"]
        base = 1700000000000
        end = base + 5 * interval
        start = base
        pages = [
            {"data": [_candle(end - interval), _candle(end - 2 * interval)]},
            {"data": [_candle(end - 3 * interval), _candle(end - 4 * interval)]},
            {"data": [_candle(end - 5 * interval)]},
        ]
        calls = []

        def fake_get(path, params=None):
            calls.append(params)
            return pages.pop(0) if pages else {"data": []}

        with tempfile.TemporaryDirectory() as tmp:
            first = candles_history(
                "BTC-USDT-SWAP", "1H", start, end, data_dir=tmp, get_fn=fake_get
            )
            self.assertFalse(first["skipped"])
            self.assertTrue(first["complete"])
            self.assertEqual(len(first["candles"]), 5)
            self.assertEqual(
                [int(c[0]) for c in first["candles"]],
                [base, base + interval, base + 2 * interval, base + 3 * interval, base + 4 * interval],
            )
            self.assertTrue(os.path.exists(first["file"]))
            self.assertTrue(os.path.exists(os.path.join(tmp, "manifest.json")))
            calls_before = len(calls)
            second = candles_history(
                "BTC-USDT-SWAP", "1H", start, end, data_dir=tmp, get_fn=fake_get
            )
            self.assertTrue(second["skipped"])
            self.assertEqual(len(calls), calls_before)
            self.assertEqual(len(second["candles"]), 5)

class TestApiErrorNotTruncation(unittest.TestCase):
    def test_error_code_raises_instead_of_marking_complete(self):
        def fake(path, params):
            return {"code": "50011", "msg": "Too many requests", "data": []}
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(RuntimeError):
                candles_history("BTC-USDT-SWAP", "1H", 0, 10 * 3600 * 1000, data_dir=d, get_fn=fake)
            self.assertFalse(os.path.exists(os.path.join(d, "manifest.json")))

if __name__ == "__main__":
    unittest.main()


class RetryAndResumeTests(unittest.TestCase):
    def _opener(self, outcomes):
        import io, json, urllib.error
        calls = {"n": 0}
        class R:
            def __init__(s, body): s.b = body
            def read(s): return s.b
            def __enter__(s): return s
            def __exit__(s, *a): return False
        def opener(req):
            o = outcomes[min(calls["n"], len(outcomes) - 1)]; calls["n"] += 1
            if isinstance(o, Exception): raise o
            return R(json.dumps(o).encode())
        return opener, calls
    def test_retries_429_5xx_timeout_then_succeeds_with_backoff(self):
        import urllib.error
        from data import okx_client as K
        h = lambda c: urllib.error.HTTPError("u", c, "x", {}, None)
        op, calls = self._opener([h(429), h(503), TimeoutError(), {"code": "0", "data": [1]}]); sl = []
        r = K._get("/x", opener=op, sleep=sl.append)
        self.assertEqual(r["data"], [1]); self.assertEqual(calls["n"], 4); self.assertEqual(sl, [1.0, 2.0, 4.0])
    def test_gives_up_after_max_tries_and_does_not_retry_404(self):
        import urllib.error
        from data import okx_client as K
        h = lambda c: urllib.error.HTTPError("u", c, "x", {}, None)
        op, calls = self._opener([h(500)])
        with self.assertRaises(urllib.error.HTTPError): K._get("/x", opener=op, sleep=lambda s: None, max_tries=3)
        self.assertEqual(calls["n"], 3)
        op, calls = self._opener([h(404)])
        with self.assertRaises(urllib.error.HTTPError): K._get("/x", opener=op, sleep=lambda s: None)
        self.assertEqual(calls["n"], 1)
    def test_okx_error_code_raises_for_instruments_and_tickers(self):
        from data import okx_client as K
        op, calls = self._opener([{"code": "51001", "msg": "bad", "data": []}])
        with self.assertRaises(K.OKXError): K._get("/x", opener=op, sleep=lambda s: None)
        self.assertEqual(calls["n"], 1)
        orig = K._get
        K._get = lambda path, params=None: {"code": "51001", "msg": "bad", "data": []} if False else (_ for _ in ()).throw(K.OKXError("51001", "bad"))
        try:
            with self.assertRaises(K.OKXError): K.get_instruments()
            with self.assertRaises(K.OKXError): K.get_tickers()
        finally: K._get = orig
    def test_temporary_okx_code_is_retried(self):
        from data import okx_client as K
        op, calls = self._opener([{"code": "50011", "msg": "too many"}, {"code": "0", "data": []}])
        K._get("/x", opener=op, sleep=lambda s: None); self.assertEqual(calls["n"], 2)
    def test_normalize_prefers_confirmed_duplicate(self):
        from data import okx_client as K
        raw = [["3600000", "1", "2", "0.5", "1.5", "1", "1", "1", "0"], ["3600000", "1", "2", "0.5", "1.7", "1", "1", "1", "1"], ["7200000", "1", "1", "1", "1", "1", "1", "1", "1"], ["7200000", "9", "9", "9", "9", "9", "9", "9", "1"]]
        c, g = K.normalize_candles(raw, 3600000)
        self.assertEqual(c[0][4], "1.7"); self.assertEqual(c[1][1], "1")   # equal confirm: first wins
    def test_resume_continues_from_oldest_saved_candle_and_paces(self):
        import tempfile
        from data import okx_client as K
        H = 3600000
        def row(i): return [str(i * H), "1", "2", "0.5", "1", "1", "1", "1", "1"]
        d = tempfile.mkdtemp(); calls = []; sleeps = []
        def get1(path, params):
            calls.append(params["after"]); return {"code": "0", "data": [row(i) for i in range(299, 199, -1)]} if len(calls) == 1 else (_ for _ in ()).throw(RuntimeError("boom"))
        with self.assertRaises(RuntimeError): K.candles_history("X-USDT-SWAP", "1H", 0, 300 * H, data_dir=d, get_fn=get1, sleep_fn=sleeps.append)
        # first run died after one page; nothing saved because it raised. Simulate an unfinished (deadline) save, then resume.
        r1 = K.candles_history("X-USDT-SWAP", "1H", 0, 300 * H, data_dir=d, get_fn=lambda p, q: (__import__("time").sleep(0.05), {"code": "0", "data": [row(i) for i in range(299, 199, -1)]})[1], deadline_seconds=0.02, sleep_fn=sleeps.append)
        self.assertFalse(r1["complete"])
        calls2 = []
        def get2(path, params):
            calls2.append(int(params["after"])); a = int(params["after"]) // H
            return {"code": "0", "data": [row(i) for i in range(a - 1, max(a - 101, -1), -1)]}
        r2 = K.candles_history("X-USDT-SWAP", "1H", 0, 300 * H, data_dir=d, get_fn=get2, sleep_fn=sleeps.append)
        self.assertTrue(r2["complete"]); self.assertEqual(calls2[0], 200 * H)   # resumed, not from the end
        self.assertEqual(len(r2["candles"]), 300); self.assertGreaterEqual(len(sleeps), 1)
if __name__ == "__main__": unittest.main()
