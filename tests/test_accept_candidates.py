"""Rules 8 to 11 and 13: which proposal is accepted, and the reason for each other one."""

import pytest

from prompt_optimization.accept_candidates import (
    DevScore,
    ReasonCode,
    WhyNoMetric,
    accept_candidates,
    winner_of,
)
from prompt_optimization.run_settings import AcceptanceRule

LONGEST = 100


def scored(prompt_id: str, metric: float, chars: int = 50) -> DevScore:
    return DevScore(prompt_id, chars, metric, None)


def without_metric(prompt_id: str, why: WhyNoMetric, chars: int = 50) -> DevScore:
    return DevScore(prompt_id, chars, None, why)


def outcome(
    hand_written: DevScore, *proposals: DevScore, min_gain: float = 0.0
) -> tuple[str, list[ReasonCode]]:
    """The winner, and the reason of each proposal."""
    decisions = accept_candidates(
        hand_written, proposals, AcceptanceRule(min_gain), LONGEST
    )
    assert [d.prompt_id for d in decisions] == [
        "hand",
        *(proposal.prompt_id for proposal in proposals),
    ]
    assert decisions[0].reason == "hand_written"
    return winner_of(decisions), [decision.reason for decision in decisions[1:]]


def test_the_highest_dev_metric_wins_if_its_gain_is_enough() -> None:
    proposals = scored("a", 0.65), scored("b", 0.9), scored("c", 0.8)

    assert outcome(scored("hand", 0.6), *proposals, min_gain=0.1) == (
        "b",
        ["gain_below_minimum", "accepted", "below_winner"],
    )


@pytest.mark.parametrize(
    ("hand_written", "proposal", "min_gain"),
    [
        (0.6, 0.7, 0.1),
        (0.0, 1 / 3, 1 / 3),
        (1 / 6, 1 / 3, 1 / 6),
        (-100000.7, -100000.6, 0.1),
        (-100000.2, -0.2, 100000.0),
    ],
)
def test_a_gain_of_exactly_the_minimum_is_enough(
    hand_written: float, proposal: float, min_gain: float
) -> None:
    # In floats, some of these gains fall just below the minimum.
    assert outcome(
        scored("hand", hand_written), scored("a", proposal), min_gain=min_gain
    ) == ("a", ["accepted"])


@pytest.mark.parametrize(
    ("hand_written", "proposal", "min_gain"),
    [(0.6, 0.6999999999, 0.1), (-2000000000008.0, -2000000000000.0, 9.0)],
)
def test_a_gain_just_below_the_minimum_is_not_enough(
    hand_written: float, proposal: float, min_gain: float
) -> None:
    assert outcome(
        scored("hand", hand_written), scored("a", proposal), min_gain=min_gain
    ) == ("hand", ["gain_below_minimum"])


@pytest.mark.parametrize("metric", [0.3, 0.1 + 0.2, 0.2])
def test_no_gain_keeps_the_hand_written_prompt_also_when_the_minimum_is_zero(
    metric: float,
) -> None:
    assert outcome(scored("hand", 0.3), scored("a", metric)) == (
        "hand",
        ["gain_below_minimum"],
    )


def test_of_two_equal_proposals_the_earlier_wins() -> None:
    proposals = scored("a", 0.7), scored("b", 0.9), scored("c", 0.9)

    assert outcome(scored("hand", 0.6), *proposals) == (
        "b",
        ["below_winner", "accepted", "below_winner"],
    )


def test_of_two_close_proposals_the_higher_wins() -> None:
    proposals = scored("a", 0.6), scored("b", 0.6000000000004)

    assert outcome(scored("hand", 0.5), *proposals, min_gain=0.05) == (
        "b",
        ["below_winner", "accepted"],
    )


def test_a_proposal_past_the_longest_length_is_not_accepted_whatever_its_metric() -> None:
    proposals = (
        scored("a", 1.0, chars=LONGEST + 1),
        without_metric("b", "search_dropped", chars=LONGEST + 1),
        scored("c", 0.8, chars=LONGEST),
    )

    assert outcome(scored("hand", 0.6), *proposals) == (
        "c",
        ["too_long", "too_long", "accepted"],
    )


def test_a_proposal_with_no_dev_metric_is_not_accepted() -> None:
    proposals = (
        without_metric("a", "search_dropped"),
        without_metric("b", "not_measured"),
    )

    assert outcome(scored("hand", -4.0), *proposals) == (
        "hand",
        ["search_dropped", "not_measured"],
    )


def test_nothing_is_accepted_when_the_hand_written_prompt_has_no_dev_metric() -> None:
    hand_written = without_metric("hand", "not_measured")

    proposals = scored("a", 1.0), without_metric("b", "search_dropped")
    assert outcome(hand_written, *proposals) == (
        "hand",
        ["no_baseline", "search_dropped"],
    )


def test_each_decision_holds_its_gain_over_the_hand_written_prompt() -> None:
    hand_written, better, worse = scored("hand", -2.0), scored("a", -0.5), scored("b", -3)

    kept, *others = accept_candidates(
        hand_written, [better, worse], AcceptanceRule(0.0), LONGEST
    )

    assert (kept.kept, kept.compared_with, kept.gain) == (False, None, None)
    assert [(d.compared_with, d.gain) for d in others] == [("hand", 1.5), ("hand", -1.0)]
