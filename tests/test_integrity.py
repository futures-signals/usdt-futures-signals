import unittest
from data.integrity import check_candles, H
def c(i, o=100, h=101, l=99, cl=100, v=1, q=1e6, conf="1"): return [str(i * H), str(o), str(h), str(l), str(cl), str(v), "1", str(q), conf]
kinds = lambda p: sorted(x["kind"] for x in p)
class T(unittest.TestCase):
    def test_clean(self): self.assertEqual(check_candles([c(i) for i in range(10)]), [])
    def test_duplicate(self): self.assertIn("duplicate", kinds(check_candles([c(0), c(1), c(1)])))
    def test_gap(self): self.assertIn("gap", kinds(check_candles([c(0), c(5)])))
    def test_small_gap_allowed(self): self.assertEqual(check_candles([c(0), c(3)]), [])
    def test_impossible(self): self.assertIn("impossible_ohlc", kinds(check_candles([c(0, h=98)])))
    def test_zero_price_negative_volume(self):
        k = kinds(check_candles([c(0, o=0, l=0), c(1, v=-1)])); self.assertIn("non_positive_price", k); self.assertIn("negative_volume", k)
    def test_misaligned_and_order(self):
        bad = [c(2), ["1000", "1", "1", "1", "1", "1", "1", "1", "1"], c(1)]
        k = kinds(check_candles(bad)); self.assertIn("misaligned", k); self.assertIn("out_of_order", k)
if __name__ == "__main__": unittest.main()
