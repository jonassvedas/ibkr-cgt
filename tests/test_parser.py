import unittest
from pathlib import Path

from ibkr_cgt.parser import (
    ParserError,
    parse,
    parse_forex,
    parse_ibkr_csv,
    parse_stock_splits,
    parse_texts,
    parse_transfers,
    parse_equate_plus,
)


class TestParser(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        fixtures = Path(__file__).parent / "fixtures"
        cls.full_fixture = fixtures / "test_ibkr_full.csv"
        cls.extra_fixture = fixtures / "test_ibkr_extra.csv"
        cls.transfers_fixture = fixtures / "test_transfers.csv"
        cls.equate_plus_fixture = fixtures / "shares-IBM.csv"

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

    def test_parse_texts_matches_file_parser(self):
        file_trades = parse([str(self.full_fixture), str(self.extra_fixture)])
        text_trades = parse_texts([
            self.full_fixture.read_text(),
            self.extra_fixture.read_text(),
        ])

        self.assertEqual(file_trades["Symbol"].tolist(), text_trades["Symbol"].tolist())
        self.assertEqual(file_trades["Quantity"].tolist(), text_trades["Quantity"].tolist())
        self.assertEqual(file_trades["Comm/Fee"].tolist(), text_trades["Comm/Fee"].tolist())

    def test_parse_texts_rejects_csv_without_trade_rows(self):
        with self.assertRaisesRegex(ParserError, "No stock or option trade rows"):
            parse_texts(["Statement,Header,Field Name,Field Value\n"])

    def test_parse_texts_rejects_missing_required_trade_columns(self):
        csv_text = "\n".join([
            "Trades,Header,DataDiscriminator,Asset Category,Currency,Symbol,Date/Time,T. Price,Comm/Fee",
            "Trades,Data,Order,Stocks,USD,AVGO,\"2024-01-03, 09:30:00\",1234.56,-1.25",
        ])

        with self.assertRaisesRegex(ParserError, "missing required column\\(s\\): Quantity"):
            parse_texts([csv_text])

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

    def test_parse_transfers_loads_valid_fields_sorted_by_date(self):
        transfers = parse_transfers([str(self.transfers_fixture)])

        self.assertEqual(list(transfers["Symbol"]), ["IBM", "IBM", "IBM"])
        self.assertEqual(transfers["Quantity"].tolist(), [3.186, 3.007, 1.5])
        self.assertEqual(transfers["TransferPrice"].tolist(), [112.818581293, 123.860991021, 150.0])
        self.assertEqual(transfers["Direction"].tolist(), ["IN", "IN", "OUT"])
        self.assertTrue(transfers["Date/Time"].is_monotonic_increasing)

    def test_parse_equate_plus_extracts_symbol_and_filters_empty_fmv(self):
        lots = parse_equate_plus([("IBM", str(self.equate_plus_fixture))])

        # Verify only rows with FMV are parsed (row 2 and 4 in fixture, row 3 is skipped)
        self.assertEqual(len(lots), 2)
        self.assertEqual(lots[0]["Symbol"], "IBM")
        self.assertEqual(lots[0]["Quantity"], 1.69219)
        self.assertEqual(lots[0]["Purchase FMV"], 284.97)
        self.assertEqual(lots[0]["RemainingQuantity"], 1.69219)
        self.assertEqual(lots[0]["Allocation date"].strftime("%Y-%m-%d"), "2026-06-08")

        self.assertEqual(lots[1]["Symbol"], "IBM")
        self.assertEqual(lots[1]["Quantity"], 2.07543)
        self.assertEqual(lots[1]["Purchase FMV"], 231.46)
        self.assertEqual(lots[1]["Allocation date"].strftime("%Y-%m-%d"), "2026-08-06")


