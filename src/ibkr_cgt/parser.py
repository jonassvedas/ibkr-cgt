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
    res['Date'] = res['Date'].astype(str)
    res['Date/Time'] = pd.to_datetime(res['Date'], format='%Y%m%d', errors='coerce')
    
    res = res.dropna(subset=['Date/Time', 'Quantity', 'TransferPrice'])
    res = res.sort_values(by='Date/Time')
    return res


EQUATE_PLUS_COLUMNS = [
    'Allocation date',
    'Quantity',
    'Purchase FMV',
]


def parse_equate_plus(files_with_symbols):
    """
    Parses one or more Equate Plus CSV export files.
    Supports two formats:
    - Shares format: Allocation date, Quantity, Purchase FMV
    - History format: Contribution date, Purchased shares, Purchase price
    """
    all_lots = []
    for symbol, file in files_with_symbols:
        df = pd.read_csv(file)
        
        # Detect format
        if 'Contribution date' in df.columns and 'Purchased shares' in df.columns:
            # History format
            date_col = 'Contribution date'
            qty_col = 'Purchased shares'
            price_col = 'Purchase price'
            fmv_col = None
        elif 'Allocation date' in df.columns and 'Quantity' in df.columns:
            # Shares format
            date_col = 'Allocation date'
            qty_col = 'Quantity'
            price_col = 'Purchase price' if 'Purchase price' in df.columns else None
            fmv_col = 'Purchase FMV' if 'Purchase FMV' in df.columns else None
        else:
            raise ParserError(f"Unsupported Equate Plus CSV format in file: {file}")

        # Clean Quantity
        df[qty_col] = df[qty_col].astype(str).str.replace(',', '')
        df[qty_col] = pd.to_numeric(df[qty_col], errors='coerce')

        # Clean Prices
        if price_col:
            df[price_col] = df[price_col].astype(str).str.replace(',', '')
            df[price_col] = pd.to_numeric(df[price_col], errors='coerce')
        if fmv_col:
            df[fmv_col] = df[fmv_col].astype(str).str.replace(',', '')
            df[fmv_col] = pd.to_numeric(df[fmv_col], errors='coerce')

        # Drop rows where quantity is missing
        df = df.dropna(subset=[qty_col])

        # Parse Date
        df[date_col] = pd.to_datetime(df[date_col], format='%d %b %Y', errors='coerce')
        df = df.dropna(subset=[date_col])

        for _, row in df.iterrows():
            purchase_price = float(row[price_col]) if (price_col and not pd.isna(row[price_col])) else None
            if fmv_col:
                purchase_fmv = float(row[fmv_col]) if not pd.isna(row[fmv_col]) else None
            else:
                purchase_fmv = purchase_price
            
            # If purchase_fmv is missing, skip
            if purchase_fmv is None:
                continue
            if purchase_price is None:
                purchase_price = purchase_fmv

            all_lots.append({
                'Symbol': symbol,
                'Allocation date': row[date_col],
                'Quantity': float(row[qty_col]),
                'Purchase Price': purchase_price,
                'Purchase FMV': purchase_fmv,
                'RemainingQuantity': float(row[qty_col]),
            })

    return all_lots


