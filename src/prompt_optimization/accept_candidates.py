"""The acceptance rule: which proposal, if any, takes the hand-written prompt's place."""

import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from prompt_optimization.run_settings import AcceptanceRule

type WhyNoMetric = Literal["search_dropped", "not_measured"]
type ReasonCode = (
    WhyNoMetric
    | Literal[
        "hand_written",
        "accepted",
        "gain_below_minimum",
        "below_winner",
        "too_long",
        "no_baseline",
    ]
)


@dataclass(frozen=True)
class DevScore:
    """What the rule knows of a prompt: its length and its dev metric, if it has one."""

    prompt_id: str
    prompt_chars: int
    metric: float | None
    why_no_metric: WhyNoMetric | None


@dataclass(frozen=True)
class Decision:
    """Whether a prompt is the winner, and the reason."""

    prompt_id: str
    kept: bool
    reason: ReasonCode
    compared_with: str | None  # the hand-written prompt's id; none for itself
    gain: float | None  # over the hand-written prompt


def accept_candidates(
    hand_written: DevScore,
    proposals: Sequence[DevScore],
    rule: AcceptanceRule,
    max_prompt_chars: int,
) -> tuple[Decision, ...]:
    """Decide on the hand-written prompt and then on each proposal, in their order.

    The winner is the proposal with the highest dev metric of those whose gain is high
    enough, the earlier of two that are equal. With none, the hand-written prompt is kept.
    """
    gains = [_gain(proposal, hand_written) for proposal in proposals]
    reasons = [
        _why_refused(proposal, hand_written.metric, rule, max_prompt_chars)
        for proposal in proposals
    ]
    # `max` gives the first of equals, which is the earlier proposal.
    winner = max(
        (i for i, reason in enumerate(reasons) if reason is None),
        key=lambda i: proposals[i].metric or 0.0,  # a proposal here has one
        default=None,
    )
    return (
        Decision(hand_written.prompt_id, winner is None, "hand_written", None, None),
        *(
            Decision(
                prompt_id=proposal.prompt_id,
                kept=i == winner,
                reason=reasons[i] or ("accepted" if i == winner else "below_winner"),
                compared_with=hand_written.prompt_id,
                gain=gains[i],
            )
            for i, proposal in enumerate(proposals)
        ),
    )


def winner_of(decisions: Sequence[Decision]) -> str:
    """Give the id of the one prompt that was kept."""
    (winner,) = (decision.prompt_id for decision in decisions if decision.kept)
    return winner


def _gain(proposal: DevScore, hand_written: DevScore) -> float | None:
    if proposal.metric is None or hand_written.metric is None:
        return None
    return proposal.metric - hand_written.metric


def _why_refused(
    proposal: DevScore,
    hand_written_metric: float | None,
    rule: AcceptanceRule,
    max_prompt_chars: int,
) -> ReasonCode | None:
    """Give the first reason that holds, or none for a proposal that may win."""
    if proposal.prompt_chars > max_prompt_chars:
        return "too_long"
    if proposal.metric is None:
        return proposal.why_no_metric or "not_measured"
    if hand_written_metric is None:
        return "no_baseline"
    if not _is_above(proposal.metric, hand_written_metric):
        return "gain_below_minimum"
    if _is_above(hand_written_metric + rule.min_gain, proposal.metric):
        return "gain_below_minimum"
    return None


def same_but_for_rounding(one: float, other: float) -> bool:
    """Say whether two metrics differ by a rounding error at most.

    In floats, 0.7 is just below 0.6 + 0.1, and kappa can give one value in two ways.
    """
    return math.isclose(one, other, rel_tol=1e-12, abs_tol=1e-12)


def _is_above(one: float, other: float) -> bool:
    return one > other and not same_but_for_rounding(one, other)
