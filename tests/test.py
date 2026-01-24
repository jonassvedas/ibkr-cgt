import unittest
import re
from ibkr_cgt.trade_class import TradeClass
from ibkr_cgt.fx_converter import FXConverter
from ibkr_cgt.trade import Pool


class TradeClassTest(unittest.TestCase):

    def setUpClass():
        FXConverter('fx_rates')

    def setUp(self):
        print('\n' + '-' * 80)

    def tearDown(self):
        print('-' * 80)
        return super().tearDown()

    def test_parsing_1(self):
        trades = [
            ["B", "01/01/2024", "AVGO", 100, 100, -1],
            ["S", "02/01/2024", "AVGO", 20, 101, 2],
            ["S", "15/01/2024", "AVGO", 30, 102, 3],
            ["B", "01/03/2024", "AVGO", 20, 103, 4],
        ]

        trade_class = TradeClass(trades, format='cgtcalculator')

        self.assertTrue(len(trade_class.all_trades) == 4)
        self.assertTrue(trade_class.name == 'AVGO')
        self.assertTrue(trade_class.all_trades[0].is_buy())
        self.assertTrue(trade_class.all_trades[1].is_sell())
        self.assertTrue(trade_class.all_trades[2].get_quantity() == 30)
        self.assertTrue(trade_class.all_trades[3].get_price() == 103, trade_class.all_trades[3].get_price())

        self.assertTrue(trade_class.all_trades[0].get_fee_gbp() == -1)
        self.assertTrue(trade_class.all_trades[1].get_fee_gbp() == 2)
        self.assertTrue(trade_class.all_trades[1].get_date().strftime('%Y-%m-%d') == '2024-01-02')

        self.assertTrue(trade_class.all_trades[1].unit_fee == 2/20, trade_class.all_trades[1].unit_fee)
        self.assertTrue(trade_class.all_trades[1].unit_price == 101)
        self.assertTrue(trade_class.all_trades[1].remaining_quantity == 20)

        obs = trade_class.to_ctg_calculator_format().strip()
        exp = """
               B 01/01/2024 AVGO 100 100.00 -1.00
               S 02/01/2024 AVGO 20 101.00 2.00
               S 15/01/2024 AVGO 30 102.00 3.00
               B 01/03/2024 AVGO 20 103.00 4.00
            """.strip()

        obs = re.sub(r'\s+', ' ', obs)
        exp = re.sub(r'\s+', ' ', exp)

        self.assertTrue(obs == exp, f"\nobs: {obs}\nexp: {exp}")


    def test_parsing_2(self):
        trades = [
            ["B", "04/12/2023", "PYPL", 50, 0.94, 0.79],
            ["B", "28/12/2023", "PYPL", 40, 1.23, 0.78],
            ["B", "19/01/2024", "PYPL", 50, 0.99, 0.79],
            ["S", "22/02/2024", "PYPL", 100, 0.46, 0.84],
            ["S", "20/03/2024", "PYPL", 40, 1.25, 0.81],
        ]

        trade_class = TradeClass(trades, format='cgtcalculator')

        self.assertTrue(len(trade_class.all_trades) == 5)
        self.assertTrue(trade_class.name == 'PYPL')
        self.assertTrue(trade_class.all_trades[0].is_buy())
        self.assertTrue(trade_class.all_trades[3].is_sell())
        self.assertTrue(trade_class.all_trades[4].get_quantity() == 40)
        self.assertTrue(trade_class.all_trades[1].get_price() == 1.23, trade_class.all_trades[1].get_price())
        self.assertTrue(trade_class.all_trades[2].get_fee_gbp() == 0.79)
        self.assertTrue(trade_class.all_trades[3].get_fee_gbp() == 0.84)
        self.assertTrue(trade_class.all_trades[3].get_date().strftime('%Y-%m-%d') == '2024-02-22')


    def test_adding_to_pool(self):

        trades = [
            ["B", "01/04/2023", "TEST", 1, 100, 1],
            ["B", "01/06/2023", "TEST", 1, 200, 2],
            ["B", "01/08/2023", "TEST", 3, 300, 3],
        ]

        trade_class = TradeClass(trades, format='cgtcalculator')
        pool = Pool()

        for trade in trade_class.all_trades:
            pool.add_to_pool(trade)

        self.assertTrue(pool.unit_fee == 1.2)
        self.assertTrue(pool.unit_price == 240)
        self.assertTrue(pool.remaining_quantity == 5)


    def test_simple_pool_1(self):
        trades = [
            ["B", "01/01/2024", "AVGO", 100, 100, 1],
            ["S", "01/02/2024", "AVGO", 100, 110, 1],
            ["B", "15/03/2024", "AVGO", 10, 30, 1],
            ["B", "01/04/2024", "AVGO", 100, 110, 1],

        ]

        trade_class = TradeClass(trades, format='cgtcalculator')
        trade_class.process_class()
        # print(trade_class)

        self.assertTrue(trade_class.income == 10*100, trade_class.income)
        self.assertTrue(trade_class.fees == 2)
        self.assertTrue(trade_class.disposal_proceeds == 100*110, trade_class.disposal_proceeds)
        self.assertTrue(trade_class.disposals == 1)


    def test_simple_pool_2(self):
        trades = [
            ["B", "01/06/2023", "AVGO", 100, 100, 1],
            ["B", "01/08/2023", "AVGO", 100, 200, 1],
            ["S", "01/10/2023", "AVGO",  50, 200, 1],
            ["B", "01/12/2023", "AVGO", 100, 150, 1],
        ]

        trade_class = TradeClass(trades, format='cgtcalculator')
        trade_class.process_class()
        # print(trade_class)

        self.assertTrue(trade_class.income == 50*50, trade_class.income)
        self.assertTrue(trade_class.fees == 0.01*50 + 1, trade_class.fees)
        self.assertTrue(trade_class.disposal_proceeds == 50 * 200, trade_class.disposal_proceeds)
        self.assertTrue(trade_class.disposals == 1)

    def test_merge_same_day_trades(self):
        trades = [
            ["B", "01/01/2024", "AVGO", 100, 100, 1],
            ["B", "01/01/2024", "AVGO", 100, 200, 1],
            ["S", "01/01/2024", "AVGO",  50, 200, 1], # Same day
            ["B", "01/01/2024", "AVGO",  10,  30, 1],
            ["B", "01/01/2024", "AVGO",  10,  30, 1],
            ["S", "01/01/2024", "AVGO",  50, 200, 1], # Same day
            ["S", "01/01/2024", "AVGO",  50, 200, 1], # Same day
            ["B", "01/01/2024", "AVGO",  10,  30, 1],
        ]

        trade_class = TradeClass(trades, format='cgtcalculator')
        trades = trade_class.merge_same_day_trades(trade_class.all_trades)

        self.assertTrue(len(trades) == 2)
        self.assertTrue(trades[0].remaining_quantity == 230, trades[0].remaining_quantity)
        self.assertTrue(trades[1].remaining_quantity == 150, trades[1].remaining_quantity)


    def test_same_day_rule_1(self):
        trades = [
            ["B", "01/01/2024", "AVGO", 100, 100, 1],
            ["B", "02/01/2024", "AVGO", 100, 200, 1],
            ["S", "02/01/2024", "AVGO",  50, 200, 1], # Same day
            ["B", "01/04/2024", "AVGO",  10,  30, 1],
        ]

        trade_class = TradeClass(trades, format='cgtcalculator')
        trade_class.process_class()

        self.assertTrue(trade_class.income == 0, trade_class.income)
        self.assertTrue(trade_class.fees == 1.5)
        self.assertTrue(trade_class.disposal_proceeds == 50*200, trade_class.disposal_proceeds)
        self.assertTrue(trade_class.disposals == 1)

    def test_same_day_rule_2(self):
        trades = [
            ["B", "01/01/2024", "AVGO", 100, 100, 1],
            ["B", "01/01/2024", "AVGO", 100, 200, 1],
            ["S", "01/01/2024", "AVGO", 150, 200, 1], # Same day
        ]

        trade_class = TradeClass(trades, format='cgtcalculator')
        trade_class.process_class()
        # print(trade_class)

        self.assertTrue(trade_class.income ==200*150-150*150, trade_class.income)
        self.assertTrue(trade_class.fees == 2.5)
        self.assertTrue(trade_class.disposal_proceeds == 150*200, trade_class.disposal_proceeds)
        self.assertTrue(trade_class.disposals == 1, trade_class.disposals)

    def test_same_day_rule_3(self):
        trades = [
            ["B", "01/05/2023", "AVGO", 100, 100, 1],
            ["B", "01/07/2023", "AVGO", 100, 200, 1],
            ["S", "01/07/2023", "AVGO",  50, 200, 1], # Same day
            ["S", "01/07/2023", "AVGO",  50, 200, 1], # Same day
        ]

        trade_class = TradeClass(trades, format='cgtcalculator')
        trade_class.process_class()
        # print(trade_class)

        self.assertTrue(trade_class.income == 0, trade_class.income)
        self.assertTrue(trade_class.fees == 3)
        self.assertTrue(trade_class.disposal_proceeds == 20000, trade_class.disposal_proceeds)
        self.assertTrue(trade_class.disposals == 1, trade_class.disposals)


    def test_same_day_rule_4(self):
        # two sales on the same day of the same asset counts as one disposal?
        trades = [
            ["B", "01/01/2024", "AV", 100, 100, 0],
            ["S", "15/01/2024", "AV", 20, 110, 0],
            ["S", "16/01/2024", "AV", 80, 110, 0],
        ]

        trade_class = TradeClass(trades, format='cgtcalculator')
        trade_class.process_class()
        # print(trade_class)

        self.assertTrue(trade_class.income == 1000, trade_class.income)
        self.assertTrue(trade_class.disposal_proceeds == 100*110, trade_class.disposal_proceeds)
        self.assertTrue(trade_class.disposals == 2)

        trades = [
            ["B", "01/01/2024", "AV", 100, 100, 0],
            ["S", "15/01/2024", "AV", 20, 110, 0],
            ["S", "15/01/2024", "AV", 80, 110, 0],
        ]

        trade_class = TradeClass(trades, format='cgtcalculator')
        trade_class.process_class()
        # print(trade_class)

        self.assertTrue(trade_class.income == 1000, trade_class.income)
        self.assertTrue(trade_class.disposal_proceeds == 100*110, trade_class.disposal_proceeds)
        self.assertTrue(trade_class.disposals == 1)


    def test_bnb_1(self):
        trades = [
            ["B", "01/06/2023", "AVGO", 100, 100, 1],
            ["B", "01/08/2023", "AVGO", 100, 200, 1],
            ["S", "01/10/2023", "AVGO",  50, 200, 1], # BNB match
            ["B", "05/10/2023", "AVGO", 100, 160, 1], # with this
        ]

        trade_class = TradeClass(trades, format='cgtcalculator', tax_year=2023)
        trade_class.process_class()
        # print(trade_class)

        self.assertTrue(trade_class.income == 50*40, trade_class.income)
        self.assertTrue(trade_class.fees == 1.5)
        self.assertTrue(trade_class.disposal_proceeds == 50*200, trade_class.disposal_proceeds)
        self.assertTrue(trade_class.disposals == 1)


    def test_bnb_2(self):
        """ BNB across 2 tax years end of year """

        trades = [
            ["B", "01/06/2023", "AVGO", 100, 100, 1],
            ["B", "01/08/2023", "AVGO", 100, 200, 1],
            ["S", "01/04/2024", "AVGO",  50, 200, 1], # BNB match
            ["B", "15/04/2024", "AVGO", 100, 160, 1], # with this
        ]

        trade_class = TradeClass(trades, format='cgtcalculator')
        trade_class.process_class()
        # print(trade_class)

        self.assertTrue(trade_class.income == 50*40, trade_class.income)
        self.assertTrue(trade_class.fees == 1.5)
        self.assertTrue(trade_class.disposal_proceeds == 50*200, trade_class.disposal_proceeds)
        self.assertTrue(trade_class.disposals == 1)

    def test_bnb_3(self):
        """ BNB across 2 tax years beginning of year """

        trades = [
            ["B", "25/10/2022", "AVGO", 100, 100, 1],
            ["S", "25/03/2023", "AVGO", 100, 110, 1],
            ["B", "10/04/2023", "AVGO", 100, 110, 1],
            ["B", "01/06/2023", "AVGO", 100, 100, 1],
            ["B", "01/08/2023", "AVGO", 100, 200, 1],
            ["S", "01/04/2024", "AVGO",  50, 200, 1], # BNB match
            ["B", "15/04/2024", "AVGO", 100, 160, 1], # with this
        ]

        trade_class = TradeClass(trades, format='cgtcalculator', tax_year=2023)
        trade_class.process_class()
        # print(trade_class)

        self.assertTrue(trade_class.income == 50*40, trade_class.income)
        self.assertTrue(trade_class.fees == 1.5)
        self.assertTrue(trade_class.disposals == 1, trade_class.disposals)
        self.assertTrue(trade_class.disposal_proceeds == 50*200, trade_class.disposal_proceeds)


    def test_short_trade(self):
        """
        Portfolio that starts with a short trade. Very common in option trading.
        """
        trades = [
            ["S", "01/06/2023", "AVGO", 100, 100, 1],
            ["B", "01/08/2023", "AVGO", 100, 50, 1],
        ]

        trade_class = TradeClass(trades, format='cgtcalculator')
        trade_class.process_class()
        print(trade_class)

        self.assertTrue(trade_class.income == 50 * 100, trade_class.income)
        self.assertTrue(trade_class.fees == 2, trade_class.fees)
        self.assertTrue(trade_class.disposal_proceeds == 100*100, trade_class.disposal_proceeds)
        self.assertTrue(trade_class.disposals == 1, trade_class.disposals)


    # # short due to run out of pool
    # def test_short_trade_2(self):
    #     pass


    def test_short_trade_2(self):
        """
        Portfolio that starts with a buy trade but goes negative at some point.
        Also all same day.
        """

        trades = [
            ["B", "01/01/2024", "AVGO", 100, 100, 1],
            ["B", "01/01/2024", "AVGO", 100, 200, 1],
            ["S", "01/01/2024", "AVGO", 250, 200, 1],
            ["B", "01/01/2024", "AVGO",  50, 200, 1],
        ]

        trade_class = TradeClass(trades, format='cgtcalculator')
        trade_class.process_class()
        print(trade_class)

        self.assertTrue(trade_class.income == 50*200, trade_class.income)
        self.assertTrue(trade_class.fees == 4)
        self.assertTrue(trade_class.disposal_proceeds == 200*250, trade_class.disposal_proceeds)
        self.assertTrue(trade_class.disposals == 1, trade_class.disposals)


    def test_short_trade_3(self):
        """
        Portfolio that starts with a buy trade but goes negative at some point.
        Not same day.
        """

        trades = [
            ["B", "01/01/2024", "AVGO", 100, 100, 10],
            ["S", "01/03/2024", "AVGO", 250, 200, 10],
            ["B", "01/04/2024", "AVGO",  50, 150, 10],
            ["B", "01/04/2024", "AVGO",  50, 200, 10],
        ]

        trade_class = TradeClass(trades, format='cgtcalculator')
        print(trade_class)

        trade_class.process_class()
        print(trade_class)

        self.assertTrue(trade_class.income == 100*100 + 25 * 100, trade_class.income)
        self.assertTrue(int(trade_class.fees) == 38, trade_class.fees)
        self.assertTrue(trade_class.disposal_proceeds == 250*200, trade_class.disposal_proceeds)
        self.assertTrue(trade_class.disposals == 1, trade_class.disposals)


    def test_short_trade_4(self):
        """
        Short trade with a bed and breakfasting rule applied.
        """

        trades = [
            ["B", "04/12/2023", "PYPL", 2, 100, 1],
            ["S", "05/12/2023", "PYPL", 3, 100, 1],
            ["B", "06/12/2023", "PYPL", 1, 100, 1],
        ]

        trade_class = TradeClass(trades, format='cgtcalculator')
        trade_class.process_class()

        self.assertTrue(trade_class.income == 0, trade_class.income)
        self.assertTrue(trade_class.fees == 3)
        self.assertTrue(trade_class.disposal_proceeds == 300, trade_class.disposal_proceeds)
        self.assertTrue(trade_class.disposals == 1, trade_class.disposals)

    def test_short_trade_5(self):
        """
        Portfolio that starts with a short trade. Partial fees on sale.
        """
        trades = [
            ["S", "01/06/2023", "AVGO", 100, 100, 1],
            ["B", "01/08/2023", "AVGO", 50, 50, 1],
        ]

        trade_class = TradeClass(trades, format='cgtcalculator')
        trade_class.process_class()
        # print(trade_class)

        self.assertTrue(trade_class.income == 50 * 50, trade_class.income)
        self.assertTrue(trade_class.fees == 1.5, trade_class.fees)
        self.assertTrue(trade_class.disposal_proceeds == 100*100, trade_class.disposal_proceeds)
        self.assertTrue(trade_class.disposals == 1, trade_class.disposals)


    def test_case_study_1(self):
        """
        Real world example. cgtcalculator validated
        """
        trades = [
            ["B", "04/12/2023", "PYPL", 50, 47.16, 0.79],
            ["B", "28/12/2023", "PYPL", 40, 49.37, 0.78],
            ["B", "19/01/2024", "PYPL", 50, 49.68, 0.79],
            ["S", "22/02/2024", "PYPL", 100, 45.67, 0.84],
            ["S", "20/03/2024", "PYPL", 40, 49.99, 0.81],
        ]

        trade_class = TradeClass(trades, format='cgtcalculator', stamp_duty=0.005)
        trade_class.process_class()

        self.assertTrue(int(trade_class.gains) == 40, trade_class.gains)
        self.assertTrue(int(abs(trade_class.losses)) == 329, trade_class.losses)
        self.assertTrue(int(trade_class.fees) == 38)
        self.assertTrue(int(trade_class.disposal_proceeds) == 6566, trade_class.disposal_proceeds)
        self.assertTrue(trade_class.disposals == 2, trade_class.disposals)


    def test_case_study_2(self):
        """
        Real world example. cgtcalculator validated
        """
        trades = [
            ["B", "07/03/2024", "AVGO", 10, 1087.65, 0.78],
            ["B", "07/03/2024", "AVGO", 4, 1087.13, 0.78],
            ["B", "07/03/2024", "AVGO", 10, 1092.34, 0.78],
            ["S", "20/03/2024", "AVGO", 10, 968.66, 0.87],
            ["S", "21/03/2024", "AVGO", 5, 1069.97, 0.83],
        ]

        trade_class = TradeClass(trades, format='cgtcalculator', stamp_duty=0.005)
        trade_class.process_class()
        print(trade_class)

        self.assertTrue(int(trade_class.gains) == 0, trade_class.gains)
        self.assertTrue(int(abs(trade_class.losses)) == 1391, trade_class.losses)
        self.assertTrue(int(trade_class.disposal_proceeds) == 15036, trade_class.disposal_proceeds)
        self.assertTrue(int(trade_class.allowable_costs) == 16427, trade_class.allowable_costs)
        self.assertTrue(trade_class.disposals == 2, trade_class.disposals)

    def test_case_study_3(self):
        """
        Real world example. cgtcalculator validated
        """
        trades = [
            ["B", "07/03/2024", "HNST", 400, 3.09, 1.56],
            ["S", "11/03/2024", "HNST", 400, 3.52, 1.63],
        ]

        trade_class = TradeClass(trades, format='cgtcalculator', stamp_duty=0.005)
        trade_class.process_class()
        print(trade_class)

        self.assertTrue(int(trade_class.gains) == 162, trade_class.gains)
        self.assertTrue(int(abs(trade_class.losses)) == 0, trade_class.losses)
        self.assertTrue(int(trade_class.disposal_proceeds) == 1408, trade_class.disposal_proceeds)
        self.assertTrue(int(trade_class.allowable_costs) == 1245, trade_class.allowable_costs)
        self.assertTrue(trade_class.disposals == 1, trade_class.disposals)
