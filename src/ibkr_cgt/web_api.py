import contextlib
import io
import json
import logging

from ibkr_cgt.fx_converter import FXConverter
from ibkr_cgt.main import build_trade_classes, filter_trades_upto
from ibkr_cgt.parser import parse_stock_splits_texts, parse_texts
from ibkr_cgt.trade import Trade


def _round_money(value):
    return round(float(value), 2)


def _asset_result(symbol, trade_class, initial_report, final_report, match_log):
    return {
        "symbol": symbol,
        "asset_type": "Options" if trade_class.is_option() else "Shares",
        "disposals": int(trade_class.disposals),
        "disposal_proceeds": _round_money(trade_class.disposal_proceeds),
        "allowable_costs": _round_money(trade_class.allowable_costs),
        "gains": _round_money(trade_class.gains),
        "losses": _round_money(trade_class.losses),
        "fees": _round_money(trade_class.fees),
        "income": _round_money(trade_class.income),
        "initial_report": initial_report,
        "final_report": final_report,
        "match_log": match_log.strip(),
    }


def calculate_cgt(csv_texts, fx_csv_texts, tax_year, options_only=False, shares_only=False, stamp_duty=0):
    """
    Browser-friendly calculation entry point.

    All inputs are in-memory text payloads, and the return value is JSON-serializable.
    """
    if options_only and shares_only:
        raise ValueError("Cannot specify both options_only and shares_only")

    Trade.trade_id_counter = 0
    FXConverter.from_csv_texts(fx_csv_texts)

    trades = parse_texts(csv_texts, 'Trades')
    trades = filter_trades_upto(tax_year, trades)
    splits = parse_stock_splits_texts(csv_texts, 'Corporate Actions')
    trade_classes = build_trade_classes(
        trades,
        splits,
        tax_year=tax_year,
        stamp_duty=stamp_duty,
    )

    summary = {
        "tax_year": int(tax_year),
        "total_gains": 0.0,
        "total_losses": 0.0,
        "total_disposals": 0,
        "total_disposal_proceeds": 0.0,
        "total_allowable_costs": 0.0,
        "total_fees": 0.0,
    }
    assets = []

    root_logger = logging.getLogger()
    previous_level = root_logger.level
    previous_handlers = root_logger.handlers[:]
    log_stream = io.StringIO()
    log_handler = logging.StreamHandler(log_stream)
    log_handler.setLevel(logging.INFO)
    root_logger.handlers = [log_handler]
    root_logger.setLevel(logging.INFO)

    try:
        for symbol, trade_class in trade_classes.items():
            if options_only and not trade_class.is_option():
                continue
            if shares_only and trade_class.is_option():
                continue

            initial_report = str(trade_class)
            log_stream.seek(0)
            log_stream.truncate(0)
            stdout_stream = io.StringIO()

            with contextlib.redirect_stdout(stdout_stream):
                trade_class.process_class()

            match_log = log_stream.getvalue() + stdout_stream.getvalue()
            final_report = str(trade_class)

            summary["total_gains"] += float(trade_class.gains)
            summary["total_losses"] += float(trade_class.losses)
            summary["total_disposals"] += int(trade_class.disposals)
            summary["total_disposal_proceeds"] += float(trade_class.disposal_proceeds)
            summary["total_allowable_costs"] += float(trade_class.allowable_costs)
            summary["total_fees"] += float(trade_class.fees)

            assets.append(_asset_result(
                symbol,
                trade_class,
                initial_report,
                final_report,
                match_log,
            ))
    finally:
        root_logger.handlers = previous_handlers
        root_logger.setLevel(previous_level)

    for key in [
        "total_gains",
        "total_losses",
        "total_disposal_proceeds",
        "total_allowable_costs",
        "total_fees",
    ]:
        summary[key] = _round_money(summary[key])

    return {
        "summary": summary,
        "assets": assets,
    }


def calculate_cgt_json(payload_json):
    payload = json.loads(payload_json)
    result = calculate_cgt(
        payload["csv_texts"],
        payload["fx_csv_texts"],
        int(payload["tax_year"]),
        bool(payload.get("options_only", False)),
        bool(payload.get("shares_only", False)),
        float(payload.get("stamp_duty", 0)),
    )
    return json.dumps(result)
