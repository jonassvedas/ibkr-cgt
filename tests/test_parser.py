class Test(unittest.TestCase):

    def test_ibkr_report_parsing(self):
        trades = parse_ibkr_csv(['test/test_ibkr.csv'])

        # Check number of trades
        self.assertTrue(len(trades) == 23)
        self.assertTrue(len(trades[trades['Asset Category'] == 'Stocks']) == 12)
        self.assertTrue(len(trades[trades['Asset Category'] == 'Equity and Index Options']) == 11)

        # Check number of Google trades
        tmp = trades[
                (trades['Symbol'].str.contains('GOOG')) &
                (trades['Asset Category'] == 'Equity and Index Options')
                ]
        self.assertTrue(tmp.shape[0] == 2)


