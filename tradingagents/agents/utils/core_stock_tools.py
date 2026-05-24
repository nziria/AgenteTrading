from langchain_core.tools import tool
from typing import Annotated
from tradingagents.dataflows.interface import route_to_vendor


@tool
def get_stock_data(
    symbol: Annotated[str, "ticker symbol of the company"],
    start_date: Annotated[str, "Start date in yyyy-mm-dd format"],
    end_date: Annotated[str, "End date in yyyy-mm-dd format"],
) -> str:
    """
    Retrieve stock price data (OHLCV) for a given ticker symbol.
    Uses the configured core_stock_apis vendor.
    Args:
        symbol (str): Ticker symbol of the company, e.g. AAPL, TSM
        start_date (str): Start date in yyyy-mm-dd format
        end_date (str): End date in yyyy-mm-dd format
    Returns:
        str: A formatted dataframe containing the stock price data for the specified ticker symbol in the specified date range.
    """
    return route_to_vendor("get_stock_data", symbol, start_date, end_date)


@tool
def get_mt5_candlestick_breakdown(
    symbol: Annotated[str, "The ticker symbol of the asset, e.g. XAUUSD"],
    timeframe: Annotated[str, "The timeframe to analyze, e.g. H1, H4, D1"] = "H1",
    curr_date: Annotated[str, "Current analysis date in YYYY-MM-DD format (leave empty for today)"] = None,
) -> str:
    """
    Perform a granular candlestick pattern, price action, local support/resistance zones, 
    and spread analysis directly from MetaTrader 5 (MT5) data.
    """
    from tradingagents.dataflows.mt5_data import get_mt5_candlestick_breakdown as fetch_breakdown
    return fetch_breakdown(symbol, timeframe, curr_date)


@tool
def get_mt5_account_info() -> str:
    """
    Retrieve real-time financial metrics of your MetaTrader 5 (MT5) trading account, 
    such as Balance, Equity, Used Margin, Free Margin, and Leverage.
    """
    from tradingagents.dataflows.mt5_data import get_mt5_account_info as fetch_account
    return fetch_account()


@tool
def get_mt5_open_positions(
    symbol: Annotated[str, "The ticker symbol to inspect for open trades, e.g. XAUUSD"],
) -> str:
    """
    Inspect the MetaTrader 5 (MT5) active open positions for a given symbol.
    Provides ticket numbers, open price, lot size, current profit, and SL/TP settings.
    """
    from tradingagents.dataflows.mt5_data import get_mt5_open_positions as fetch_positions
    return fetch_positions(symbol)

