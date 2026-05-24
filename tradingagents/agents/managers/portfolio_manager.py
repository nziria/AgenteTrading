"""Portfolio Manager: synthesises the risk-analyst debate into the final decision.

Uses LangChain's ``with_structured_output`` so the LLM produces a typed
``PortfolioDecision`` directly, in a single call.  The result is rendered
back to markdown for storage in ``final_trade_decision`` so memory log,
CLI display, and saved reports continue to consume the same shape they do
today.  When a provider does not expose structured output, the agent falls
back gracefully to free-text generation.
"""

from __future__ import annotations

from tradingagents.agents.schemas import PortfolioDecision, render_pm_decision
from tradingagents.agents.utils.agent_utils import (
    build_instrument_context,
    get_language_instruction,
    get_mt5_context,
)
from tradingagents.agents.utils.structured import (
    bind_structured,
    invoke_structured_or_freetext,
)


def create_portfolio_manager(llm):
    structured_llm = bind_structured(llm, PortfolioDecision, "Portfolio Manager")

    def portfolio_manager_node(state) -> dict:
        instrument_context = build_instrument_context(state["company_of_interest"])
        mt5_info = get_mt5_context(state["company_of_interest"], state["trade_date"])

        history = state["risk_debate_state"]["history"]
        risk_debate_state = state["risk_debate_state"]
        research_plan = state["investment_plan"]
        trader_plan = state["trader_investment_plan"]

        past_context = state.get("past_context", "")
        lessons_line = (
            f"- Lessons from prior decisions and outcomes:\n{past_context}\n"
            if past_context
            else ""
        )

        prompt = f"""As the Portfolio Manager, synthesize the risk analysts' debate and deliver the final trading decision.

{instrument_context}

---

**Rating Scale** (use exactly one):
- **Buy**: Strong conviction to enter or add to position
- **Overweight**: Favorable outlook, gradually increase exposure
- **Hold**: Maintain current position, no action needed
- **Underweight**: Reduce exposure, take partial profits
- **Sell**: Exit position or avoid entry

**Context:**
- Research Manager's investment plan: **{research_plan}**
- Trader's transaction proposal: **{trader_plan}**
{lessons_line}
{mt5_info}
**Risk Analysts Debate History:**
{history}

---

CRITICAL RISK & SCALPING REQUIREMENT:
If your final rating is Buy, Overweight, Sell, or Underweight, you MUST calculate and provide specific, realistic numerical values for 'stop_loss', 'take_profit', and 'lot_size' based on the ATR, support/resistance lines, and price levels provided in the MetaTrader 5 context.
- SCALPING STYLE ('fare la formichina'): You MUST play extremely safe, acting like a tiny ant collecting micro-profits. Your take_profit and stop_loss must target quick scalps (e.g. 0.5x to 1.0x of the daily ATR, or close support/resistance breakout boundaries) to secure quick wins and avoid long-term swing exposure.
- LOT SIZE & RISK GUIDANCE:
  1. Standard trades should use a conservative lot_size between 0.01 and 0.05 lotti.
  2. You can scale up and risk larger lot sizes (up to 0.10 lotti max) ONLY if you have exceptionally high conviction ('veramente il momento giusto') AND the Take Profit is set extremely close for a fast scalp to secure quick wins (TP distance from reference/price_target price must be within 2.5%). High lot sizes with wide TP/SL are strictly prohibited and will be rejected.
  3. GOLD/XAUUSD SPECIFIC EXTREME SAFETY DIRECTIVE: Gold is highly volatile and unpredictable. You must NEVER trade XAUUSD aggressively. For XAUUSD, ALWAYS use extremely tiny lot sizes (strictly between 0.01 and 0.03, absolute maximum 0.05 lotti) and very tight, fast take-profit targets. Dynamic scaling up to 0.10 lotti is STRICTLY reserved for high-conviction fast scalp setups on BTC-USD and is NEVER allowed for XAUUSD.
- STRICT EXPOSURE & OPEN POSITIONS DIRECTIVE:
  Always inspect active open positions on this symbol in the MetaTrader 5 context. If there are already active open positions, you must be extremely conservative. Prefer a rating of 'Hold' to keep existing trades as they are, rather than opening new ones, unless the market setup is exceptionally promising and has very strong technical support. Avoid piling up multiple positions on the same asset to protect the account from overexposure.
Do NOT leave 'stop_loss', 'take_profit', or 'lot_size' as null or None. Doing so is extremely dangerous and strictly prohibited. If the Trader proposed Hold or did not specify stops, you MUST compute them yourself using the MT5 candlestick breakdown and ATR data. Only Hold decisions should have null/None.

Be decisive and ground every conclusion in specific evidence from the analysts.{get_language_instruction()}"""

        final_trade_decision = invoke_structured_or_freetext(
            structured_llm,
            llm,
            prompt,
            render_pm_decision,
            "Portfolio Manager",
        )

        new_risk_debate_state = {
            "judge_decision": final_trade_decision,
            "history": risk_debate_state["history"],
            "aggressive_history": risk_debate_state["aggressive_history"],
            "conservative_history": risk_debate_state["conservative_history"],
            "neutral_history": risk_debate_state["neutral_history"],
            "latest_speaker": "Judge",
            "current_aggressive_response": risk_debate_state["current_aggressive_response"],
            "current_conservative_response": risk_debate_state["current_conservative_response"],
            "current_neutral_response": risk_debate_state["current_neutral_response"],
            "count": risk_debate_state["count"],
        }

        return {
            "risk_debate_state": new_risk_debate_state,
            "final_trade_decision": final_trade_decision,
        }

    return portfolio_manager_node
