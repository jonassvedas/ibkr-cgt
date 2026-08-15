import pandas as pd
import csv
import logging
from io import StringIO
from ibkr_cgt.trade_class import StockSplit


class ParserError(ValueError):
    pass


TRADE_COLUMNS = [
    'Quantity',
    'Date/Time',
    'Comm/Fee',
    'T. Price',
    'Symbol',
    'Currency',
    'Asset Category',
]

FOREX_COLUMNS = [
    'Quantity',
    'Date/Time',
    'Comm in GBP',
    'T. Price',
    'Proceeds',
    'Symbol',
    'Currency',
]


def _rows_from_file(file):
    with open(file, 'r') as csvfile:
        csv_reader = csv.reader(csvfile)
        for row in csv_reader:
            yield row


def _rows_from_text(text):
    csv_reader = csv.reader(StringIO(text.lstrip('\ufeff')))
    for row in csv_reader:
        yield row


def _parse_ibkr_rows(row_iterables, table_name="Trades", forex=False):
    data = []
    headers = []

    for rows in row_iterables:
        for row in rows:
            if not row:
                continue
            if table_name in row[0]:
                if 'Header' == row[1]:
                    if headers != [] and not forex:
                        continue
                    headers = row
                elif 'Total' == row[1]:
                    continue
                elif 'SubTotal' == row[1]:
                    continue
                elif forex:
                    if 'Data' == row[1] and 'Forex' == row[3]:
                        data.append(row)
                elif 'Forex' == row[3]:
                    continue
                elif 'Data' == row[1]:
                    data.append(row)

    df = pd.DataFrame(data)
    df.columns = headers
    return df


def _validate_columns(df, required_columns, context):
    missing = [column for column in required_columns if column not in df.columns]
    if missing:
        raise ParserError(
            "{} CSV data is missing required column(s): {}. "
            "Upload IBKR Realized Summary CSV exports that include the Trades section."
            .format(context, ", ".join(missing))
        )


def format_trades(trades):
    _validate_columns(trades, TRADE_COLUMNS, "Trades")
    trades['Quantity'] = trades['Quantity'].str.replace(',', '')
    trades['Quantity'] = pd.to_numeric(trades['Quantity'], errors='coerce')
    trades['Date/Time'] = pd.to_datetime(trades['Date/Time'], format='%Y-%m-%d, %H:%M:%S')
    trades['Comm/Fee'] = pd.to_numeric(trades['Comm/Fee'], errors='coerce')
    trades['T. Price'] = pd.to_numeric(trades['T. Price'], errors='coerce')

    trades = trades.sort_values(by='Date/Time')

    # Add a new column with values corresponding to the DataFrame's index
    trades['id'] = trades.index

    # Checks
    if (trades['Comm/Fee'] > 0).any():
        logging.debug("WARNING: The following trades have positive fees."
            # "This occurs when the exchange "
            # "rebate exceeds the commission amount under Tiered Pricing. "
            # "In such cases, IBKR passes through the exchange rebates, "
            # "resulting in a positive total commission being reported. For tax reporting purposes, "
            # "the commission will be summed so that the will result in lower profits."
            )
        logging.debug("Positive costs: {}".format(trades[trades['Comm/Fee'] > 0].to_string(index=False)))

    return trades


def parse_ibkr_csv(files, table_name="Trades"):
    """
    Parses a list of the default UK IBKR Realized Summary
    report from IBKR UK in english.
    """
    return _parse_ibkr_rows((_rows_from_file(file) for file in files), table_name)


def parse_ibkr_csv_texts(texts, table_name="Trades"):
    return _parse_ibkr_rows((_rows_from_text(text) for text in texts), table_name)

def parse(files, table_name="Trades"):
    logging.debug("Files to process: {}".format(files))
    tmp = parse_ibkr_csv(files, table_name)
    if tmp.empty:
        raise ParserError(
            "No stock or option trade rows were found. Upload one or more IBKR "
            "Realized Summary CSV exports that include the Trades section."
        )
    tmp = format_trades(tmp)
    return tmp


def parse_texts(texts, table_name="Trades"):
    tmp = parse_ibkr_csv_texts(texts, table_name)
    if tmp.empty:
        raise ParserError(
            "No stock or option trade rows were found. Upload one or more IBKR "
            "Realized Summary CSV exports that include the Trades section."
        )
    tmp = format_trades(tmp)
    return tmp

def parse_forex(files, table_name="Trades"):
    """
    Parses a list of the default UK IBKR Realized Summary
    report from IBKR UK in english.
    """
    df = _parse_ibkr_rows((_rows_from_file(file) for file in files), table_name, forex=True)
    df = format_forex_trades(df)
    return df


def parse_forex_texts(texts, table_name="Trades"):
    df = _parse_ibkr_rows((_rows_from_text(text) for text in texts), table_name, forex=True)
    df = format_forex_trades(df)
    return df


def parse_stock_splits(files, table_name="Corporate Actions"):
    """
    Extract stock splits from the Corporate Actions table.
    Returns a dictionary of lists of trade classes keyed by symbol.
    """

    splits = []

    for file in files:
        for row in _rows_from_file(file):
            if not row:
                continue
            if table_name in row[0]:
                if 'Header' == row[1]:
                    headers = row
                elif 'Data' == row[1] and 'Stocks' == row[2]:
                    data = dict(zip(headers, row))
                    splits.append(StockSplit(data))

    # convert to dict
    res = {}
    for split in splits:
        if split.get_symbol() not in res:
            res[split.get_symbol()] = []
        res[split.get_symbol()].append(split)
    return res


def parse_stock_splits_texts(texts, table_name="Corporate Actions"):
    splits = []

    for text in texts:
        for row in _rows_from_text(text):
            if not row:
                continue
            if table_name in row[0]:
                if 'Header' == row[1]:
                    headers = row
                elif 'Data' == row[1] and 'Stocks' == row[2]:
                    data = dict(zip(headers, row))
                    splits.append(StockSplit(data))

    res = {}
    for split in splits:
        if split.get_symbol() not in res:
            res[split.get_symbol()] = []
        res[split.get_symbol()].append(split)
    return res


def format_forex_trades(trades):
    _validate_columns(trades, FOREX_COLUMNS, "Forex trades")
    trades['Quantity'] = trades['Quantity'].str.replace(',', '')
    trades['Quantity'] = pd.to_numeric(trades['Quantity'], errors='coerce')
    trades['Date/Time'] = pd.to_datetime(trades['Date/Time'], format='%Y-%m-%d, %H:%M:%S')
    trades['Comm in GBP'] = pd.to_numeric(trades['Comm in GBP'], errors='coerce')
    trades['T. Price'] = pd.to_numeric(trades['T. Price'], errors='coerce')
    trades['Proceeds'] =  pd.to_numeric(trades['Proceeds'], errors='coerce')

    trades = trades.sort_values(by='Date/Time')

    # Add a new column with values corresponding to the DataFrame's index
    trades['id'] = trades.index

    # Checks
    if (trades['Comm in GBP'] > 0).any():
        logging.debug("WARNING: The following trades have positive fees."
            # "This occurs when the exchange "
            # "rebate exceeds the commission amount under Tiered Pricing. "
            # "In such cases, IBKR passes through the exchange rebates, "
            # "resulting in a positive total commission being reported. For tax reporting purposes, "
            # "the commission will be summed so that the will result in lower profits."
            )
        logging.debug("Positive costs: {}".format(trades[trades['Comm in GBP'] > 0].to_string(index=False)))

    return trades


# def convert_to_cgtcalc_format(trades):
#     """
#     # 1. The 1st field indicates whether the trade is a buy or a sell. Valid values are B, S, BUY, SELL.
#     # 2. The 2nd field is the date. Valid date formats are dd/mm/yy or dd/mm/yyyy
#     # 3. The 3rd field identifies the company. I recommend using the company's epic since this is unique for each company in the London Stock Exchange. This should also ensure the live portfolio function will work ok. This field is case insensitive and must consist of 1 word only. If you use the company name then join separate words with an underscore or dash.
#     # 4. The 4th field is the number of shares traded.
#     # 5. The 5th field is the share price
#     # 6. The 6th field represents the costs associated with the trade. This really means broker's fees but its also valid to include telephone charges.
#     """

#     cgtcalc_df = pd.DataFrame(columns=['Trade Type', 'Date', 'Company', 'Shares', 'Price', 'Costs'])
#     cgtcalc_df['Trade Type'] = trades.apply(lambda row: 'B' if row['Quantity'] > 0 else 'S', axis=1)
#     cgtcalc_df['Date'] = trades['Date/Time'].dt.strftime('%d/%m/%Y')
#     cgtcalc_df['Company'] = trades['Symbol'].str.replace(' ', '_')
#     cgtcalc_df['Shares'] = trades['Quantity'].abs()
#     cgtcalc_df['Price'] = trades['T. Price']
#     cgtcalc_df['Costs'] = trades['Comm/Fee'] * -1
#     cgtcalc_df['Fee Currency'] = trades['Currency']

#     cgtcalc_df.to_csv('cgtcalculator.csv', index=False, sep='\t')


TRANSFER_COLUMNS = [
    'Symbol',
    'Date',
    'Direction',
    'Quantity',
    'TransferPrice',
    'CurrencyPrimary',
]


def parse_transfers(files):
    """
    Parses a list of IBKR Position Transfers CSV files.
    """
    dfs = []
    for file in files:
        df = pd.read_csv(file)
        dfs.append(df)
    
    if not dfs:
        raise ParserError("No transfer files provided.")
        
    res = pd.concat(dfs, ignore_index=True)
    _validate_columns(res, TRANSFER_COLUMNS, "Transfers")
    
    res['Quantity'] = res['Quantity'].astype(str).str.replace(',', '')
    res['Quantity'] = pd.to_numeric(res['Quantity'], errors='coerce')
    
    res['TransferPrice'] = res['TransferPrice'].astype(str).str.replace(',', '')
    res['TransferPrice'] = pd.to_numeric(res['TransferPrice'], errors='coerce')
    
    # Parse date. Dates in transfers are typically YYYYMMDD string or int
    res['Date/Time'] = pd.to_datetime(res['Date'].astype(str), format='%Y%m%d', errors='coerce')
    
    res = res.dropna(subset=['Date/Time', 'Quantity', 'TransferPrice'])
    res = res.sort_values(by='Date/Time')
    return res


EQUATE_PLUS_COLUMNS = [
    'Allocation date',
    'Quantity',
    'Purchase FMV',
]


def parse_equate_plus(files):
    """
    Parses one or more Equate Plus CSV export files.
    Extracts the stock symbol from the filename.
    """
    import re
    import os

    all_lots = []
    for file in files:
        # Extract symbol from filename, e.g. shares-IBM Common Stock.csv -> IBM
        filename = os.path.basename(file)
        match = re.search(r'shares-(\w+)', filename)
        symbol = match.group(1) if match else "UNKNOWN"

        df = pd.read_csv(file)
        _validate_columns(df, EQUATE_PLUS_COLUMNS, "Equate Plus")

        # Clean columns:
        # Quantity
        df['Quantity'] = df['Quantity'].astype(str).str.replace(',', '')
        df['Quantity'] = pd.to_numeric(df['Quantity'], errors='coerce')

        # Purchase FMV
        df['Purchase FMV'] = df['Purchase FMV'].astype(str).str.replace(',', '')
        df['Purchase FMV'] = pd.to_numeric(df['Purchase FMV'], errors='coerce')

        # Drop rows where Purchase FMV or Quantity is NaN
        df = df.dropna(subset=['Quantity', 'Purchase FMV'])

        # Parse Allocation Date: e.g., "8 Jun 2026"
        df['Allocation date'] = pd.to_datetime(df['Allocation date'], format='%d %b %Y', errors='coerce')
        df = df.dropna(subset=['Allocation date'])

        for _, row in df.iterrows():
            all_lots.append({
                'Symbol': symbol,
                'Allocation date': row['Allocation date'],
                'Quantity': float(row['Quantity']),
                'Purchase FMV': float(row['Purchase FMV']),
                'RemainingQuantity': float(row['Quantity']),
            })

    return all_lots


