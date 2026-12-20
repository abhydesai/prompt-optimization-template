"""The winner against the hand-written prompt on test: the difference and the verdict."""

import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

import numpy

from prompt_optimization.accept_candidates import ROUNDING
from prompt_optimization.measure_prompt import SplitMeasurement
from prompt_optimization.task_definition import (
    Example,
    ExampleResult,
    JsonValue,
    MetricDefinition,
    TaskDefinition,
)

_RESAMPLES = 10_000
_PERCENT_IN_A_TAIL = 2.5  # on each side of a 95% interval

type Verdict = Literal["improved", "worse", "inconclusive", "no_rewrite_accepted"]


@dataclass(frozen=True)
class TestComparison:
    """What the final test showed."""

    hand_written_metric: float | None  # the harness's number, over its counted examples
    winner_metric: float | None
    hand_written_completeness: float | None  # none when no test was run
    winner_completeness: float | None
    difference: float | None  # winner minus hand-written, over examples counted for both
    interval_low: float | None
    interval_high: float | None
    examples: int  # counted for both
    groups: int  # holding an example counted for both
    hand_written_not_counted: int
    winner_not_counted: int
    verdict: Verdict
    reason: str


@dataclass(frozen=True)
class _CountedForBoth:
    label: JsonValue
    hand_written_output: JsonValue
    winner_output: JsonValue


def no_test_was_run() -> TestComparison:
    """Give the comparison of a run that accepted no rewrite."""
    return TestComparison(
        hand_written_metric=None,
        winner_metric=None,
        hand_written_completeness=None,
        winner_completeness=None,
        difference=None,
        interval_low=None,
        interval_high=None,
        examples=0,
        groups=0,
        hand_written_not_counted=0,
        winner_not_counted=0,
        verdict="no_rewrite_accepted",
        reason="no rewrite passed the acceptance rule, so the test split was not used",
    )


def compare_on_test(
    hand_written: SplitMeasurement,
    winner: SplitMeasurement,
    test: Sequence[Example],
    task: TaskDefinition,
    seed: int,
) -> TestComparison:
    """Compare the two prompts over the test examples that count for both of them.

    The interval is a paired bootstrap that resamples whole groups, since the examples of
    a group are not independent.
    """
    groups, hand_written_not_counted, winner_not_counted = _counted_for_both(
        hand_written, winner, test
    )
    everything = [example for group in groups for example in group]
    difference = interval = None
    if hand_written.metric is None or winner.metric is None:
        verdict, reason = _inconclusive("a test measurement has no metric")
    elif len(groups) < 2:
        difference = _difference(everything, task.metric)
        verdict, reason = _inconclusive(
            "fewer than two groups hold an example counted for both prompts"
        )
    elif (difference := _difference(everything, task.metric)) is None:
        verdict, reason = _inconclusive(
            "the metric has no number over the examples counted for both prompts"
        )
    elif (interval := _interval(groups, task.metric, seed)) is None:
        verdict, reason = _inconclusive(
            "the metric has no number in too many of the resamples to give an interval"
        )
    else:
        verdict, reason = _verdict_of(interval)
    low, high = interval or (None, None)
    return TestComparison(
        hand_written_metric=hand_written.metric,
        winner_metric=winner.metric,
        hand_written_completeness=hand_written.completeness,
        winner_completeness=winner.completeness,
        difference=difference,
        interval_low=low,
        interval_high=high,
        examples=len(everything),
        groups=len(groups),
        hand_written_not_counted=hand_written_not_counted,
        winner_not_counted=winner_not_counted,
        verdict=verdict,
        reason=reason,
    )


def _counted_for_both(
    hand_written: SplitMeasurement, winner: SplitMeasurement, test: Sequence[Example]
) -> tuple[list[list[_CountedForBoth]], int, int]:
    """Give the examples counted for both by group, and how many each prompt lacks."""
    by_hand_written = _counted_by_id(hand_written)
    by_winner = _counted_by_id(winner)
    groups: dict[str, list[_CountedForBoth]] = {}
    for example in test:
        if example.id in by_hand_written and example.id in by_winner:
            groups.setdefault(example.group, []).append(
                _CountedForBoth(
                    example.label,
                    by_hand_written[example.id].output,
                    by_winner[example.id].output,
                )
            )
    return (
        list(groups.values()),
        len(test) - len(by_hand_written),
        len(test) - len(by_winner),
    )


def _counted_by_id(split: SplitMeasurement) -> dict[str, ExampleResult]:
    results = split.measurement.results
    return {result.example_id: result for result in results if result.score is not None}


def _difference(
    examples: Sequence[_CountedForBoth], metric: MetricDefinition
) -> float | None:
    """Give the winner's metric less the hand-written prompt's, if both have a number.

    A metric that gives NaN for a resample counts as one without a number. It does not
    raise, as it would inside a read: the test is paid for by now.
    """
    if not examples:
        return None
    of_hand_written = [(e.label, e.hand_written_output) for e in examples]
    of_winner = [(e.label, e.winner_output) for e in examples]
    if not (metric.has_number(of_hand_written) and metric.has_number(of_winner)):
        return None
    difference = metric.compute(of_winner) - metric.compute(of_hand_written)
    return difference if math.isfinite(difference) else None


def _interval(
    groups: Sequence[Sequence[_CountedForBoth]], metric: MetricDefinition, seed: int
) -> tuple[float, float] | None:
    """Give the 95% interval of the difference over resampled groups, or none."""
    generator = numpy.random.default_rng(seed)
    differences: list[float | None] = []
    for _ in range(_RESAMPLES):
        drawn = generator.integers(len(groups), size=len(groups)).tolist()
        differences.append(_difference([e for i in drawn for e in groups[i]], metric))
    return _ends_of(differences)


def _ends_of(differences: Sequence[float | None]) -> tuple[float, float] | None:
    """Give the interval's ends, a resample with no number taken as the worst case.

    A resample can lack a number, such as kappa's when it drew one label only. What it
    would have given is not known, so it counts as below every difference for the lower
    end and above every one for the upper end. Leaving it out would move both ends
    towards the middle. Once such resamples fill a tail, that end is not known and there
    is no interval.
    """
    known = [difference for difference in differences if difference is not None]
    missing = len(differences) - len(known)
    if missing >= len(differences) * _PERCENT_IN_A_TAIL / 100:
        return None
    # With fewer missing than a tail holds, both percentiles fall on known differences.
    low = numpy.percentile(known + [-math.inf] * missing, _PERCENT_IN_A_TAIL)
    high = numpy.percentile(known + [math.inf] * missing, 100 - _PERCENT_IN_A_TAIL)
    return float(low), float(high)


def _verdict_of(interval: tuple[float, float]) -> tuple[Verdict, str]:
    """Read the verdict off the interval, with the tolerance the acceptance rule has."""
    low, high = interval
    if low > ROUNDING:
        return "improved", "the whole interval of the difference is above zero"
    if high < -ROUNDING:
        return "worse", "the whole interval of the difference is below zero"
    return _inconclusive("the interval of the difference is not clear of zero")


def _inconclusive(reason: str) -> tuple[Verdict, str]:
    return "inconclusive", reason
