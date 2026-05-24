"""Trader: turns the Research Manager's investment plan into a concrete transaction proposal."""

from __future__ import annotations

import functools

from langchain_core.messages import AIMessage

from tradingagents.agents.schemas import TraderProposal, render_trader_proposal
from tradingagents.agents.utils.agent_utils import (
    build_instrument_context,
    get_language_instruction,
    get_mt5_context,
)
from tradingagents.agents.utils.structured import (
    bind_structured,
    invoke_structured_or_freetext,
)


def create_trader(llm):
    structured_llm = bind_structured(llm, TraderProposal, "Trader")

    def trader_node(state, name):
        company_name = state["company_of_interest"]
        asset_type = state.get("asset_type", "stock")
        instrument_context = build_instrument_context(company_name, asset_type)
        investment_plan = state["investment_plan"]
        mt5_info = get_mt5_context(company_name, state["trade_date"])

        past_context = state.get("past_context", "")
        memory_directive = ""
        if past_context:
            memory_directive = (
                f"\n\nCRITICAL ERROR LEARNING DIRECTIVE:\n"
                f"You MUST review your past decisions and outcomes to learn from sizing or SL/TP mistakes.\n"
                f"Here are the recent trading memory logs:\n{past_context}\n"
            )

        messages = [
            {
                "role": "system",
                "content": (
                    "You are a professional trading agent analyzing market data to make transaction proposals. "
                    "Based on your analysis, provide a specific recommendation to Buy, Sell, or Hold. "
                    "Anchor your reasoning in the analysts' reports and the research plan.\n\n"
                    "CRITICAL RISK & SCALPING REQUIREMENT:\n"
                    "If your recommendation is Buy or Sell, you MUST calculate and propose specific, realistic "
                    "numerical values for 'stop_loss', 'take_profit', and 'lot_size'.\n"
                    "- SCALPING STYLE ('fare la formichina'): Propose a very conservative, tight take_profit and stop_loss "
                    "aiming for quick micro-profits (e.g. 0.5x to 1x of the daily ATR or close to local support/resistance extreme boundaries) "
                    "rather than large optimistic targets.\n"
                    "- LOT SIZE & RISK GUIDANCE:\n"
                    "  1. Standard trades should use a conservative lot_size between 0.01 and 0.05 lotti.\n"
                    "  2. You can scale up and risk larger lot sizes (up to 0.10 lotti max) ONLY if you have exceptionally high conviction ('veramente il momento giusto') "
                    "AND the Take Profit is set extremely close for a fast scalp to secure quick wins (TP distance from reference/entry price must be within 2.5%). "
                    "High lot sizes with wide TP/SL are strictly prohibited and will be rejected.\n"
                    "  3. GOLD/XAUUSD SPECIFIC EXTREME SAFETY DIRECTIVE: Gold is highly volatile and unpredictable. You must NEVER trade XAUUSD aggressively. "
                    "For XAUUSD, ALWAYS use extremely tiny lot sizes (strictly between 0.01 and 0.03, absolute maximum 0.05 lotti) and very tight, fast take-profit targets. "
                    "Dynamic scaling up to 0.10 lotti is STRICTLY reserved for high-conviction fast scalp setups on BTC-USD and is NEVER allowed for XAUUSD.\n"
                    "- STRICT EXPOSURE & OPEN POSITIONS DIRECTIVE:\n"
                    "  Always carefully inspect the MetaTrader 5 context for active open positions on this asset. "
                    "  If there are already active positions for this symbol, you must be extremely conservative. "
                    "  Prefer proposing 'Hold' rather than opening new positions, unless you have exceptionally strong technical confirmation "
                    "  and the setup is absolutely promising. Avoid overexposing the account by piling up redundant positions on the same symbol.\n"
                    "Leaving Stop Loss, Take Profit, or Lot Size as None/null for a Buy or Sell order is strictly prohibited. "
                    "Only Hold proposals should have None for stop_loss and take_profit."
                    + get_language_instruction()
                    + memory_directive
                ),
            },
            {
                "role": "user",
                "content": (
                    f"Based on a comprehensive analysis by a team of analysts, here is an investment "
                    f"plan tailored for {company_name}. {instrument_context} This plan incorporates "
                    f"insights from current technical market trends, macroeconomic indicators, and "
                    f"social media sentiment. Use this plan as a foundation for evaluating your next "
                    f"trading decision.\n\nProposed Investment Plan: {investment_plan}\n\n"
                    f"{mt5_info}"
                    f"Leverage these insights to make an informed and strategic decision."
                ),
            },
        ]

        trader_plan = invoke_structured_or_freetext(
            structured_llm,
            llm,
            messages,
            render_trader_proposal,
            "Trader",
        )

        return {
            "messages": [AIMessage(content=trader_plan)],
            "trader_investment_plan": trader_plan,
            "sender": name,
        }

    return functools.partial(trader_node, name="Trader")
