import hashlib, io, unittest, zipfile
from data import binance_loader as B
H = 3600 * 1000

def make_zip(rows, header=True, name="BTCUSDT-1h-2024-01.csv"):
    lines = []
    if header: lines.append("open_time,open,high,low,close,volume,close_time,quote_volume,count,taker_buy_volume,taker_buy_quote_volume,ignore")
    for r in rows: lines.append(",".join(str(x) for x in r))
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z: z.writestr(name, "\n".join(lines) + "\n")
    return b.getvalue()

def row(i, base=1700000000000 // H * H, mult=1):
    ts = base + i * H
    return [ts * mult, 100 + i, 101 + i, 99 + i, 100.5 + i, 10, ts + H - 1, 1000, 50, 5, 500, 0]

class T(unittest.TestCase):
    def test_parse_with_and_without_header(self):
        rows = [row(i) for i in range(5)]
        a = B.parse_klines_zip(make_zip(rows, True)); b = B.parse_klines_zip(make_zip(rows, False))
        self.assertEqual(a, b); self.assertEqual(len(a), 5)
        self.assertEqual(a[0][4], "100.5"); self.assertEqual(a[0][8], "1"); self.assertEqual(a[0][7], "1000")
    def test_microsecond_timestamps_converted_and_odd_rejected(self):
        r = B.parse_klines_zip(make_zip([row(0, mult=1000)], False)); self.assertEqual(len(r[0][0]), 13)
        bad = row(0); bad[0] = 12345
        with self.assertRaises(ValueError): B.parse_klines_zip(make_zip([bad], False))
    def test_short_row_and_multi_csv_rejected(self):
        with self.assertRaises(ValueError): B.parse_klines_zip(make_zip([[1700000000000, 1, 2]], False))
        b = io.BytesIO()
        with zipfile.ZipFile(b, "w") as z: z.writestr("a.csv", "x"); z.writestr("b.csv", "y")
        with self.assertRaises(ValueError): B.parse_klines_zip(b.getvalue())
    def test_checksum(self):
        z = make_zip([row(0)]); h = hashlib.sha256(z).hexdigest()
        self.assertTrue(B.verify_checksum(z, h + "  file.zip")); self.assertFalse(B.verify_checksum(z, "0" * 64 + "  file.zip")); self.assertFalse(B.verify_checksum(z, ""))
    def test_load_months_checksum_mismatch_raises_and_missing_recorded(self):
        z1 = make_zip([row(i) for i in range(3)]); z2 = make_zip([row(i + 3) for i in range(3)])
        def get(url):
            if "2024-03" in url: raise FileNotFoundError(url)
            z = z1 if "2024-01" in url else z2
            return (hashlib.sha256(z).hexdigest() + "  x").encode() if url.endswith(".CHECKSUM") else z
        r = B.load_months("BTCUSDT", ["2024-01", "2024-02", "2024-03"], get)
        self.assertEqual(len(r["candles"]), 6); self.assertEqual(r["problems"], []); self.assertEqual(r["months_missing"], ["2024-03"])
        def bad(url): return b"0" * 64 if url.endswith(".CHECKSUM") else z1
        with self.assertRaises(ValueError): B.load_months("BTCUSDT", ["2024-01"], bad)
    def test_integrity_catches_gap_and_url_shape(self):
        z = make_zip([row(0), row(10)])
        r = B.load_months("X", ["2024-01"], lambda u: (hashlib.sha256(z).hexdigest() + " f").encode() if u.endswith("CHECKSUM") else z)
        self.assertTrue(any(p["kind"].startswith("gap") or "gap" in p["kind"] for p in r["problems"]), r["problems"])
        self.assertEqual(B.kline_url("BTCUSDT", "2024-01"), "https://data.binance.vision/data/futures/um/monthly/klines/BTCUSDT/1h/BTCUSDT-1h-2024-01.zip")
        with self.assertRaises(ValueError): B.kline_url("X", "2024-01", "weekly")
if __name__ == "__main__": unittest.main()
