import contextlib
import io
import unittest
from datetime import datetime

from ibkr_cgt.fx_converter import FXConverter
from ibkr_cgt.trade_class import TradeClass


class FunctionalCgtRulesTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        FXConverter.reset()
        FXConverter('fx_rates')

    def process_trades(self, trades, tax_year=2023, stamp_duty=0):
        trade_class = TradeClass(
            trades,
            format='cgtcalculator',
            tax_year=tax_year,
            stamp_duty=stamp_duty,
        )
        with contextlib.redirect_stdout(io.StringIO()):
            trade_class.process_class()
        return trade_class

    def process_ibkr_trades(self, trades, tax_year=2023, stamp_duty=0):
        trade_class = TradeClass(tax_year=tax_year, stamp_duty=stamp_duty)
        for trade in trades:
            trade_class.add_trade(trade)
        with contextlib.redirect_stdout(io.StringIO()):
            trade_class.process_class()
        return trade_class

    def assert_metrics(
            self,
            trade_class,
            gains,
            losses,
            fees,
            disposal_proceeds,
            allowable_costs,
            disposals,
            places=6):
        self.assertAlmostEqual(trade_class.gains, gains, places=places)
        self.assertAlmostEqual(trade_class.losses, losses, places=places)
        self.assertAlmostEqual(trade_class.fees, fees, places=places)
        self.assertAlmostEqual(trade_class.disposal_proceeds, disposal_proceeds, places=places)
        self.assertAlmostEqual(trade_class.allowable_costs, allowable_costs, places=places)
        self.assertEqual(trade_class.disposals, disposals)

    def ibkr_option(self, side, date, symbol, quantity, premium, fee=0):
        signed_quantity = quantity if side == 'B' else -quantity
        return {
            'Asset Category': 'Equity and Index Options',
            'Currency': 'GBP',
            'Symbol': symbol,
            'Date/Time': datetime.strptime(date, "%d/%m/%Y"),
            'Quantity': signed_quantity,
            'T. Price': premium,
            'Comm/Fee': -fee,
        }

    def test_section_104_pool_uses_weighted_average_cost_for_partial_disposal(self):
        trades = [
            ["B", "01/06/2023", "POOL", 100, 10, 0],
            ["B", "01/07/2023", "POOL", 300, 20, 0],
            ["S", "01/09/2023", "POOL", 80, 25, 0],
        ]

        trade_class = self.process_trades(trades)

        self.assert_metrics(
            trade_class,
            gains=600,
            losses=0,
            fees=0,
            disposal_proceeds=2000,
            allowable_costs=1400,
            disposals=1,
        )
        self.assertAlmostEqual(trade_class.pool.remaining_quantity, 320)
        self.assertAlmostEqual(trade_class.pool.unit_price, 17.5)

    def test_section_104_pool_includes_buy_and_sell_fees_in_allowable_costs(self):
        trades = [
            ["B", "01/06/2023", "FEE", 100, 10, 10],
            ["B", "01/07/2023", "FEE", 100, 30, 30],
            ["S", "01/09/2023", "FEE", 100, 50, 20],
        ]

        trade_class = self.process_trades(trades)

        self.assert_metrics(
            trade_class,
            gains=2960,
            losses=0,
            fees=40,
            disposal_proceeds=5000,
            allowable_costs=2040,
            disposals=1,
        )

    def test_same_day_match_takes_priority_and_preserves_existing_pool(self):
        trades = [
            ["B", "01/01/2024", "SDAY", 100, 10, 0],
            ["S", "02/01/2024", "SDAY", 100, 20, 0],
            ["B", "02/01/2024", "SDAY", 100, 30, 0],
            ["S", "10/02/2024", "SDAY", 100, 40, 0],
        ]

        trade_class = self.process_trades(trades)

        self.assert_metrics(
            trade_class,
            gains=3000,
            losses=-1000,
            fees=0,
            disposal_proceeds=6000,
            allowable_costs=4000,
            disposals=2,
        )

    def test_same_day_excess_buy_enters_pool_for_later_disposal(self):
        trades = [
            ["B", "01/01/2024", "EXCESS", 150, 10, 0],
            ["S", "01/01/2024", "EXCESS", 100, 20, 0],
            ["S", "10/02/2024", "EXCESS", 50, 30, 0],
        ]

        trade_class = self.process_trades(trades)

        self.assert_metrics(
            trade_class,
            gains=2000,
            losses=0,
            fees=0,
            disposal_proceeds=3500,
            allowable_costs=1500,
            disposals=2,
        )

    def test_single_disposal_can_split_across_same_day_30_day_and_pool(self):
        trades = [
            ["B", "01/01/2024", "SPLIT", 100, 10, 0],
            ["S", "01/03/2024", "SPLIT", 100, 20, 0],
            ["B", "01/03/2024", "SPLIT", 40, 30, 0],
            ["B", "10/03/2024", "SPLIT", 30, 40, 0],
        ]

        trade_class = self.process_trades(trades)

        self.assert_metrics(
            trade_class,
            gains=300,
            losses=-1000,
            fees=0,
            disposal_proceeds=2000,
            allowable_costs=2700,
            disposals=1,
        )

    def test_bed_and_breakfast_matches_acquisitions_in_chronological_order(self):
        trades = [
            ["B", "01/12/2023", "BNB", 100, 10, 0],
            ["S", "01/01/2024", "BNB", 100, 20, 0],
            ["B", "05/01/2024", "BNB", 40, 30, 0],
            ["B", "10/01/2024", "BNB", 40, 40, 0],
            ["B", "20/01/2024", "BNB", 40, 50, 0],
            ["S", "01/03/2024", "BNB", 20, 60, 0],
        ]

        trade_class = self.process_trades(trades)

        self.assert_metrics(
            trade_class,
            gains=866.6666666667,
            losses=-1800,
            fees=0,
            disposal_proceeds=3200,
            allowable_costs=4133.3333333333,
            disposals=2,
        )

    def test_bed_and_breakfast_applies_on_exactly_30_days(self):
        trades = [
            ["B", "01/12/2023", "DAY30", 100, 10, 0],
            ["S", "01/01/2024", "DAY30", 100, 20, 0],
            ["B", "31/01/2024", "DAY30", 100, 30, 0],
        ]

        trade_class = self.process_trades(trades)

        self.assert_metrics(
            trade_class,
            gains=0,
            losses=-1000,
            fees=0,
            disposal_proceeds=2000,
            allowable_costs=3000,
            disposals=1,
        )

    def test_bed_and_breakfast_does_not_apply_after_31_days(self):
        trades = [
            ["B", "01/12/2023", "DAY31", 100, 10, 0],
            ["S", "01/01/2024", "DAY31", 100, 20, 0],
            ["B", "01/02/2024", "DAY31", 100, 30, 0],
        ]

        trade_class = self.process_trades(trades)

        self.assert_metrics(
            trade_class,
            gains=1000,
            losses=0,
            fees=0,
            disposal_proceeds=2000,
            allowable_costs=1000,
            disposals=1,
        )

    def test_bed_and_breakfast_sale_before_tax_year_does_not_count_current_year(self):
        trades = [
            ["B", "01/12/2022", "XTY", 100, 5, 0],
            ["S", "25/03/2023", "XTY", 100, 10, 0],
            ["B", "10/04/2023", "XTY", 100, 20, 0],
            ["S", "01/06/2023", "XTY", 100, 30, 0],
        ]

        trade_class = self.process_trades(trades, tax_year=2023)

        self.assert_metrics(
            trade_class,
            gains=2500,
            losses=0,
            fees=0,
            disposal_proceeds=3000,
            allowable_costs=500,
            disposals=1,
        )

    def test_bed_and_breakfast_sale_at_tax_year_end_matches_next_tax_year_buy(self):
        trades = [
            ["B", "01/12/2023", "YEND", 100, 10, 0],
            ["S", "01/04/2024", "YEND", 100, 20, 0],
            ["B", "30/04/2024", "YEND", 100, 30, 0],
        ]

        trade_class = self.process_trades(trades, tax_year=2023)

        self.assert_metrics(
            trade_class,
            gains=0,
            losses=-1000,
            fees=0,
            disposal_proceeds=2000,
            allowable_costs=3000,
            disposals=1,
        )

    def test_tax_year_boundary_counts_5_april_but_not_6_april(self):
        trades = [
            ["B", "01/01/2024", "BOUND", 200, 10, 0],
            ["S", "05/04/2024", "BOUND", 50, 20, 0],
            ["S", "06/04/2024", "BOUND", 50, 30, 0],
        ]

        trade_class = self.process_trades(trades, tax_year=2023)

        self.assert_metrics(
            trade_class,
            gains=500,
            losses=0,
            fees=0,
            disposal_proceeds=1000,
            allowable_costs=500,
            disposals=1,
        )

    def test_tax_year_boundary_counts_6_april_in_next_tax_year(self):
        trades = [
            ["B", "01/01/2024", "NBOUND", 200, 10, 0],
            ["S", "05/04/2024", "NBOUND", 50, 20, 0],
            ["S", "06/04/2024", "NBOUND", 50, 30, 0],
        ]

        trade_class = self.process_trades(trades, tax_year=2024)

        self.assert_metrics(
            trade_class,
            gains=1000,
            losses=0,
            fees=0,
            disposal_proceeds=1500,
            allowable_costs=500,
            disposals=1,
        )

    def test_positive_portfolio_can_go_negative_and_later_buy_closes_short_leg(self):
        trades = [
            ["B", "01/01/2024", "NEG", 100, 10, 0],
            ["S", "01/03/2024", "NEG", 150, 20, 0],
            ["B", "01/04/2024", "NEG", 50, 15, 0],
        ]

        trade_class = self.process_trades(trades)

        self.assert_metrics(
            trade_class,
            gains=1250,
            losses=0,
            fees=0,
            disposal_proceeds=3000,
            allowable_costs=1750,
            disposals=1,
        )

    def test_short_sale_closed_in_next_tax_year_counts_in_sale_tax_year(self):
        trades = [
            ["S", "01/04/2024", "SHORT", 100, 20, 0],
            ["B", "20/04/2024", "SHORT", 100, 10, 0],
        ]

        trade_class = self.process_trades(trades, tax_year=2023)

        self.assert_metrics(
            trade_class,
            gains=1000,
            losses=0,
            fees=0,
            disposal_proceeds=2000,
            allowable_costs=1000,
            disposals=1,
        )

    def test_same_day_option_matching_applies_before_section_104_pool(self):
        trades = [
            self.ibkr_option("B", "01/01/2024", "OPT 19APR24 100 C", 1, 1),
            self.ibkr_option("B", "01/02/2024", "OPT 19APR24 100 C", 1, 4),
            self.ibkr_option("S", "01/02/2024", "OPT 19APR24 100 C", 1, 5),
        ]

        trade_class = self.process_ibkr_trades(trades)

        self.assert_metrics(
            trade_class,
            gains=100,
            losses=0,
            fees=0,
            disposal_proceeds=500,
            allowable_costs=400,
            disposals=1,
        )

    def test_options_apply_30_day_bed_and_breakfast_matching(self):
        trades = [
            self.ibkr_option("B", "01/01/2024", "OPT 19APR24 100 P", 1, 1),
            self.ibkr_option("S", "01/02/2024", "OPT 19APR24 100 P", 1, 2),
            self.ibkr_option("B", "10/02/2024", "OPT 19APR24 100 P", 1, 5),
        ]

        trade_class = self.process_ibkr_trades(trades)

        self.assert_metrics(
            trade_class,
            gains=0,
            losses=-300,
            fees=0,
            disposal_proceeds=200,
            allowable_costs=500,
            disposals=1,
        )

    def test_options_use_section_104_pool_after_same_day_and_30_day_rules(self):
        trades = [
            self.ibkr_option("B", "01/01/2024", "OPT 19APR24 100 P", 1, 1),
            self.ibkr_option("B", "01/02/2024", "OPT 19APR24 100 P", 1, 5),
            self.ibkr_option("S", "01/04/2024", "OPT 19APR24 100 P", 1, 4),
        ]

        trade_class = self.process_ibkr_trades(trades)

        self.assert_metrics(
            trade_class,
            gains=100,
            losses=0,
            fees=0,
            disposal_proceeds=400,
            allowable_costs=300,
            disposals=1,
        )

    def test_bed_and_breakfast_matches_across_month_end_exactly_30_days(self):
        trades = [
            ["B", "15/12/2023", "MEND", 100, 10, 0],
            ["S", "31/01/2024", "MEND", 100, 20, 0],
            ["B", "01/03/2024", "MEND", 100, 35, 0],
        ]

        trade_class = self.process_trades(trades)

        self.assert_metrics(
            trade_class,
            gains=0,
            losses=-1500,
            fees=0,
            disposal_proceeds=2000,
            allowable_costs=3500,
            disposals=1,
        )

    def test_bed_and_breakfast_excludes_31st_day_across_month_end(self):
        trades = [
            ["B", "15/12/2023", "M31", 100, 10, 0],
            ["S", "31/01/2024", "M31", 100, 20, 0],
            ["B", "02/03/2024", "M31", 100, 35, 0],
        ]

        trade_class = self.process_trades(trades)

        self.assert_metrics(
            trade_class,
            gains=1000,
            losses=0,
            fees=0,
            disposal_proceeds=2000,
            allowable_costs=1000,
            disposals=1,
        )

    def test_bed_and_breakfast_handles_february_leap_year_30_day_boundary(self):
        trades = [
            ["B", "01/12/2023", "LEAP", 100, 10, 0],
            ["S", "29/02/2024", "LEAP", 100, 20, 0],
            ["B", "30/03/2024", "LEAP", 100, 30, 0],
        ]

        trade_class = self.process_trades(trades)

        self.assert_metrics(
            trade_class,
            gains=0,
            losses=-1000,
            fees=0,
            disposal_proceeds=2000,
            allowable_costs=3000,
            disposals=1,
        )

    def test_bed_and_breakfast_excludes_february_leap_year_31st_day(self):
        trades = [
            ["B", "01/12/2023", "LEAP31", 100, 10, 0],
            ["S", "29/02/2024", "LEAP31", 100, 20, 0],
            ["B", "31/03/2024", "LEAP31", 100, 30, 0],
        ]

        trade_class = self.process_trades(trades)

        self.assert_metrics(
            trade_class,
            gains=1000,
            losses=0,
            fees=0,
            disposal_proceeds=2000,
            allowable_costs=1000,
            disposals=1,
        )

    def test_bed_and_breakfast_partial_30_day_match_uses_pool_for_remainder(self):
        trades = [
            ["B", "01/12/2023", "PART", 100, 10, 0],
            ["S", "01/01/2024", "PART", 100, 20, 0],
            ["B", "10/01/2024", "PART", 30, 30, 0],
        ]

        trade_class = self.process_trades(trades)

        self.assert_metrics(
            trade_class,
            gains=700,
            losses=-300,
            fees=0,
            disposal_proceeds=2000,
            allowable_costs=1600,
            disposals=1,
        )

    def test_multiple_same_day_sales_are_one_disposal_after_merge(self):
        trades = [
            ["B", "01/01/2024", "MSD", 100, 10, 0],
            ["S", "15/02/2024", "MSD", 40, 20, 0],
            ["S", "15/02/2024", "MSD", 60, 20, 0],
        ]

        trade_class = self.process_trades(trades)

        self.assert_metrics(
            trade_class,
            gains=1000,
            losses=0,
            fees=0,
            disposal_proceeds=2000,
            allowable_costs=1000,
            disposals=1,
        )

    def test_multiple_different_day_sales_are_separate_disposals(self):
        trades = [
            ["B", "01/01/2024", "MDD", 100, 10, 0],
            ["S", "15/02/2024", "MDD", 40, 20, 0],
            ["S", "16/02/2024", "MDD", 60, 20, 0],
        ]

        trade_class = self.process_trades(trades)

        self.assert_metrics(
            trade_class,
            gains=1000,
            losses=0,
            fees=0,
            disposal_proceeds=2000,
            allowable_costs=1000,
            disposals=2,
        )

    def test_same_day_and_30_day_buys_do_not_enter_section_104_pool(self):
        trades = [
            ["B", "01/01/2024", "NPOOL", 100, 10, 0],
            ["S", "01/03/2024", "NPOOL", 100, 20, 0],
            ["B", "01/03/2024", "NPOOL", 40, 30, 0],
            ["B", "10/03/2024", "NPOOL", 30, 40, 0],
        ]

        trade_class = self.process_trades(trades)

        self.assert_metrics(
            trade_class,
            gains=300,
            losses=-1000,
            fees=0,
            disposal_proceeds=2000,
            allowable_costs=2700,
            disposals=1,
        )
        self.assertAlmostEqual(trade_class.pool.remaining_quantity, 70)
        self.assertAlmostEqual(trade_class.pool.unit_price, 10)

    def test_30_day_rule_matches_buys_after_sale_not_before_sale(self):
        trades = [
            ["B", "01/01/2024", "AFTER", 100, 10, 0],
            ["B", "20/01/2024", "AFTER", 100, 50, 0],
            ["S", "01/02/2024", "AFTER", 100, 20, 0],
        ]

        trade_class = self.process_trades(trades)

        self.assert_metrics(
            trade_class,
            gains=0,
            losses=-1000,
            fees=0,
            disposal_proceeds=2000,
            allowable_costs=3000,
            disposals=1,
        )

    def test_same_day_rule_takes_priority_over_30_day_even_when_later_buy_is_worse(self):
        trades = [
            ["B", "01/01/2024", "PRIORITY", 100, 10, 0],
            ["S", "01/02/2024", "PRIORITY", 100, 20, 0],
            ["B", "01/02/2024", "PRIORITY", 50, 30, 0],
            ["B", "05/02/2024", "PRIORITY", 50, 40, 0],
        ]

        trade_class = self.process_trades(trades)

        self.assert_metrics(
            trade_class,
            gains=0,
            losses=-1500,
            fees=0,
            disposal_proceeds=2000,
            allowable_costs=3500,
            disposals=1,
        )

    def test_sale_on_5_april_matches_5_may_purchase_at_30_day_boundary(self):
        trades = [
            ["B", "01/01/2024", "APR30", 100, 10, 0],
            ["S", "05/04/2024", "APR30", 100, 20, 0],
            ["B", "05/05/2024", "APR30", 100, 30, 0],
        ]

        trade_class = self.process_trades(trades, tax_year=2023)

        self.assert_metrics(
            trade_class,
            gains=0,
            losses=-1000,
            fees=0,
            disposal_proceeds=2000,
            allowable_costs=3000,
            disposals=1,
        )

    def test_sale_on_5_april_does_not_match_6_may_purchase_at_31_days(self):
        trades = [
            ["B", "01/01/2024", "APR31", 100, 10, 0],
            ["S", "05/04/2024", "APR31", 100, 20, 0],
            ["B", "06/05/2024", "APR31", 100, 30, 0],
        ]

        trade_class = self.process_trades(trades, tax_year=2023)

        self.assert_metrics(
            trade_class,
            gains=1000,
            losses=0,
            fees=0,
            disposal_proceeds=2000,
            allowable_costs=1000,
            disposals=1,
        )

    def test_bed_and_breakfast_purchase_on_6_april_can_match_5_april_sale(self):
        trades = [
            ["B", "01/01/2024", "APR6", 100, 10, 0],
            ["S", "05/04/2024", "APR6", 100, 20, 0],
            ["B", "06/04/2024", "APR6", 100, 30, 0],
        ]

        trade_class = self.process_trades(trades, tax_year=2023)

        self.assert_metrics(
            trade_class,
            gains=0,
            losses=-1000,
            fees=0,
            disposal_proceeds=2000,
            allowable_costs=3000,
            disposals=1,
        )

    def test_disposal_on_6_april_not_counted_for_previous_tax_year_even_if_matched_same_day(self):
        trades = [
            ["B", "01/01/2024", "NOTPREV", 100, 10, 0],
            ["S", "06/04/2024", "NOTPREV", 100, 20, 0],
            ["B", "06/04/2024", "NOTPREV", 100, 30, 0],
        ]

        trade_class = self.process_trades(trades, tax_year=2023)

        self.assert_metrics(
            trade_class,
            gains=0,
            losses=0,
            fees=0,
            disposal_proceeds=0,
            allowable_costs=0,
            disposals=0,
        )

    def test_short_partial_close_leaves_remaining_short_unmatched_but_counts_full_disposal(self):
        trades = [
            ["S", "01/01/2024", "PSHORT", 100, 20, 0],
            ["B", "10/01/2024", "PSHORT", 40, 10, 0],
        ]

        trade_class = self.process_trades(trades)

        self.assert_metrics(
            trade_class,
            gains=400,
            losses=0,
            fees=0,
            disposal_proceeds=2000,
            allowable_costs=400,
            disposals=1,
        )
        remaining_sells = [trade.remaining_quantity for trade in trade_class.all_trades if trade.is_sell()]
        self.assertEqual(remaining_sells, [60])

    def test_short_same_day_close_takes_priority_before_later_fifo_close(self):
        trades = [
            ["S", "01/01/2024", "SSAME", 100, 20, 0],
            ["B", "01/01/2024", "SSAME", 40, 10, 0],
            ["B", "10/01/2024", "SSAME", 60, 5, 0],
        ]

        trade_class = self.process_trades(trades)

        self.assert_metrics(
            trade_class,
            gains=1300,
            losses=0,
            fees=0,
            disposal_proceeds=2000,
            allowable_costs=700,
            disposals=1,
        )

    def test_section_104_pool_carries_across_tax_years_for_later_disposal(self):
        trades = [
            ["B", "01/01/2022", "CARRY", 100, 10, 0],
            ["B", "01/01/2023", "CARRY", 100, 30, 0],
            ["S", "01/06/2024", "CARRY", 50, 40, 0],
        ]

        trade_class = self.process_trades(trades, tax_year=2024)

        self.assert_metrics(
            trade_class,
            gains=1000,
            losses=0,
            fees=0,
            disposal_proceeds=2000,
            allowable_costs=1000,
            disposals=1,
        )
        self.assertAlmostEqual(trade_class.pool.remaining_quantity, 150)
        self.assertAlmostEqual(trade_class.pool.unit_price, 20)

    def test_previous_year_disposal_reduces_pool_before_current_year_disposal(self):
        trades = [
            ["B", "01/01/2023", "PREVPOOL", 100, 10, 0],
            ["S", "01/03/2023", "PREVPOOL", 40, 20, 0],
            ["S", "01/06/2023", "PREVPOOL", 60, 30, 0],
        ]

        trade_class = self.process_trades(trades, tax_year=2023)

        self.assert_metrics(
            trade_class,
            gains=1200,
            losses=0,
            fees=0,
            disposal_proceeds=1800,
            allowable_costs=600,
            disposals=1,
        )

    def test_section_104_pool_handles_fractional_quantities(self):
        trades = [
            ["B", "01/01/2024", "FRAC", 1.5, 10, 0],
            ["B", "01/02/2024", "FRAC", 0.5, 30, 0],
            ["S", "01/03/2024", "FRAC", 0.75, 40, 0],
        ]

        trade_class = self.process_trades(trades)

        self.assert_metrics(
            trade_class,
            gains=18.75,
            losses=0,
            fees=0,
            disposal_proceeds=30,
            allowable_costs=11.25,
            disposals=1,
        )
        self.assertAlmostEqual(trade_class.pool.remaining_quantity, 1.25)
        self.assertAlmostEqual(trade_class.pool.unit_price, 15)

    def test_zero_price_expiry_disposal_uses_pool_cost_as_loss(self):
        trades = [
            ["B", "01/01/2024", "ZERO", 100, 10, 0],
            ["S", "01/03/2024", "ZERO", 100, 0, 0],
        ]

        trade_class = self.process_trades(trades)

        self.assert_metrics(
            trade_class,
            gains=0,
            losses=-1000,
            fees=0,
            disposal_proceeds=0,
            allowable_costs=1000,
            disposals=1,
        )

    def test_positive_fee_rebate_reduces_total_fees_and_increases_gain(self):
        trades = [
            ["B", "01/01/2024", "REBATE", 100, 10, -5],
            ["S", "01/03/2024", "REBATE", 100, 20, -5],
        ]

        trade_class = self.process_trades(trades)

        self.assert_metrics(
            trade_class,
            gains=1010,
            losses=0,
            fees=-10,
            disposal_proceeds=2000,
            allowable_costs=990,
            disposals=1,
        )

    def test_transfer_in_adds_to_pool_bypassing_rules(self):
        trade_class = TradeClass(tax_year=2023)
        
        transfer_row = {
            'Symbol': 'IBM',
            'Date/Time': datetime(2024, 1, 1),
            'Direction': 'IN',
            'Quantity': 100.0,
            'TransferPrice': 10.0,
            'CurrencyPrimary': 'GBP'
        }
        trade_class.add_transfer(transfer_row, "T-IN-1")
        
        sale_trade = {
            'Symbol': 'IBM',
            'Date/Time': datetime(2024, 1, 2),
            'Quantity': -50.0,
            'T. Price': 20.0,
            'Comm/Fee': 0.0,
            'Currency': 'GBP',
            'Asset Category': 'Stocks'
        }
        trade_class.add_trade(sale_trade)
        
        with contextlib.redirect_stdout(io.StringIO()):
            trade_class.process_class()
            
        self.assert_metrics(
            trade_class,
            gains=500,
            losses=0,
            fees=0,
            disposal_proceeds=1000,
            allowable_costs=500,
            disposals=1
        )
        self.assertEqual(trade_class.pool.remaining_quantity, 50.0)
        self.assertEqual(trade_class.pool.unit_price, 10.0)

    def test_transfer_out_reduces_pool_proportionally(self):
        trade_class = TradeClass(tax_year=2023)
        
        buy_trade = {
            'Symbol': 'IBM',
            'Date/Time': datetime(2024, 1, 1),
            'Quantity': 100.0,
            'T. Price': 10.0,
            'Comm/Fee': 0.0,
            'Currency': 'GBP',
            'Asset Category': 'Stocks'
        }
        trade_class.add_trade(buy_trade)
        
        transfer_row = {
            'Symbol': 'IBM',
            'Date/Time': datetime(2024, 1, 2),
            'Direction': 'OUT',
            'Quantity': 50.0,
            'TransferPrice': 12.0,  # price here doesn't affect remaining pool cost under avg pooling
            'CurrencyPrimary': 'GBP'
        }
        trade_class.add_transfer(transfer_row, "T-OUT-1")
        
        sale_trade = {
            'Symbol': 'IBM',
            'Date/Time': datetime(2024, 1, 3),
            'Quantity': -50.0,
            'T. Price': 20.0,
            'Comm/Fee': 0.0,
            'Currency': 'GBP',
            'Asset Category': 'Stocks'
        }
        trade_class.add_trade(sale_trade)
        
        with contextlib.redirect_stdout(io.StringIO()):
            trade_class.process_class()
            
        self.assert_metrics(
            trade_class,
            gains=500,
            losses=0,
            fees=0,
            disposal_proceeds=1000,
            allowable_costs=500,
            disposals=1
        )
        self.assertEqual(trade_class.pool.remaining_quantity, 0.0)

    def test_transfer_bypasses_same_day_rule(self):
        trade_class = TradeClass(tax_year=2023)
        
        buy_trade = {
            'Symbol': 'IBM',
            'Date/Time': datetime(2024, 1, 1),
            'Quantity': 100.0,
            'T. Price': 10.0,
            'Comm/Fee': 0.0,
            'Currency': 'GBP',
            'Asset Category': 'Stocks'
        }
        trade_class.add_trade(buy_trade)
        
        transfer_row = {
            'Symbol': 'IBM',
            'Date/Time': datetime(2024, 1, 1),
            'Direction': 'IN',
            'Quantity': 100.0,
            'TransferPrice': 20.0,
            'CurrencyPrimary': 'GBP'
        }
        trade_class.add_transfer(transfer_row, "T-IN-1")
        
        sale_trade = {
            'Symbol': 'IBM',
            'Date/Time': datetime(2024, 1, 1),
            'Quantity': -100.0,
            'T. Price': 15.0,
            'Comm/Fee': 0.0,
            'Currency': 'GBP',
            'Asset Category': 'Stocks'
        }
        trade_class.add_trade(sale_trade)
        
        with contextlib.redirect_stdout(io.StringIO()):
            trade_class.process_class()
            
        # Same-day rule matches the buy (100 @ 10) with the sale (100 @ 15).
        # Transfer IN (100 @ 20) bypasses same-day rule and remains in the pool.
        self.assert_metrics(
            trade_class,
            gains=500,
            losses=0,
            fees=0,
            disposal_proceeds=1500,
            allowable_costs=1000,
            disposals=1
        )
        self.assertEqual(trade_class.pool.remaining_quantity, 100.0)
        self.assertEqual(trade_class.pool.unit_price, 20.0)

    def test_transfer_reconciliation_with_espp(self):
        from ibkr_cgt.main import reconcile_transfers_with_espp
        import pandas as pd

        # Create sample transfers DataFrame
        transfers_df = pd.DataFrame([
            {
                'Symbol': 'IBM',
                'Date': '20240930',
                'Date/Time': datetime(2024, 9, 30),
                'Direction': 'IN',
                'Quantity': 3.186,
                'TransferPrice': 112.81858,
                'CurrencyPrimary': 'USD'
            },
            {
                'Symbol': 'IBM',
                'Date': '20240930',
                'Date/Time': datetime(2024, 9, 30),
                'Direction': 'IN',
                'Quantity': 3.007,
                'TransferPrice': 123.86099,
                'CurrencyPrimary': 'USD'
            }
        ])

        # Create sample ESPP lots list of dicts (with same Purchase FMV and Price to test inflation)
        espp_lots = [
            {
                'Symbol': 'IBM',
                'Allocation date': datetime(2023, 12, 15),
                'Quantity': 10.0,
                'Purchase Price': 112.81858,
                'Purchase FMV': 112.81858,
                'RemainingQuantity': 10.0
            },
            {
                'Symbol': 'IBM',
                'Allocation date': datetime(2024, 6, 15),
                'Quantity': 3.007,
                'Purchase Price': 123.86099,
                'Purchase FMV': 123.86099,
                'RemainingQuantity': 3.007
            }
        ]

        # Use 15% discount for IBM
        discounts = {'IBM': 0.15}

        reconciled = reconcile_transfers_with_espp(transfers_df, espp_lots, discounts)

        # The first transfer (3.186 @ 112.81858) is a partial match on the first ESPP lot (10.0 @ 112.81858).
        # Its date should be overwritten with 2023-12-15.
        # Its TransferPrice should be inflated to 112.81858 / 0.85 = 132.72774...
        self.assertEqual(reconciled.loc[0, 'Date/Time'], datetime(2023, 12, 15))
        self.assertEqual(reconciled.loc[0, 'Date'], '20231215')
        self.assertAlmostEqual(reconciled.loc[0, 'TransferPrice'], 112.81858 / 0.85)
        self.assertEqual(espp_lots[0]['RemainingQuantity'], 10.0 - 3.186)

        # The second transfer (3.007 @ 123.86099) is an exact match on the second ESPP lot.
        # Its date should be overwritten with 2024-06-15.
        # Its TransferPrice should be inflated to 123.86099 / 0.85 = 145.71881...
        self.assertEqual(reconciled.loc[1, 'Date/Time'], datetime(2024, 6, 15))
        self.assertEqual(reconciled.loc[1, 'Date'], '20240615')
        self.assertAlmostEqual(reconciled.loc[1, 'TransferPrice'], 123.86099 / 0.85)
        self.assertEqual(espp_lots[1]['RemainingQuantity'], 0.0)


if __name__ == "__main__":
    unittest.main()


