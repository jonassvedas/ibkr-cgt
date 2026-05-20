import unittest
from pathlib import Path

from ibkr_cgt.parser import parse, parse_forex, parse_ibkr_csv, parse_stock_splits


class TestParser(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        fixtures = Path(__file__).parent / "fixtures"
        cls.full_fixture = fixtures / "test_ibkr_full.csv"
        cls.extra_fixture = fixtures / "test_ibkr_extra.csv"

    def test_parse_ibkr_csv_excludes_forex_and_summary_rows(self):
        trades = parse_ibkr_csv([str(self.full_fixture)])

        self.assertEqual(
            list(trades["Symbol"]),
            ["AVGO", "SNPS", "GOOG 19APR24 145 P"],
        )
        self.assertEqual(set(trades["Asset Category"]), {"Stocks", "Equity and Index Options"})

    def test_parse_converts_trade_types_and_sorts_by_date(self):
        trades = parse([str(self.full_fixture), str(self.extra_fixture)])

        self.assertEqual(
            list(trades["Symbol"]),
            ["META", "AVGO", "SNPS", "GOOG 19APR24 145 P"],
        )
        self.assertEqual(trades["Quantity"].tolist(), [2, 1200, -5, -1])
        self.assertEqual(trades["Comm/Fee"].tolist(), [-0.8, -1.25, 0.5, -0.75])
        self.assertEqual(trades["T. Price"].tolist(), [350.0, 1234.56, 422.03, 3.5])
        self.assertTrue(trades["Date/Time"].is_monotonic_increasing)

    def test_parse_forex_returns_only_forex_rows_with_numeric_fields(self):
        trades = parse_forex([str(self.full_fixture)])

        self.assertEqual(set(trades["Symbol"]), {"USD.GBP", "EUR.GBP"})
        self.assertEqual(set(trades["Currency"]), {"USD", "EUR"})
        self.assertTrue(trades["Date/Time"].is_monotonic_increasing)
        self.assertTrue(all(isinstance(value, float) for value in trades["T. Price"]))
        self.assertTrue(all(isinstance(value, (int, float)) for value in trades["Proceeds"]))

    def test_parse_stock_splits_extracts_symbol_and_ratio(self):
        splits = parse_stock_splits([str(self.full_fixture), str(self.extra_fixture)])

        self.assertEqual(set(splits), {"AVGO", "META"})
        self.assertEqual([split.get_ratio() for split in splits["AVGO"]], [10.0, 2.0])
        self.assertEqual(splits["META"][0].get_ratio(), 3.0)
        self.assertEqual(splits["AVGO"][0].get_symbol(), "AVGO")
