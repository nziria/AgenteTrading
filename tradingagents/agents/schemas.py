"""Pydantic schemas used by agents that produce structured output.

The framework's primary artifact is still prose: each agent's natural-language
reasoning is what users read in the saved markdown reports and what the
downstream agents read as context.  Structured output is layered onto the
three decision-making agents (Research Manager, Trader, Portfolio Manager)
so that:

- Their outputs follow consistent section headers across runs and providers
- Each provider's native structured-output mode is used (json_schema for
  OpenAI/xAI, response_schema for Gemini, tool-use for Anthropic)
- Schema field descriptions become the model's output instructions, freeing
  the prompt body to focus on context and the rating-scale guidance
- A render helper turns the parsed Pydantic instance back into the same
  markdown shape the rest of the system already consumes, so display,
  memory log, and saved reports keep working unchanged
"""

from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field, model_validator


# ---------------------------------------------------------------------------
# Shared rating types
# ---------------------------------------------------------------------------


class PortfolioRating(str, Enum):
    """5-tier rating used by the Research Manager and Portfolio Manager."""

    BUY = "Buy"
    OVERWEIGHT = "Overweight"
    HOLD = "Hold"
    UNDERWEIGHT = "Underweight"
    SELL = "Sell"


class TraderAction(str, Enum):
    """3-tier transaction direction used by the Trader.

    The Trader's job is to translate the Research Manager's investment plan
    into a concrete transaction proposal: should the desk execute a Buy, a
    Sell, or sit on Hold this round.  Position sizing and the nuanced
    Overweight / Underweight calls happen later at the Portfolio Manager.
    """

    BUY = "Buy"
    HOLD = "Hold"
    SELL = "Sell"


# ---------------------------------------------------------------------------
# Research Manager
# ---------------------------------------------------------------------------


class ResearchPlan(BaseModel):
    """Structured investment plan produced by the Research Manager.

    Hand-off to the Trader: the recommendation pins the directional view,
    the rationale captures which side of the bull/bear debate carried the
    argument, and the strategic actions translate that into concrete
    instructions the trader can execute against.
    """

    recommendation: PortfolioRating = Field(
        description=(
            "The investment recommendation. Exactly one of Buy / Overweight / "
            "Hold / Underweight / Sell. Reserve Hold for situations where the "
            "evidence on both sides is genuinely balanced; otherwise commit to "
            "the side with the stronger arguments."
        ),
    )
    rationale: str = Field(
        description=(
            "Conversational summary of the key points from both sides of the "
            "debate, ending with which arguments led to the recommendation. "
            "Speak naturally, as if to a teammate."
        ),
    )
    strategic_actions: str = Field(
        description=(
            "Concrete steps for the trader to implement the recommendation, "
            "including position sizing guidance consistent with the rating."
        ),
    )


def render_research_plan(plan: ResearchPlan) -> str:
    """Render a ResearchPlan to markdown for storage and the trader's prompt context."""
    return "\n".join([
        f"**Recommendation**: {plan.recommendation.value}",
        "",
        f"**Rationale**: {plan.rationale}",
        "",
        f"**Strategic Actions**: {plan.strategic_actions}",
    ])


# ---------------------------------------------------------------------------
# Trader
# ---------------------------------------------------------------------------


class TraderProposal(BaseModel):
    """Structured transaction proposal produced by the Trader.

    The trader reads the Research Manager's investment plan and the analyst
    reports, then turns them into a concrete transaction: what action to
    take, the reasoning that justifies it, and the practical levels for
    entry, stop-loss, and sizing.
    """

    action: TraderAction = Field(
        description="The transaction direction. Exactly one of Buy / Hold / Sell.",
    )
    reasoning: str = Field(
        description=(
            "The case for this action, anchored in the analysts' reports and "
            "the research plan. Two to four sentences."
        ),
    )
    entry_price: Optional[float] = Field(
        default=None,
        description="Optional entry price target in the instrument's quote currency.",
    )
    stop_loss: Optional[float] = Field(
        default=None,
        description="Crucial Stop Loss level. MUST be calculated dynamically by the agent if action is BUY or SELL (do not leave as None). Use a tight scalp-like stop based on close local extremes or 0.5x to 1x ATR to minimize potential losses.",
    )
    take_profit: Optional[float] = Field(
        default=None,
        description="Crucial Take Profit level. MUST be calculated dynamically by the agent if action is BUY or SELL (do not leave as None). Aim for a conservative, tight scalping target ('fare la formichina' style, e.g. 0.5x to 1x ATR or tight support/resistance boundaries) to secure quick wins.",
    )
    lot_size: Optional[float] = Field(
        default=None,
        description="Crucial Lot Size to execute on MetaTrader 5 (between 0.01 and 0.60 max). Standard trades should use conservative sizes (0.01 - 0.05 lotti). However, you can scale up and risk larger lot sizes (up to 0.60 lotti max) ONLY if you have exceptionally high conviction ('veramente il momento giusto') AND the Take Profit is set very close for a fast scalp to secure quick wins.",
    )
    position_sizing: Optional[str] = Field(
        default=None,
        description="Optional sizing guidance, e.g. '5% of portfolio'.",
    )

    @model_validator(mode="after")
    def validate_stops(self) -> TraderProposal:
        if self.action in (TraderAction.BUY, TraderAction.SELL):
            if self.stop_loss is None or self.stop_loss <= 0:
                raise ValueError("Stop loss must be provided and greater than zero for BUY or SELL actions.")
            if self.take_profit is None or self.take_profit <= 0:
                raise ValueError("Take profit must be provided and greater than zero for BUY or SELL actions.")
            if self.lot_size is None or self.lot_size <= 0:
                raise ValueError("Lot size must be provided and greater than zero for BUY or SELL actions.")
            if self.lot_size < 0.01 or self.lot_size > 0.60:
                raise ValueError(f"Lot size must be between 0.01 and 0.60 inclusive. Got: {self.lot_size}")
            
            # If lot size is large (> 0.05), enforce a close Take Profit for a fast scalp (within 2.5% of reference price)
            if self.lot_size > 0.05:
                ref_price = self.entry_price or self.stop_loss
                if ref_price:
                    tp_dist_pct = abs(self.take_profit - ref_price) / ref_price
                    if tp_dist_pct > 0.025:
                        raise ValueError(
                            f"For high lot size {self.lot_size}, the Take Profit must be very close for a fast scalp "
                            f"(TP distance from reference price must be within 2.5%, got {tp_dist_pct*100:.2f}%)."
                        )
        return self


def render_trader_proposal(proposal: TraderProposal) -> str:
    """Render a TraderProposal to markdown.

    The trailing ``FINAL TRANSACTION PROPOSAL: **BUY/HOLD/SELL**`` line is
    preserved for backward compatibility with the analyst stop-signal text
    and any external code that greps for it.
    """
    parts = [
        f"**Action**: {proposal.action.value}",
        "",
        f"**Reasoning**: {proposal.reasoning}",
    ]
    if proposal.entry_price is not None:
        parts.extend(["", f"**Entry Price**: {proposal.entry_price}"])
    if proposal.stop_loss is not None:
        parts.extend(["", f"**Stop Loss**: {proposal.stop_loss}"])
    if proposal.take_profit is not None:
        parts.extend(["", f"**Take Profit**: {proposal.take_profit}"])
    if proposal.lot_size is not None:
        parts.extend(["", f"**Lot Size**: {proposal.lot_size}"])
    if proposal.position_sizing:
        parts.extend(["", f"**Position Sizing**: {proposal.position_sizing}"])
    parts.extend([
        "",
        f"FINAL TRANSACTION PROPOSAL: **{proposal.action.value.upper()}**",
    ])
    return "\n".join(parts)


# ---------------------------------------------------------------------------
# Portfolio Manager
# ---------------------------------------------------------------------------


class PortfolioDecision(BaseModel):
    """Structured output produced by the Portfolio Manager.

    The model fills every field as part of its primary LLM call; no separate
    extraction pass is required. Field descriptions double as the model's
    output instructions, so the prompt body only needs to convey context and
    the rating-scale guidance.
    """

    rating: PortfolioRating = Field(
        description=(
            "The final position rating. Exactly one of Buy / Overweight / Hold / "
            "Underweight / Sell, picked based on the analysts' debate."
        ),
    )
    executive_summary: str = Field(
        description=(
            "A concise action plan covering entry strategy, position sizing, "
            "key risk levels, and time horizon. Two to four sentences."
        ),
    )
    investment_thesis: str = Field(
        description=(
            "Detailed reasoning anchored in specific evidence from the analysts' "
            "debate. If prior lessons are referenced in the prompt context, "
            "incorporate them; otherwise rely solely on the current analysis."
        ),
    )
    price_target: Optional[float] = Field(
        default=None,
        description="Optional target price in the instrument's quote currency.",
    )
    stop_loss: Optional[float] = Field(
        default=None,
        description="Crucial final Stop Loss level to execute on MetaTrader 5. MUST be calculated dynamically by the agent if the rating is BUY, OVERWEIGHT, SELL, or UNDERWEIGHT (do not leave as None). Use a tight scalp-like stop based on close local extremes or 0.5x to 1x ATR to minimize potential losses.",
    )
    take_profit: Optional[float] = Field(
        default=None,
        description="Crucial final Take Profit level to execute on MetaTrader 5. MUST be calculated dynamically by the agent if the rating is BUY, OVERWEIGHT, SELL, or UNDERWEIGHT (do not leave as None). Aim for a conservative, tight scalping target ('fare la formichina' style, e.g. 0.5x to 1x ATR or tight support/resistance boundaries) to secure quick wins.",
    )
    lot_size: Optional[float] = Field(
        default=None,
        description="Crucial final Lot Size to execute on MetaTrader 5 (between 0.01 and 0.60 max). Standard trades should use conservative sizes (0.01 - 0.05 lotti). However, you can scale up and risk larger lot sizes (up to 0.60 lotti max) ONLY if you have exceptionally high conviction ('veramente il momento giusto') AND the Take Profit is set very close for a fast scalp to secure quick wins.",
    )
    time_horizon: Optional[str] = Field(
        default=None,
        description="Optional recommended holding period, e.g. '3-6 months'.",
    )

    @model_validator(mode="after")
    def validate_stops(self) -> PortfolioDecision:
        # Only BUY and OVERWEIGHT open *new* positions and require SL/TP/lot_size.
        # SELL and UNDERWEIGHT are "reduce / close existing" signals; the scheduler's
        # profit-taking logic handles closures programmatically, so we do NOT force
        # the LLM to fabricate SL/TP levels for those ratings (it causes validation
        # loops and useless fallback-to-freetext retries).
        if self.rating in (PortfolioRating.BUY, PortfolioRating.OVERWEIGHT):
            if self.stop_loss is None or self.stop_loss <= 0:
                raise ValueError("Stop loss must be provided and greater than zero for BUY or OVERWEIGHT positions.")
            if self.take_profit is None or self.take_profit <= 0:
                raise ValueError("Take profit must be provided and greater than zero for BUY or OVERWEIGHT positions.")
            if self.lot_size is None or self.lot_size <= 0:
                raise ValueError("Lot size must be provided and greater than zero for BUY or OVERWEIGHT positions.")
            if self.lot_size < 0.01 or self.lot_size > 0.60:
                raise ValueError(f"Lot size must be between 0.01 and 0.60 inclusive. Got: {self.lot_size}")

            # If lot size is large (> 0.05), enforce a close Take Profit for a fast scalp (within 2.5% of reference price)
            if self.lot_size > 0.05:
                ref_price = self.price_target or self.stop_loss
                if ref_price:
                    tp_dist_pct = abs(self.take_profit - ref_price) / ref_price
                    if tp_dist_pct > 0.025:
                        raise ValueError(
                            f"For high lot size {self.lot_size}, the Take Profit must be very close for a fast scalp "
                            f"(TP distance from reference price must be within 2.5%, got {tp_dist_pct*100:.2f}%)."
                        )
        return self


def render_pm_decision(decision: PortfolioDecision) -> str:
    """Render a PortfolioDecision back to the markdown shape the rest of the system expects.

    Memory log, CLI display, and saved report files all read this markdown,
    so the rendered output preserves the exact section headers (``**Rating**``,
    ``**Executive Summary**``, ``**Investment Thesis**``) that downstream
    parsers and the report writers already handle.
    """
    parts = [
        f"**Rating**: {decision.rating.value}",
        "",
        f"**Executive Summary**: {decision.executive_summary}",
        "",
        f"**Investment Thesis**: {decision.investment_thesis}",
    ]
    if decision.price_target is not None:
        parts.extend(["", f"**Price Target**: {decision.price_target}"])
    if decision.stop_loss is not None:
        parts.extend(["", f"**Stop Loss**: {decision.stop_loss}"])
    if decision.take_profit is not None:
        parts.extend(["", f"**Take Profit**: {decision.take_profit}"])
    if decision.lot_size is not None:
        parts.extend(["", f"**Lot Size**: {decision.lot_size}"])
    if decision.time_horizon:
        parts.extend(["", f"**Time Horizon**: {decision.time_horizon}"])
    return "\n".join(parts)
