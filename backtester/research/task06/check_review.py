"""Explicit, offline arithmetic checks after generating the review evidence."""
import unittest
from decimal import Decimal as D

from audit import OUT, compare, normalized
from source import SRC, rows, sample


class ReviewChecks(unittest.TestCase):
    def test_five_for_one(self):
        raw = (D("475"), D("505"), D("450"), D("500"), D("200"))
        self.assertEqual(normalized(raw, D(5)), (95, 101, 90, 100, 1000))

    def test_bonus_pre_date_only(self):
        pre, ex, *_ = rows(OUT / "actions.csv")
        self.assertEqual((pre["date"], ex["date"]), ("2024-10-25", "2024-10-28"))
        self.assertEqual(D(pre["nse_close"]), D("2655.70"))
        self.assertEqual(D(pre["nse_volume"]), 9298748)
        self.assertEqual(D(pre["comparable_close"]), D("1327.85"))
        self.assertEqual(D(pre["comparable_volume"]), 18597496)
        self.assertEqual(D(ex["comparable_close"]), D("1334.35"))
        self.assertEqual(D(ex["comparable_volume"]), 10824350)

    def test_reproducible_draw(self):
        keys = sample(rows(SRC / "processed/prices.csv"))
        self.assertEqual(len(set(keys)), 20)
        self.assertEqual(keys[0], ("2022-05-31", "PIDILITIND"))
        self.assertEqual(keys[-1], ("2026-05-08", "POWERGRID"))
        self.assertEqual(keys, [(r["date"], r["ticker"]) for r in rows(OUT / "comparisons.csv")])

    def test_exact_volume_and_half_paise_boundary(self):
        expected = (10, 11, 9, 10, 500)
        self.assertTrue(compare((10, 11, 9, D("10.005"), 500), expected)[1])
        self.assertFalse(compare((10, 11, 9, D("10.006"), 500), expected)[1])
        self.assertFalse(compare((10, 11, 9, 10, 499), expected)[1])


if __name__ == "__main__":
    unittest.main()
