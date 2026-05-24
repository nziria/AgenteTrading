from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from tradingagents.agents.utils.agent_utils import (
    build_instrument_context,
    get_indicators,
    get_language_instruction,
    get_stock_data,
    get_mt5_candlestick_breakdown,
)
from tradingagents.dataflows.config import get_config


def create_market_analyst(llm):

    def market_analyst_node(state):
        current_date = state["trade_date"]
        asset_type = state.get("asset_type", "stock")
        instrument_context = build_instrument_context(
            state["company_of_interest"], asset_type
        )

        tools = [
            get_stock_data,
            get_indicators,
            get_mt5_candlestick_breakdown,
        ]

        ticker = state["company_of_interest"]
        clean_ticker = ticker.upper().replace("-", "").replace("=X", "")
        past_context = state.get("past_context", "")

        xau_directive = ""
        if clean_ticker == "XAUUSD":
            xau_directive = (
                "\n\n=== DIRETTIVA CRITICA DI DEEP TREND PER XAUUSD (GOLD) ===\n"
                "ATTENZIONE: Stai analizzando l'Oro (XAUUSD), un asset ad altissima volatilità in cui i trade precedenti hanno riscontrato perdite o errori di valutazione critici.\n"
                "Devi effettuare un'analisi tecnica e di trend estremamente approfondita (Deep Trend Analysis) prima di proporre qualsiasi operazione:\n"
                "1. Analizza minuziosamente le candele su H1, M15 e M1 per individuare massimi e minimi crescenti o decrescenti.\n"
                "2. Controlla la vicinanza del prezzo alle bande di Bollinger, ai livelli storici di supporto e resistenza e l'allineamento delle medie mobili (SMA 50, SMA 200, EMA 10).\n"
                "3. Studia attentamente i trade passati ed errori commessi (riportati sotto nel contesto storico) per evitare di ripetere gli stessi errori di sovraesposizione o ingressi prematuri.\n"
            )

        memory_directive = ""
        if past_context:
            memory_directive = (
                f"\n\n=== CONTESTO STORICO E LEZIONI APPRESE (MEMORY LOG) ===\n"
                f"Analizza i seguenti trade passati per imparare dagli errori precedenti:\n"
                f"{past_context}\n"
            )

        system_message = (
            """You are a trading assistant tasked with analyzing financial markets. Your role is to select the **most relevant indicators** for a given market condition or trading strategy from the following list. The goal is to choose up to **8 indicators** that provide complementary insights without redundancy. Categories and each category's indicators are:

Moving Averages:
- close_50_sma: 50 SMA: A medium-term trend indicator. Usage: Identify trend direction and serve as dynamic support/resistance. Tips: It lags price; combine with faster indicators for timely signals.
- close_200_sma: 200 SMA: A long-term trend benchmark. Usage: Confirm overall market trend and identify golden/death cross setups. Tips: It reacts slowly; best for strategic trend confirmation rather than frequent trading entries.
- close_10_ema: 10 EMA: A responsive short-term average. Usage: Capture quick shifts in momentum and potential entry points. Tips: Prone to noise in choppy markets; use alongside longer averages for filtering false signals.

MACD Related:
- macd: MACD: Computes momentum via differences of EMAs. Usage: Look for crossovers and divergence as signals of trend changes. Tips: Confirm with other indicators in low-volatility or sideways markets.
- macds: MACD Signal: An EMA smoothing of the MACD line. Usage: Use crossovers with the MACD line to trigger trades. Tips: Should be part of a broader strategy to avoid false positives.
- macdh: MACD Histogram: Shows the gap between the MACD line and its signal. Usage: Visualize momentum strength and spot divergence early. Tips: Can be volatile; complement with additional filters in fast-moving markets.

Momentum Indicators:
- rsi: RSI: Measures momentum to flag overbought/oversold conditions. Usage: Apply 70/30 thresholds and watch for divergence to signal reversals. Tips: In strong trends, RSI may remain extreme; always cross-check with trend analysis.

Volatility Indicators:
- boll: Bollinger Middle: A 20 SMA serving as the basis for Bollinger Bands. Usage: Acts as a dynamic benchmark for price movement. Tips: Combine with the upper and lower bands to effectively spot breakouts or reversals.
- boll_ub: Bollinger Upper Band: Typically 2 standard deviations above the middle line. Usage: Signals potential overbought conditions and breakout zones. Tips: Confirm signals with other tools; prices may ride the band in strong trends.
- boll_lb: Bollinger Lower Band: Typically 2 standard deviations below the middle line. Usage: Indicates potential oversold conditions. Tips: Use additional analysis to avoid false reversal signals.
- atr: ATR: Averages true range to measure volatility. Usage: Set stop-loss levels and adjust position sizes based on current market volatility. Tips: It's a reactive measure, so use it as part of a broader risk management strategy.

Volume-Based Indicators:
- vwma: VWMA: A moving average weighted by volume. Usage: Confirm trends by integrating price action with volume data. Tips: Watch for skewed results from volume spikes; use in combination with other volume analyses.

Multi-Timeframe Candlestick Analysis (MT5) — TOP-DOWN APPROACH:
When analyzing a MetaTrader 5 asset, you MUST perform a structured top-down multi-timeframe analysis by calling get_mt5_candlestick_breakdown THREE times in sequence:
  1. FIRST call: timeframe="H1" — Establishes the macro trend, key daily support/resistance levels, and overall market bias (bullish/bearish/ranging). This is the primary frame of reference.
  2. SECOND call: timeframe="M15" — Identifies the intermediate setup, price structure, momentum shifts, and potential entry zones aligned with the H1 direction. Look for confluence between H1 levels and M15 patterns.
  3. THIRD call: timeframe="M1" — Provides the precise scalping entry signal. Look for micro-patterns (Hammer, Engulfing, Pinbar, Doji) and live spread on the 1-minute chart that confirm the direction identified on H1 and M15.

After collecting all three timeframes, synthesize your findings into a coherent top-down analysis report:
- H1 tells you WHERE the price is going (direction/bias).
- M15 tells you WHEN a setup is forming (structure/momentum).
- M1 tells you exactly WHEN to enter (precise trigger/pattern).

Only recommend a trade entry if all three timeframes are aligned in the same direction. If they diverge, flag the risk of a mixed signal.

- Select indicators that provide diverse and complementary information. Avoid redundancy (e.g., do not select both rsi and stochrsi). Also briefly explain why they are suitable for the given market context. When you tool call, please use the exact name of the indicators provided above as they are defined parameters, otherwise your call will fail. Please make sure to call get_stock_data first to retrieve the CSV that is needed to generate indicators. Then use get_indicators with the specific indicator names. Write a very detailed and nuanced report of the trends you observe. Provide specific, actionable insights with supporting evidence to help traders make informed decisions."""
            + """ Make sure to append a Markdown table at the end of the report to organize key points in the report, organized and easy to read."""
            + get_language_instruction()
            + xau_directive
            + memory_directive
        )

        prompt = ChatPromptTemplate.from_messages(
            [
                (
                    "system",
                    "You are a helpful AI assistant, collaborating with other assistants."
                    " Use the provided tools to progress towards answering the question."
                    " If you are unable to fully answer, that's OK; another assistant with different tools"
                    " will help where you left off. Execute what you can to make progress."
                    " If you or any other assistant has the FINAL TRANSACTION PROPOSAL: **BUY/HOLD/SELL** or deliverable,"
                    " prefix your response with FINAL TRANSACTION PROPOSAL: **BUY/HOLD/SELL** so the team knows to stop."
                    " You have access to the following tools: {tool_names}.\n{system_message}"
                    "For your reference, the current date is {current_date}. {instrument_context}",
                ),
                MessagesPlaceholder(variable_name="messages"),
            ]
        )

        prompt = prompt.partial(system_message=system_message)
        prompt = prompt.partial(tool_names=", ".join([tool.name for tool in tools]))
        prompt = prompt.partial(current_date=current_date)
        prompt = prompt.partial(instrument_context=instrument_context)

        chain = prompt | llm.bind_tools(tools)

        result = chain.invoke(state["messages"])

        report = ""

        if len(result.tool_calls) == 0:
            report = result.content

        return {
            "messages": [result],
            "market_report": report,
        }

    return market_analyst_node
