from datetime import datetime
import logging
from ibkr_cgt.trade import Trade, Pool, Forex, Transfer


class TradeClass:
    """

    Disposed shares are identified using the following rules in order:

    First	Shares acquired on the same day as the disposal (the ‘same day’ rule).

            Same day rule: If you buy and sell shares of the same class on the same
            day all the buy and sell transactions are treated as a single transaction
            for CGT purposes.

    Second	Shares acquired in the 30 days following the day of disposal
            (the ‘bed and breakfasting’ rule) provided the person making
            the disposal was resident in the UK at the time of the acquisition.

            Bed and Breakfast rule: If you sell shares and buy back the same shares within 30 days
            the loss is disallowed for tax purposes, but gains are still taxable.

            Even sales that are matched in the next financial year due to this rule must
            be reported on the current financial year. Same with buy that matches sale from
            the previous financial year. Simple check for this is on B&B match check which financial
            year the sale is on. If its in the current then count towards the current year.

    Third	Shares in the Section 104 holding.

            A Section 104 holding ('pool') is a concept in UK Capital Gains Tax (CGT)
            that applies to shares or securities of the same class in the same
            company acquired by an individual or entity. It pools all such shares
            into a single holding for tax purposes, treating them as a single
            asset with an averaged acquisition cost. This simplifies the
            calculation of gains or losses when shares are sold.

    For short trades where no prior holdings exist in the Section 104 pool,
    future acquisitions can be matched with the disposal.
    """

    def __init__(self, trades = None, format = 'ibkr', stamp_duty=0, tax_year=2023):
        self.all_trades = []

        self.name = None
        self.pool = Pool()

        self.gains = 0
        self.losses = 0
        self.fees = 0
        self.disposal_proceeds = 0
        self.allowable_costs = 0
        self.disposals = 0
        self.income = 0
        self.TAX_YEAR = tax_year
        self.splits = []

        self.processed = False

        self.stamp_duty = stamp_duty

        if trades is not None:
            for trade in trades:
                self.add_trade(trade, format)

        self.validate()

    def is_trade_in_curr_tax_year(self, trade):
        return trade.get_date() >= self.get_tax_year_start(self.TAX_YEAR) and \
               trade.get_date() <= self.get_tax_year_end(self.TAX_YEAR)

    def get_tax_year_start(self, year):
        return datetime(year, 4, 6).date()

    def get_tax_year_end(self, year):
        return datetime(year + 1, 4, 5).date()

    def is_option(self):
        return self.all_trades[0].is_option()

    def get_stamp_duty(self):
        total = 0
        for t in self.all_trades:
            total += t.get_stamp_duty(0.005)

    def validate(self):
        for index, trade in enumerate(self.all_trades):
            if index == 0:
                continue
            assert self.all_trades[index - 1].get_date() <= trade.get_date()

    def add_trade(self, trade, format = 'ibkr'):
        if format == 'ibkr':
            trade_obj = Trade(trade, 'ibkr', self.stamp_duty)
        elif format == 'cgtcalculator':
            trade_obj = Trade(trade, 'cgtcalculator', self.stamp_duty)
        else:
            assert False, "Trade format not supported"

        if self.name is None:
            self.name = trade_obj.get_symbol()
        else:
            assert self.name == trade_obj.get_symbol()

        self.all_trades.append(trade_obj)

    def add_forex(self, trade, format = 'ibkr'):
        if format == 'ibkr':
            trade_obj = Forex(trade, 'ibkr')

        if self.name is None:
            self.name = trade_obj.get_symbol()
        else:
            assert self.name == trade_obj.get_symbol()

        self.all_trades.append(trade_obj)

    def add_transfer(self, transfer_row, id_prefix):
        trade_obj = Transfer(transfer_row, id_prefix)
        if self.name is None:
            self.name = trade_obj.get_symbol()
        else:
            assert self.name == trade_obj.get_symbol()
        self.all_trades.append(trade_obj)


    def add_stock_splits(self, splits):
        self.splits.extend(splits)

    def do_merge(self, trades, buy=True):
        # get first buy or sell
        i = 0;
        curr = None
        merges = 0
        original_len = len(trades)
        tr = trades

        for index, trade in enumerate(tr):
            if trade.is_buy() == buy and not getattr(trade, 'is_transfer', False):
                curr = trade
                i = index + 1
                break

        while i < len(tr):
            if tr[i].is_buy() == buy and not getattr(tr[i], 'is_transfer', False):
                if tr[i].get_date() == curr.get_date():
                    curr.merge(tr[i])
                    merges += 1
                    tr.pop(i)
                    continue
                elif tr[i].get_date() > curr.get_date():
                    curr = tr[i]
                    i += 1
            else:
                i += 1
        assert len(tr) == original_len - merges
        return tr

    def merge_same_day_trades(self, trades):
        tmp = self.do_merge(trades, buy=True)
        tmp = self.do_merge(tmp, buy=False)
        return tmp

    def same_day_rule_match(self, fifo_ref, trade):
        for prev_trade in fifo_ref:
            if prev_trade.get_date() == trade.get_date():
                match = prev_trade.match(trade)
                self.update_metrics(trade, prev_trade, match)
                if trade.is_matched():
                    logging.debug("matched using same day rule")
                    res = True
                    break
        # cleanup fifo_ref
        fifo_ref[:] = [trade for trade in fifo_ref if not trade.is_matched()]

    def count_disposals(self, trades):
        for trade in trades:
            if trade.is_sell() and not getattr(trade, 'is_transfer', False):
                if self.is_trade_in_curr_tax_year(trade):
                    self.disposals += 1
                    self.disposal_proceeds += trade.remaining_quantity * trade.unit_price


    def process_forex(self):
        if self.processed:
            logging.warning("WARNING: class already processed")
        self.processed = True

        trades = self.all_trades

        self.count_disposals(trades)

        for trade in trades:
            if trade.is_buy():
                self.pool.add_to_pool(trade)
            if trade.is_sell():
                if self.pool.remaining_quantity == 0:
                    logging.error("ERROR: shorting currency not supported")
                    return
                match = self.pool.match(trade)
                self.update_metrics(trade, self.pool, match)

    def process_class(self):
        if self.processed:
            logging.warning("WARNING: class already processed")
        self.processed = True

        self.all_trades.sort(key=lambda t: (t.get_date_time(), getattr(t, 'is_transfer', False)))
        self.validate()

        trades = self.all_trades
        trades = self.merge_same_day_trades(trades)

        self.count_disposals(trades)

        logging.debug(f"\nProcessing class: {self.name}")
        pending_buy_fifo = []
        pending_sell_fifo = []
        split_index = 0

        for index, trade in enumerate(trades):

            # check for splits
            if self.splits:
                while split_index < len(self.splits) and trade.get_date() >= self.splits[split_index].get_date():
                    split = self.splits[split_index]
                    split_index += 1
                    logging.debug(f"Processing stock split on {split.get_date()} with ratio {split.get_ratio()}")
                    # Apply split to pending buys
                    for pb in pending_buy_fifo:
                        pb.apply_split(split.get_ratio())
                    # Apply split to pending sells
                    for ps in pending_sell_fifo:
                        ps.apply_split(split.get_ratio())
                    # Apply split to pool
                    self.pool.apply_split(split.get_ratio())
                    print("-"*80)
                    print(f"SPLIT: {split}")

            # Check if this is a Transfer
            if getattr(trade, 'is_transfer', False):
                if trade.is_buy():
                    # Transfer IN
                    self.add_list_to_pool(pending_buy_fifo)
                    self.pool.add_to_pool(trade)
                    logging.info(f"TRANSFER IN: {trade.initial_quantity} shares of {self.name} on {trade.get_date()} with cost basis £{trade.unit_price:.2f}")
                    continue
                else:
                    # Transfer OUT
                    self.add_list_to_pool(pending_buy_fifo)
                    qty_to_remove = min(trade.remaining_quantity, self.pool.remaining_quantity)
                    if qty_to_remove > 0:
                        self.pool.remaining_quantity -= qty_to_remove
                        trade.remaining_quantity -= qty_to_remove
                        logging.info(f"TRANSFER OUT: {qty_to_remove} shares of {self.name} on {trade.get_date()} removed from pool")
                    if trade.remaining_quantity > 0:
                        logging.warning(f"WARNING: Transfer OUT of {trade.remaining_quantity} shares of {self.name} on {trade.get_date()} exceeds pool quantity ({self.pool.remaining_quantity})")
                    continue


            # NEGATIVE PORTFOLIO
            if trade.is_buy():
                if len(pending_sell_fifo) == 0:
                    pending_buy_fifo.append(trade)
                    logging.debug("added buy to pending_buy_fifo")
                    continue

                if len(pending_sell_fifo) > 0:
                    logging.debug("shorting process match")
                    if trade.get_date() == pending_sell_fifo[-1].get_date():
                        self.same_day_rule_match(pending_sell_fifo, trade)

                # bed and breakfast rule
                if not trade.is_matched():
                    i = 1
                    while(index + i) < len(trades):
                        diff = trades[index + i].get_date() - trade.get_date()
                        if diff.days <= 30:
                            if trades[index + i].is_sell():
                                match = trades[index + i].match(trade)
                                self.update_metrics(trade, trades[index + i], match)
                                if trade.is_matched():
                                    logging.debug("short matched using bed and breakfast rule")
                                    break
                            i += 1
                        else:
                            break
                # Match fifo style
                if not trade.is_matched():
                    for sell in pending_sell_fifo:
                        match = sell.match(trade)
                        self.update_metrics(trade, sell, match)
                        if trade.is_matched():
                            logging.debug("short matched using fifo")
                            break

                if not trade.is_matched():
                    pending_buy_fifo.append(trade)

            # POSITIVE PORTFOLIO
            if trade.is_sell():
                if len(pending_buy_fifo) == 0 and self.pool.remaining_quantity == 0:
                    logging.debug("shorting detected")
                    pending_sell_fifo.append(trade)
                    continue

                # Same day rule, go over buys and match in fifo order
                if len(pending_buy_fifo) > 0:
                    if trade.get_date() == pending_buy_fifo[-1].get_date():
                        self.same_day_rule_match(pending_buy_fifo, trade)
                    else:
                        # Clear pending buy fifo
                        self.add_list_to_pool(pending_buy_fifo)

                # Check if the trade is a bed and breakfast sale
                if not trade.is_matched():
                    i = 1
                    while(index + i) < len(trades):
                        diff = trades[index + i].get_date() - trade.get_date()
                        if diff.days <= 30:
                            if trades[index + i].is_buy():
                                match = trades[index + i].match(trade)
                                self.update_metrics(trade, trades[index + i], match)
                                if trade.is_matched():
                                    logging.debug("matched using bed and breakfast rule")
                                    break
                            i += 1
                        else:
                            break

                if not trade.is_matched():
                    logging.debug("section 104 holding match")
                    match = self.pool.match(trade)
                    self.update_metrics(trade, self.pool, match)
                    if not trade.is_matched():
                        pending_sell_fifo.append(trade)



    def update_metrics(self, trade1: Trade, trade2: Trade, match):
        sell = trade1 if trade1.is_sell() else trade2
        buy = trade1 if trade1.is_buy() else trade2

        if not self.is_trade_in_curr_tax_year(sell):
            logging.warning("NOTE: sale trade is not in current tax year")
            return

        fees = match * (sell.unit_fee + buy.unit_fee)
        logging.debug(f"match={match}, sell.unit_fee={sell.unit_fee}, buy.unit_fee={buy.unit_fee}, fees={fees}")

        self.allowable_costs += match * buy.unit_price + fees
        self.income += match * (sell.unit_price - buy.unit_price)
        profit = match * ((sell.unit_price - sell.unit_fee) - (buy.unit_price + buy.unit_fee))

        str_profit = "{} * (({:.2f} + {:.2f}) - ({:.2f} - {:.2f}))".format(
            match, buy.unit_price, buy.unit_fee, sell.unit_price, sell.unit_fee)

        if profit >= 0:
            self.gains += profit
            logging.info("GAINS: {:.2f} = {}".format(profit, str_profit))
        else:
            self.losses += profit
            logging.info("-LOSSES: {:.2f} = {}".format(profit, str_profit))

        self.fees += fees

    def add_list_to_pool(self, fifo):
        for buy in fifo:
            self.pool.add_to_pool(buy)
        fifo.clear()

    def __str__(self):
        s = "\n"
        s += Trade.get_headers() + "\n"
        for trade in self.all_trades:
            s += str(trade) + "\n"
        if self.processed:
            s += str(self.pool) + "\n"

        if self.splits:
            s += "\nStock Splits:\n"
            for split in self.splits:
                s += str(split) + "\n"

        if self.processed:
            s += "\n"
            s += "{:<15} {}\n".format("Number of disposals:", self.disposals)
            s += "{:<15} £{:.2f}\n".format("Disposal proceeds:", self.disposal_proceeds)
            s += "{:<15} £{:.2f}\n".format("Allowable costs:", self.allowable_costs)
            s += "{:<15} £{:.2f}\n".format("Gains:", self.gains)
            s += "{:<15} £{:.2f}\n".format("Losses:", self.losses)
            s += "{:<15} £{:.2f}\n".format("Fees:", self.fees)
            s += "{:<15} £{:.2f}\n".format("Income:", self.income)
        return s


    def to_ctg_calculator_format(self):
        s = ""
        for trade in self.all_trades:
            s += trade.get_ctg_calculator_format() + "\n"
        return s


class StockSplit:
    def __init__(self, split):
        self.date = datetime.strptime(split['Date/Time'], "%Y-%m-%d, %H:%M:%S").date()
        self.description = split['Description']
        # e.g.:
        # AVGO(US11135F1012) Split 10 for 1 (AVGO, BROADCOM INC, US11135F1012)
        self.symbol = self.description.split(' ')[0].split('(')[0]
        self.ratio = self.description.split(' ')[2]  # '10 for 1'

        parts = self.description.split('Split')[1].strip()
        ratio_str = parts.split('(')[0].strip()  # '10 for 1'
        num, _, den = ratio_str.partition(' for ')
        self.ratio = float(num) / float(den)

        self.quantity = split['Quantity']


    def get_date(self):
        return self.date

    def get_symbol(self):
        return self.symbol

    def get_ratio(self):
        return self.ratio

    def get_quantity(self):
        return self.quantity

    def __str__(self):
        s = f"{self.symbol} on {self.date}, ratio: {self.ratio}"
        return s
