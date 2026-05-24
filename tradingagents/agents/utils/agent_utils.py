from langchain_core.messages import HumanMessage, RemoveMessage

# Import tools from separate utility files
from tradingagents.agents.utils.core_stock_tools import (
    get_stock_data,
    get_mt5_candlestick_breakdown,
    get_mt5_account_info,
    get_mt5_open_positions,
)
from tradingagents.agents.utils.technical_indicators_tools import (
    get_indicators
)
from tradingagents.agents.utils.fundamental_data_tools import (
    get_fundamentals,
    get_balance_sheet,
    get_cashflow,
    get_income_statement
)
from tradingagents.agents.utils.news_data_tools import (
    get_news,
    get_insider_transactions,
    get_global_news
)


def get_language_instruction() -> str:
    """Return a prompt instruction for the configured output language.

    Returns empty string when English (default), so no extra tokens are used.
    Applied to every agent whose output reaches the saved report —
    analysts, researchers, debaters, research manager, trader, and
    portfolio manager — so a non-English run produces a fully localized
    report rather than a mix of languages.
    """
    from tradingagents.dataflows.config import get_config
    lang = get_config().get("output_language", "English")
    if lang.strip().lower() == "english":
        return ""
    return f" Write your entire response in {lang}."


# Symbols that are NOT stocks and have no company fundamentals
_FOREX_SYMBOLS = {"EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "USDCAD", "USDCHF", "NZDUSD",
                  "EURGBP", "EURJPY", "GBPJPY"}
_COMMODITY_SYMBOLS = {"XAUUSD", "XAGUSD", "XTIUSD", "XBRUSD", "USOIL", "UKOIL", "GOLD",
                      "SILVER", "NATGAS"}
_CRYPTO_SUFFIXES = ("-USD", "-USDT", "-BTC")


def _detect_asset_type(ticker: str) -> str:
    """Auto-detect asset type from ticker symbol."""
    t = ticker.upper().replace("-", "").replace("=X", "")
    if t in _FOREX_SYMBOLS:
        return "forex"
    if t in _COMMODITY_SYMBOLS:
        return "commodity"
    if any(ticker.upper().endswith(s) for s in _CRYPTO_SUFFIXES):
        return "crypto"
    return "stock"


def build_instrument_context(ticker: str, asset_type: str = None) -> str:
    """Describe the exact instrument so agents preserve exchange-qualified tickers."""
    # Auto-detect asset type if not explicitly specified
    if asset_type is None:
        asset_type = _detect_asset_type(ticker)

    if asset_type == "forex":
        instrument_label = "forex currency pair"
        extra_hint = (
            " IMPORTANT: This is a Forex currency pair, NOT a company. "
            "It has NO company fundamentals, balance sheets, income statements, cashflows, or insider transactions. "
            "Do NOT call get_fundamentals, get_balance_sheet, get_cashflow, or get_income_statement — "
            "these tools will return empty data. Focus exclusively on technical analysis, price action, "
            "macroeconomic data, and central bank policies."
        )
    elif asset_type == "commodity":
        instrument_label = "commodity"
        extra_hint = (
            " IMPORTANT: This is a commodity (e.g. Gold, Silver, Oil), NOT a company. "
            "It has NO company fundamentals, balance sheets, income statements, cashflows, or insider transactions. "
            "Do NOT call get_fundamentals, get_balance_sheet, get_cashflow, or get_income_statement — "
            "these tools will return empty data. Focus exclusively on technical analysis, price action, "
            "macroeconomic data, geopolitical factors, and supply/demand dynamics."
        )
    elif asset_type == "crypto":
        instrument_label = "crypto asset"
        extra_hint = (
            " IMPORTANT: This is a cryptocurrency, NOT a company. "
            "It has NO company fundamentals, balance sheets, or income statements. "
            "Do NOT call get_fundamentals, get_balance_sheet, get_cashflow, or get_income_statement. "
            "Focus on on-chain data, technical analysis, market sentiment, and macro trends."
        )
    else:
        instrument_label = "instrument"
        extra_hint = ""

    return (
        f"The {instrument_label} to analyze is `{ticker}`. "
        "Use this exact ticker in every tool call, report, and recommendation, "
        "preserving any exchange suffix (e.g. `.TO`, `.L`, `.HK`, `.T`, `-USD`)."
        + extra_hint
    )

def create_msg_delete():
    def delete_messages(state):
        """Clear messages and add placeholder for Anthropic compatibility"""
        messages = state["messages"]

        # Remove all messages
        removal_operations = [RemoveMessage(id=m.id) for m in messages]

        # Add a minimal placeholder message
        placeholder = HumanMessage(content="Continue")

        return {"messages": removal_operations + [placeholder]}

    return delete_messages


def get_mt5_context(symbol: str, curr_date: str) -> str:
    """If the active data vendor is MT5, retrieve real-time account, positions, and candlestick breakdown details.

    Returns a formatted string to inject into the agent prompts, or an empty string if MT5 is not active.
    """
    from tradingagents.dataflows.config import get_config
    config = get_config()

    # Check if any configured tool or data vendor is using MT5
    from tradingagents.dataflows.interface import get_vendor
    stock_vendor = get_vendor("core_stock_apis", "get_stock_data")
    indicators_vendor = get_vendor("technical_indicators", "get_indicators")

    if "mt5" in stock_vendor.lower() or "mt5" in indicators_vendor.lower():
        try:
            from tradingagents.dataflows.mt5_data import (
                get_mt5_account_info,
                get_mt5_open_positions,
                get_mt5_candlestick_breakdown,
            )
            account_info = get_mt5_account_info()
            open_positions = get_mt5_open_positions(symbol)
            price_action = get_mt5_candlestick_breakdown(symbol, "H1", curr_date)

            return (
                "\n\n### METATRADER 5 REAL-TIME ACCOUNT & MARKET CONTEXT:\n"
                f"{account_info}\n"
                f"{open_positions}\n"
                f"{price_action}\n"
                "-----------------------------------------\n"
            )
        except Exception as e:
            return f"\n\n[MT5 Context Error: {e}]\n"
    return ""



        
