from datetime import datetime
import logging
from ibkr_cgt.fx_converter import FXConverter
from abc import ABC, abstractmethod

class Trade:
    """
        A Trade object represents a single trade in the IBKR CSV.
        Main purpose of this class is to facilitate GBP conversion
        and track matching trades.
    """
    trade_id_counter = 0

    def __init__(self, trade, format = 'ibkr', stamp_duty=0):

        self.id = str(Trade.trade_id_counter)
        Trade.trade_id_counter += 1

        self.format = format
        self.trade = trade
        self.merged = []

        self.stamp_duty = stamp_duty
        self.fx_rate = FXConverter().get(self.get_date_time())

        self.validate()

        # KEY VARIABLES (GBP)
        self.unit_price = self.get_price_gbp()
        self.unit_fee = (self.get_fee_gbp() + self.get_stamp_duty(self.stamp_duty))/ self.get_quantity()
        self.remaining_quantity = self.get_quantity()
        self.initial_quantity = self.get_quantity()

    def validate(self):
        assert self.get_date_time().year >= 2009, "Error: Trades before 2009 not supported due to CGT rules changes."
        #check positive fees

    def get_asset_type(self):
        if isinstance(self, Pool):
            return 'Shares'
        elif self.is_option():
            return 'Options'
        return 'Shares'

    def match(self, trade):
        diff = self.remaining_quantity - trade.remaining_quantity
        match = min(self.remaining_quantity, trade.remaining_quantity)
        short = trade.is_buy()

        if diff == 0:
            self.remaining_quantity = 0
            trade.remaining_quantity = 0
        elif diff > 0:
            self.remaining_quantity = diff
            trade.remaining_quantity = 0
        elif diff < 0:
            trade.remaining_quantity = -diff
            self.remaining_quantity = 0

        s = "-" * 80 + "\n"
        s += "MATCHED {} {} of [{}] with [{}]\n".format(match, self.get_asset_type(), self.id, trade.id)
        if short:
            s += "Avg. Sell: £{:.2f} - Fees: £{:.2f} = £{:.2f}\n".format(self.unit_price, self.unit_fee, self.unit_price - self.unit_fee)
            s += "Avg. Buy : £{:.2f} + Fees: £{:.2f} = £{:.2f}\n".format(trade.unit_price, self.unit_fee, trade.unit_price + self.unit_fee)
        else:
            s += "Avg. Buy : £{:.2f} + Fees: £{:.2f} = £{:.2f}\n".format(self.unit_price, self.unit_fee, self.unit_price + self.unit_fee)
            s += "Avg. Sell: £{:.2f} - Fees: £{:.2f} = £{:.2f}\n".format(trade.unit_price, self.unit_fee, trade.unit_price - self.unit_fee)

        logging.info(s)
        return match

    @abstractmethod
    def apply_split(self, ratio):
        self.unit_price = self.unit_price / ratio
        self.unit_fee = self.unit_fee / ratio
        self.remaining_quantity = self.remaining_quantity * ratio
        self.initial_quantity = self.initial_quantity * ratio

    def get_currency(self):
        if self.format == 'ibkr':
            return self.trade['Currency']
        elif self.format == 'cgtcalculator':
            return 'GBP'

    def is_merged(self):
        return len(self.merged) > 0

    def get_quantity(self):
        assert self.is_merged() == False
        if self.format == 'ibkr':
            return abs(self.trade['Quantity'])
        elif self.format == 'cgtcalculator':
            return self.trade[3]
        else:
            assert False, "Format not supported: {}".format(format)

    def is_option(self):
        return self.get_asset_category() == 'Equity and Index Options'

    def get_asset_category(self):
        if 'Asset Category' not in self.trade:
            return None
        return self.trade['Asset Category']

    def is_matched(self):
        return self.remaining_quantity == 0

    def is_buy(self):
        if self.format == 'ibkr':
            return self.trade['Quantity'] > 0
        elif self.format == 'cgtcalculator':
            return self.trade[0] == 'B'

    def is_sell(self):
        return not self.is_buy()

    def get_date(self):
        return self.get_date_time().date()

    def get_date_time(self):
        if self.format == 'ibkr':
            return self.trade['Date/Time']
        elif self.format == 'cgtcalculator':
            return datetime.strptime(self.trade[1], "%d/%m/%Y")

    def get_symbol(self):
        if self.format == 'ibkr':
            return self.trade['Symbol']
        elif self.format == 'cgtcalculator':
            return self.trade[2]

    def get_price(self):
        assert self.is_merged() == False
        if self.format == 'ibkr':
            if self.is_option():
                return self.trade['T. Price'] * 100
            return self.trade['T. Price']
        elif self.format == 'cgtcalculator':
            return self.trade[4]

    def get_price_gbp(self):
        assert self.is_merged() == False
        if self.get_currency() == 'GBP':
            return self.get_price()
        elif self.get_currency() == 'USD':
            return self.get_price() / self.fx_rate
        else:
            assert False, "Currency not supported for trade: \n {}".format(self.trade)

    def get_stamp_duty(self, stamp_duty = 0):
        if self.is_option() or self.is_sell():
            return 0
        elif self.is_buy():
            return self.get_price_gbp() * self.get_quantity() * stamp_duty

    def get_fee_gbp(self):
        assert self.is_merged() == False
        if self.format == 'ibkr':
            if self.trade['Currency'] == 'GBP':
                return -1 * self.trade['Comm/Fee']
            elif self.trade['Currency'] == 'USD':
                fx = FXConverter()
                return -1 * self.trade['Comm/Fee'] / self.fx_rate
            else:
                assert False, "Currency not supported for trade: \n {}".format(self.trade)
        elif self.format == 'cgtcalculator':
            return self.trade[5]

    def __str__(self):
        s = "{:<10} {:<15} {:<10} £{:<10.2f} £{:<10.2f} {:<10.4f} {:<10}".format(
            self.id,
            self.get_date_time().strftime('%Y-%m-%d'),
            self.remaining_quantity if self.is_buy() else -1 * self.remaining_quantity,
            self.unit_price,
            self.unit_fee * self.initial_quantity,
            self.fx_rate,
            "Yes" if self.is_matched() else "No",
        )
        return s

    def get_ctg_calculator_format(self):
        assert self.is_merged() == False
        s = "{} {} {:>6} {:>4} {:>8.2f} {:>5.2f}".format(
            'B' if self.is_buy() else 'S',
            self.get_date_time().strftime('%d/%m/%Y'),
            self.get_symbol().replace(' ', '_'),
            self.get_quantity(),
            self.unit_price,
            self.get_fee_gbp(),
        )
        return s

    def get_headers():
        s = "{:<10} {:<15} {:<10} {:<11} {:<11} {:<10} {:<10}".format(
            "ID", "Date", "Quantity", "Price", "Comm/Fee", "USD/GBP", "Matched")
        return s

    def merge(self, trade):
        assert self.is_buy() == trade.is_buy()
        self.merged.append(trade)
        self.id += "_" + str(trade.id)
        self.unit_price = (self.unit_price * self.remaining_quantity + trade.unit_price * trade.remaining_quantity) / (self.remaining_quantity + trade.remaining_quantity)
        self.unit_fee = (self.unit_fee * self.remaining_quantity + trade.unit_fee * trade.remaining_quantity) / (self.remaining_quantity + trade.remaining_quantity)
        self.initial_quantity += trade.initial_quantity
        self.remaining_quantity += trade.remaining_quantity
        trade.remaining_quantity = 0


class Pool(Trade):
    """
    A Section 104 holding ('pool') is effectively a collection of shares,
    with an average acquisition cost and fees. Hence for simplicity it is
    represented as a Trade object.

    The only difference between trade is that new trades can be added to the
    pool and when that is done the unit_price and unit_fee are recomputed.
    """

    def __init__(self):
        self.format = None
        self.trade = None
        self.id = "Pool"

        # KEY VARIABLES
        self.unit_price = 0
        self.unit_fee = 0
        self.remaining_quantity = 0

    def add_to_pool(self, trade: Trade):
        # Pool is a special case Recompute average prices and fees
        self.unit_price = (self.unit_price * self.remaining_quantity + trade.unit_price * trade.remaining_quantity) / (self.remaining_quantity + trade.remaining_quantity)
        self.unit_fee = (self.unit_fee * self.remaining_quantity + trade.unit_fee * trade.remaining_quantity) / (self.remaining_quantity + trade.remaining_quantity)
        self.remaining_quantity += trade.remaining_quantity

        # Once a trade is moved to a pool,
        # it is considered matched on this instance but it still exists in the pool.
        trade.remaining_quantity = 0

    def apply_split(self, ratio):
        self.unit_price = self.unit_price / ratio
        self.unit_fee = self.unit_fee / ratio
        self.remaining_quantity = self.remaining_quantity * ratio

    def __str__(self):
        s = "{:<10} {:<15} {:<10} £{:<10.2f} £{:<10.2f} {:<10} {:<10}".format(
            self.id,
            "N/A",
            self.remaining_quantity,
            self.unit_price,
            self.unit_fee * self.remaining_quantity,
            "N/A",
            "N/A",
        )
        return s

class Forex(Trade):

    def __init__(self, trade, format = 'ibkr'):

        self.id = str(Trade.trade_id_counter)
        Trade.trade_id_counter += 1

        self.format = format
        self.trade = trade
        self.merged = []

        self.stamp_duty = 0
        self.fx_rate = trade['T. Price']

        self.unit_price = 1/trade['T. Price']
        self.unit_fee = self.get_fee_gbp() / self.get_quantity()
        self.remaining_quantity = self.get_quantity()
        self.initial_quantity = self.get_quantity()

    def get_quantity(self):
        return abs(self.trade['Proceeds'])

    def get_fee_gbp(self):
        return -1 * self.trade['Comm in GBP']

    # Forex is treated as shares
    def is_option(self):
        return False

    def is_buy(self):
        if self.format == 'ibkr':
            return self.trade['Proceeds'] > 0

    def __str__(self):
        s = "{:<10} {:<15} {:<10.2f} £{:<10.2f} £{:<10.6f} {:<10.4f} {:<10}".format(
            self.id,
            self.get_date_time().strftime('%Y-%m-%d'),
            self.remaining_quantity if self.is_buy() else -1 * self.remaining_quantity,
            self.unit_price,
            self.unit_fee * self.initial_quantity,
            self.fx_rate,
            "Yes" if self.is_matched() else "No",
        )
        return s


class Transfer(Trade):
    def __init__(self, row, id_prefix):
        self.id = id_prefix
        self.is_transfer = True
        self.format = 'ibkr_transfer'
        self.trade = row
        self.merged = []
        self.stamp_duty = 0
        
        self.date_time = row['Date/Time']
        self.fx_rate = FXConverter().get(self.date_time)
        
        # KEY VARIABLES (GBP)
        self.unit_price = self.get_price_gbp()
        self.unit_fee = 0.0
        self.remaining_quantity = row['Quantity']
        self.initial_quantity = row['Quantity']
        
    def get_date_time(self):
        return self.date_time
        
    def get_currency(self):
        return self.trade['CurrencyPrimary']
        
    def get_symbol(self):
        return self.trade['Symbol']
        
    def get_price(self):
        return self.trade['TransferPrice']
        
    def is_buy(self):
        return self.trade['Direction'] == 'IN'
        
    def is_sell(self):
        return self.trade['Direction'] == 'OUT'
        
    def is_option(self):
        if 'AssetClass' in self.trade:
            return self.trade['AssetClass'] == 'OPT'
        return False
        
    def apply_split(self, ratio):
        self.unit_price = self.unit_price / ratio
        self.remaining_quantity = self.remaining_quantity * ratio
        self.initial_quantity = self.initial_quantity * ratio

    def __str__(self):
        direction_sign = 1 if self.is_buy() else -1
        s = "{:<10} {:<15} {:<10.2f} £{:<10.2f} £{:<10.2f} {:<10.4f} {:<10}".format(
            self.id,
            self.get_date_time().strftime('%Y-%m-%d'),
            direction_sign * self.remaining_quantity,
            self.unit_price,
            0.0,
            self.fx_rate,
            "N/A",
        )
        return s

