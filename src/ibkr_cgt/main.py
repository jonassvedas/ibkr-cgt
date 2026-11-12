import argparse
import sys
import logging
from datetime import datetime
from ibkr_cgt.fx_converter import FXConverter
from ibkr_cgt.trade_class import TradeClass
from ibkr_cgt.parser import parse, parse_forex, parse_stock_splits, parse_transfers, parse_equate_plus

STAMP_DUTY = 0.000
TAX_YEAR = 2023

def print_all_trades_as_cgtcalc(trade_classes):
    for trade in trade_classes.values():
        if trade.is_option():
            continue
        print(trade.to_ctg_calculator_format())

def build_trade_classes(trades, splits=None, tax_year=None, stamp_duty=None, transfers=None):
    if tax_year is None:
        tax_year = TAX_YEAR
    if stamp_duty is None:
        stamp_duty = STAMP_DUTY

    trade_classes = {}
    for _, row in trades.iterrows():
        symbol = row['Symbol']
        if symbol not in trade_classes:
            trade_classes[symbol] = TradeClass(stamp_duty=stamp_duty, tax_year=tax_year)
            if splits and symbol in splits:
                trade_classes[symbol].add_stock_splits(splits[symbol])
        trade_classes[symbol].add_trade(row)

    if transfers is not None:
        transfer_id_counter = 1
        for _, row in transfers.iterrows():
            symbol = row['Symbol']
            if symbol not in trade_classes:
                trade_classes[symbol] = TradeClass(stamp_duty=stamp_duty, tax_year=tax_year)
                if splits and symbol in splits:
                    trade_classes[symbol].add_stock_splits(splits[symbol])
            direction_prefix = "T-IN" if row['Direction'] == 'IN' else "T-OUT"
            id_str = f"{direction_prefix}-{transfer_id_counter}"
            transfer_id_counter += 1
            trade_classes[symbol].add_transfer(row, id_str)

    return trade_classes

def build_forex_classes(trades, tax_year=None, stamp_duty=None):
    if tax_year is None:
        tax_year = TAX_YEAR
    if stamp_duty is None:
        stamp_duty = STAMP_DUTY

    trade_classes = {}
    for _, row in trades.iterrows():
        symbol = row['Symbol']
        if symbol not in trade_classes:
            trade_classes[symbol] = TradeClass(stamp_duty=stamp_duty, tax_year=tax_year)
        trade_classes[symbol].add_forex(row)
    return trade_classes

def filter_trades_upto(tax_year, trades):
    # return all trade up to current financial year end + 1 month for B&B rule
    return trades[trades['Date/Time'] <= datetime(tax_year + 1, 4 + 1, 5)]

def reconcile_transfers_with_espp(transfers, espp_lots, espp_discounts=None):
    """
    Reconciles transfer IN dates and prices with original ESPP purchases from Equate Plus.
    Overwrites transfer Date/Time and Date with matching ESPP Allocation date.
    """
    # Apply ESPP discounts to inflate purchase prices to FMV if needed
    if espp_discounts:
        for lot in espp_lots:
            symbol = lot['Symbol']
            if symbol in espp_discounts:
                discount = espp_discounts[symbol]
                if lot['Purchase FMV'] == lot['Purchase Price']:
                    inflated_fmv = lot['Purchase Price'] / (1.0 - discount)
                    lot['Purchase FMV'] = inflated_fmv
                    logging.info(f"INFLATED: Reconstructed FMV for {symbol} lot on {lot['Allocation date'].strftime('%Y-%m-%d')} from discounted price {lot['Purchase Price']} to FMV {inflated_fmv:.4f} using {discount*100}% discount.")

    for idx, row in transfers.iterrows():
        if row['Direction'] != 'IN':
            continue

        symbol = row['Symbol']
        qty = row['Quantity']
        price = row['TransferPrice']

        # Find candidates
        candidates = []
        for lot in espp_lots:
            if lot['Symbol'] == symbol:
                # Compare TransferPrice with both Purchase Price and Purchase FMV
                price_diff_fmv = abs(lot['Purchase FMV'] - price)
                price_diff_price = abs(lot.get('Purchase Price', lot['Purchase FMV']) - price)
                min_diff = min(price_diff_fmv, price_diff_price)
                
                # Relative tolerance of 0.1% or absolute tolerance of 0.05
                if (min_diff / price <= 0.001) or (min_diff <= 0.05):
                    if lot['RemainingQuantity'] > 0:
                        candidates.append((min_diff, lot))

        # Sort candidates by price difference
        candidates.sort(key=lambda x: x[0])

        # Try to find a match
        matched = False
        for _, lot in candidates:
            # If the lot has enough remaining quantity, match fully
            if lot['RemainingQuantity'] >= qty - 0.0001:
                lot['RemainingQuantity'] -= qty
                transfers.at[idx, 'Date/Time'] = lot['Allocation date']
                transfers.at[idx, 'Date'] = lot['Allocation date'].strftime('%Y%m%d')
                
                # Overwrite transfer price with the correct/inflated FMV!
                original_price = price
                transfers.at[idx, 'TransferPrice'] = lot['Purchase FMV']

                # Check if exact quantity match (within 0.01)
                if abs(lot['Quantity'] - qty) <= 0.01:
                    logging.info(f"RECONCILED: Transfer IN of {qty:.3f} {symbol} shares on {row['Date']} matched exactly with ESPP purchase on {lot['Allocation date'].strftime('%Y-%m-%d')} (Price: {original_price} -> FMV: {lot['Purchase FMV']:.4f})")
                else:
                    logging.info(f"RECONCILED: Transfer IN of {qty:.3f} {symbol} shares on {row['Date']} matched with ESPP purchase on {lot['Allocation date'].strftime('%Y-%m-%d')}")
                    logging.debug(f"DEBUG: Partial match: Transfer IN of {qty:.3f} {symbol} shares matched with ESPP lot of {lot['Quantity']:.3f} shares on {lot['Allocation date'].strftime('%Y-%m-%d')} (Price: {original_price} -> FMV: {lot['Purchase FMV']:.4f})")
                matched = True
                break

        # If no lot had enough remaining quantity, but we have candidates, match the first candidate partially
        if not matched and candidates:
            _, lot = candidates[0]
            matched_qty = lot['RemainingQuantity']
            lot['RemainingQuantity'] = 0
            transfers.at[idx, 'Date/Time'] = lot['Allocation date']
            transfers.at[idx, 'Date'] = lot['Allocation date'].strftime('%Y%m%d')
            
            # Overwrite transfer price with the correct/inflated FMV!
            transfers.at[idx, 'TransferPrice'] = lot['Purchase FMV']
            
            logging.warning(f"WARNING: Transfer IN of {qty:.3f} {symbol} shares on {row['Date']} partially matched with ESPP purchase of {lot['Quantity']:.3f} shares (remaining {matched_qty:.3f}) on {lot['Allocation date'].strftime('%Y-%m-%d')}. Overwriting date with ESPP date and price with FMV.")
            matched = True

        if not matched:
            logging.warning(f"WARNING: Could not reconcile Transfer IN of {qty:.3f} {symbol} shares on {row['Date']} at price {price} with any ESPP purchase lot.")

    return transfers

def cgt(args=None):
    # Instantiate the FXConverter Singleton
    try:
        FXConverter('fx_rates')
    except Exception as e:
        logging.critical(f"ERROR: {e}")
        sys.exit(1)

    trades = parse(args.ibkr, 'Trades')
    trades = filter_trades_upto(TAX_YEAR, trades)

    splits = parse_stock_splits(args.ibkr, 'Corporate Actions')
    
    transfers = None
    if args.transfers:
        print("=" * 80)
        print("WARNING / INFO: Position transfers have been loaded.")
        print("Please note that transferred positions are added directly to/removed from")
        print("the Section 104 pool on their acquisition date (or transfer date if unreconciled),")
        print("bypassing same-day and 30-day rules.")
        print("You must ensure that the transfer dates and cost bases are correct, and")
        print("understand how these positions relate to your HMRC Section 104 obligation.")
        print("=" * 80)
        
        transfers = parse_transfers(args.transfers)
        
        if args.equate_plus_espp:
            espp_files = []
            for entry in args.equate_plus_espp:
                if ':' in entry:
                    sym, file_path = entry.split(':', 1)
                    espp_files.append((sym.upper(), file_path))
                else:
                    logging.error(f"ERROR: --equate-plus-espp must be specified as SYMBOL:FILE (e.g. IBM:{entry})")
                    sys.exit(1)
            
            espp_lots = parse_equate_plus(espp_files)
            
            # Parse espp_discount map
            espp_discounts = {}
            if args.espp_discount:
                for entry in args.espp_discount:
                    if ':' in entry:
                        sym, disc_str = entry.split(':', 1)
                        try:
                            espp_discounts[sym.upper()] = float(disc_str)
                        except ValueError:
                            logging.warning(f"WARNING: Invalid discount value for symbol {sym}: {disc_str}")
            
            transfers = reconcile_transfers_with_espp(transfers, espp_lots, espp_discounts)
            
        transfers = filter_trades_upto(TAX_YEAR, transfers)

    trade_classes = build_trade_classes(trades, splits, TAX_YEAR, STAMP_DUTY, transfers)

    total_gains = 0
    total_disposals = 0
    total_disposal_proceeds = 0
    total_fees = 0
    total_losses = 0
    total_allowable_costs = 0

    for symbol, cls in trade_classes.items():
        if args.options_only and not cls.is_option():
            continue
        if args.shares_only and cls.is_option():
            continue

        # REPORT PRINTING
        print ("=" * 80)
        print("Initial Trades: Tax Year: {}-{} {}"
              .format(TAX_YEAR, TAX_YEAR+1, "Option: " if cls.is_option() else "Share: ") + symbol)

        if args.verbose:
            print(cls.to_ctg_calculator_format())

        print(cls) # initial portfolio state
        cls.process_class() # prints MATCHES

        print("\nRemaining Trades: Tax Year: {}-{} {}"
              .format(TAX_YEAR, TAX_YEAR+1, "Option: " if cls.is_option() else "Share: ") + symbol)
        print(cls) # final portfolio state

        total_gains += cls.gains
        total_disposals += cls.disposals
        total_disposal_proceeds += cls.disposal_proceeds
        total_allowable_costs += cls.allowable_costs
        total_fees += cls.fees
        total_losses += cls.losses

    # TOTALS PRINTING
    print ("=" * 80)
    if args.options_only:
        print("Options for Tax Year: {}-{}".format(TAX_YEAR, TAX_YEAR + 1))
    elif args.shares_only:
        print("Options for Tax Year: {}-{}".format(TAX_YEAR, TAX_YEAR + 1))
    else:
        print("All Trades for Tax Year: {}-{}".format(TAX_YEAR, TAX_YEAR + 1))
    print ("=" * 80)

    if STAMP_DUTY != 0:
        print("Stamp Duty: ", STAMP_DUTY)
    print("Total Gains:  {:.2f}".format(total_gains))
    print("Total Loss: {:.2f}".format(total_losses))
    print("Total Disposals:  {}".format(total_disposals))
    print("Total Disposal Proceeds:  {:.2f}".format(total_disposal_proceeds))
    print("Total Allowable Costs:  {:.2f}".format(total_allowable_costs))
    print("Total Fees:  {:.2f}".format(total_fees))
    # convert_to_cgtcalc_format(trades)

def forex(args=None):
    trades = parse_forex(args.ibkr, 'Trades')
    trades = filter_trades_upto(TAX_YEAR, trades)

    # print(trades)
    trade_classes = build_forex_classes(trades)

    for symbol, cls in trade_classes.items():
        # REPORT PRINTING
        print ("=" * 80)
        print("Initial Forex Trades: Tax Year: {}-{} {}"
              .format(TAX_YEAR, TAX_YEAR+1, "Forex: ") + symbol)

        print(cls) # initial portfolio state
        cls.process_forex() # prints MATCHES

        print("\nRemaining Trades: Tax Year: {}-{} {}"
              .format(TAX_YEAR, TAX_YEAR+1, "Forex: ") + symbol)
        print(cls) # final portfolio state


def main():
    parser = argparse.ArgumentParser(description="IBKR UK Tax Reporter")
    parser.add_argument("--ibkr", nargs='+', type=str, help="List of IBKR Realized Summary CSV files.")
    parser.add_argument("--transfers", nargs='+', type=str, help="List of IBKR Transfers CSV files.")
    parser.add_argument("--equate-plus-espp", nargs='+', type=str, help="List of Equate Plus CSV export files.")
    parser.add_argument("--espp-discount", nargs='+', type=str, help="ESPP discounts as SYMBOL:DISCOUNT (e.g. IBM:0.15)")
    parser.add_argument("--tax_year", type=int, default=2023, help="Tax year to report on.")
    parser.add_argument("-v", "--verbose", action="store_true", help="Increase output verbosity.")
    parser.add_argument("--options_only", action="store_true", help="Only process options.")
    parser.add_argument("--shares_only", action="store_true", help="Only process shares.")
    parser.add_argument("--forex", action="store_true", help="Forex report.")
    args = parser.parse_args()

    if args.verbose:
        logging.basicConfig(level=logging.DEBUG, stream=sys.stdout)
    else:
        logging.basicConfig(level=logging.INFO, stream=sys.stdout, format="%(message)s")

    if args.options_only and args.shares_only:
        logging.critical("Cannot specify both options_only and shares_only")

    if args.tax_year:
        global TAX_YEAR
        TAX_YEAR = args.tax_year

    if args.forex:
        forex(args)
    else:
        cgt(args)



if __name__ == "__main__":
    main()
