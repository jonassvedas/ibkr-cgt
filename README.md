# IBKR UK Capital Gains Tax Calculator 🇬🇧

A command-line tool that takes Interactive Brokers (IBKR) account statements
and produces the figures required for UK Capital Gains Tax reporting as part of
the Self Assessment return.

The tool applies UK share matching rules (same-day, 30-day, and Section 104
pooling), supports shares, options, short positions, and foreign-currency
trades, and outputs both HMRC-ready totals and detailed per-asset calculations
for validation.

Web app: https://jonassvedas.github.io/ibkr-cgt/

## Supported features

- UK Capital Gains Tax calculations for Interactive Brokers (IBKR) accounts
- Outputs figures required for UK Self Assessment:
  - total disposal proceeds
  - total allowable costs
  - total gains and losses
  - number of disposals
- Detailed per-asset calculation reports for verification and auditing
- Shares and listed options
- Long and short positions
- UK share matching rules:
  - same-day rule
  - 30-day bed and breakfast rule
  - Section 104 pooling
- Traded options of the same series are matched using the same identification
  order: same-day, 30-day, then Section 104 pooling
- Stock splits corporate action
- IBKR commissions and fees
- Trades in USD, with calculations performed in GBP


## Example output

Example summary produced for a single UK tax year. These figures correspond directly to the values required for the UK Self Assessment Capital Gains Tax return.

```
================================================================================
All Trades for Tax Year: 2024–2025
================================================================================
Total gains:              £2,909.30
Total losses:             £-707.90
Number of disposals:      42
Disposal proceeds:        £16,373.43
Allowable costs:          £14,172.03
Total fees:               £7.45
================================================================================
```

In addition to the summary, the tool can optionally generate
detailed per-asset calculation reports showing exactly how each
disposal was matched and calculated. These are intended for
validation and record keeping.

```
================================================================================
Initial Trades: Tax Year: 2024-2025 Share: SNPS

ID         Date            Quantity   Price       Comm/Fee    USD/GBP    Matched
4          2023-07-05      5          £340.26     £0.79       1.2716     No
16         2023-11-30      10         £422.03     £0.79       1.2656     No
177        2025-01-17      -15        £433.41     £1.00       1.2198     No

--------------------------------------------------------------------------------
MATCHED 15 Shares of [Pool] with [177]
Avg. Buy : £394.77 + Fees: £0.105103 = £394.88
Avg. Sell: £433.41 - Fees: £0.105103 = £433.30

GAINS: 576.94 = 15 * ((394.77 + 0.105103) - (433.41 - 0.066867))

Remaining Trades: Tax Year: 2024-2025 Share: SNPS

ID         Date            Quantity   Price       Comm/Fee    USD/GBP    Matched
4          2023-07-05      0          £340.26     £0.79       1.2716     Yes
16         2023-11-30      0          £422.03     £0.79       1.2656     Yes
177        2025-01-17      0          £433.41     £1.00       1.2198     Yes
Pool       N/A             0          £394.77     £0.00       N/A        N/A

Number of disposals: 1
Disposal proceeds: £6501.11
Allowable costs: £5924.16
Gains:          £576.942762938186
Losses:         £0
Fees:           £2.5795588951619615
Income:         £579.5223218333476

================================================================================
```

## Installation

Clone the repository and install locally:

```bash
git clone https://github.com/jonassvedas/ibkr-cgt
cd ibkr-cgt
```

### Using `uv` (recommended)

```bash
uv pip install .
```

### Using `pip`

```bash
    pip install .
```

After installation, the `ibkr-cgt` command should be available in your environment.

---

## Usage

### 1. Export reports from Interactive Brokers

Export **Realized Summary** reports in CSV format from IBKR following the steps:
- Portfolio
- Performance & Reports
- Statements
- Realized Summary
- Period: Custom Date Range
  for example: 2020-04-06 to 2024-04-05
- Download as CSV

### Important

Due to UK Capital Gains Tax rules, you must provide:
- reports from previous tax years (ideally from account inception)
- at least 30 days of the following tax year

This is required for:
- Section 104 pooling
- the 30-day bed and breakfast rule
- positions spanning multiple tax years

Providing only a single tax year will produce incorrect results.

---

### 2. Export Position Transfers (IBKR Flex Query)

If you have transferred positions into your IBKR account (e.g. from an employee share plan or another broker), you must provide a **Position Transfers** CSV report using the `--transfers` parameter.

To configure this in Interactive Brokers:
1. Navigate to **Performance & Reports** -> **Flex Queries**.
2. Create a new **Activity Flex Query** and add the **Transfers** section.
3. Select the following **required fields** when configuring the query:
   - `Symbol`: The stock ticker symbol.
   - `Date`: The transfer date (Format: `YYYYMMDD`).
   - `Direction`: Transfer direction (`IN` or `OUT`).
   - `Quantity`: The number of shares.
   - `TransferPrice`: The transfer cost basis per share (in the transfer currency).
   - `CurrencyPrimary`: The currency of the transfer price (e.g. `USD`).
   
   *Note: Other fields (such as `ClientAccountID`, `Description`, `DateTime`, `SettleDate`, `DeliveringBroker`, etc.) are parsed but not used, and can be safely included or omitted.*
4. Save the query, execute it for your custom date range, and download the report as a CSV file.

---

### 3. Export Equate Plus History (ESPP/RSU)

To reconcile position transfers with your original ESPP/RSU acquisition lots, you can pass your history export file using the `--equate-plus-espp` argument in `SYMBOL:FILE` format (e.g., `IBM:espp_history.csv`).

To ensure the calculator can match older transfers against their original purchase dates and values, export the transaction history report from the Equate Plus dashboard:
1. On the Equate Plus dashboard, click the portfolio export icon next to **YOUR PORTFOLIO**:

   ![Equate Plus Export Icon](docs/images/equate_plus_export_history.png)

2. Save the downloaded history spreadsheet.

---

### 4. Run the tool

Run the tool by specifying the tax year, your IBKR realized summaries, and (optionally) your transfers, ESPP exports, and ESPP discounts:

```bash
ibkr-cgt \
  --tax_year 2025 \
  --ibkr \
    realized_summary_2024.csv \
    realized_summary_2025.csv \
  --transfers \
    transfers.csv \
  --equate-plus-espp \
    IBM:espp_history.csv \
  --espp-discount \
    IBM:0.15
```

If your ESPP scheme has a fixed discount (e.g. 15%), you can specify `--espp-discount SYMBOL:DISCOUNT` (e.g. `IBM:0.15`) to programmatically inflate the purchase prices to their correct Fair Market Values for Capital Gains Tax calculations.

Multiple reports of the same type can be provided. They are concatenated internally before processing.

For full usage information:

```bash
ibkr-cgt --help
```

## Foreign exchange rates

Daily foreign exchange rates against Sterling are downloaded from the
Bank of England:

- https://www.bankofengland.co.uk/

The repository includes FX rate files for a limited set of tax years.
If you intend to use this tool for other periods, you must download
and add the appropriate FX files to the `fx_rates/` directory, where the tool will
find them automatically.

## Contributing

Contributions are welcome.
Please feel free to submit pull requests for bug fixes, improvements, or extensions.
For larger changes, opening an issue first is encouraged.

## Disclaimer

This software is provided to assist with calculating UK Capital Gains Tax figures
for completing a Self Assessment tax return.

While the tool is designed to be used directly for tax reporting, no guarantee is
made that the results are correct in all cases or cover every possible scenario.

You are responsible for reviewing the outputs and submitting accurate information
to HMRC.

Use this software entirely at your own risk.
