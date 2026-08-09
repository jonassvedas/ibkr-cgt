import unittest
from pathlib import Path

from ibkr_cgt.parser import ParserError
from ibkr_cgt.web_api import calculate_cgt


class TestWebApi(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        root = Path(__file__).parents[1]
        fixtures = root / "tests" / "fixtures"
        cls.csv_texts = [
            (fixtures / "test_ibkr_full.csv").read_text(),
            (fixtures / "test_ibkr_extra.csv").read_text(),
        ]
        cls.fx_csv_texts = [
            path.read_text()
            for path in sorted((root / "fx_rates").glob("*.csv"))
        ]

    def test_calculate_cgt_returns_structured_summary(self):
        result = calculate_cgt(self.csv_texts, self.fx_csv_texts, tax_year=2023)

        self.assertEqual(
            result["summary"],
            {
                "tax_year": 2023,
                "total_gains": 0.0,
                "total_losses": 0.0,
                "total_disposals": 2,
                "total_disposal_proceeds": 1936.13,
                "total_allowable_costs": 0.0,
                "total_fees": 0.0,
            },
        )
        self.assertEqual(
            [asset["symbol"] for asset in result["assets"]],
            ["META", "AVGO", "SNPS", "GOOG 19APR24 145 P"],
        )
        self.assertEqual(result["assets"][1]["asset_type"], "Shares")
        self.assertIn("Number of disposals:", result["assets"][1]["final_report"])

    def test_calculate_cgt_rejects_csv_without_trade_rows(self):
        with self.assertRaisesRegex(ParserError, "No stock or option trade rows"):
            calculate_cgt(
                ["Statement,Header,Field Name,Field Value\n"],
                self.fx_csv_texts,
                tax_year=2023,
            )


if __name__ == "__main__":
    unittest.main()
