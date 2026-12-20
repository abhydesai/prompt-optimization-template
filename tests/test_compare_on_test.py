"""Rules 31 to 34: the verdict on test, and the examples and groups it rests on."""

import json
import math
from collections.abc import Sequence
from pathlib import Path

import pytest

from examples.scripted_models import ScriptedModel
from prompt_optimization.aggregate_metrics import (
    cohen_kappa,
    kappa_has_number,
    mean_score_with,
)
from prompt_optimization.compare_on_test import (
    TestComparison,
    _ends_of,
    compare_on_test,
)
from prompt_optimization.measure_prompt import PromptMeasurer, SplitMeasurement
from prompt_optimization.meter_spend import Meter
from prompt_optimization.run_settings import ModelBudget
from prompt_optimization.swap_points import ModelRequest
from prompt_optimization.task_definition import (
    Example,
    JsonValue,
    MetricDefinition,
    Pairs,
    TaskDefinition,
    Unreadable,
    feedback_from_label_and_comment,
)


def same(output: JsonValue, label: JsonValue) -> float:
    return float(output == label)


ACCURACY = MetricDefinition("accuracy", mean_score_with(same))
KAPPA = MetricDefinition("kappa", cohen_kappa, kappa_has_number)


def examples_of(groups: Sequence[str], labels: Sequence[str]) -> list[Example]:
    """One example per group name and label given, with its place as its text."""
    return [
        Example(str(place), group, {"text": place}, label, None)
        for place, (group, label) in enumerate(zip(groups, labels, strict=True))
    ]


def compared(
    tmp_path: Path,
    test: Sequence[Example],
    hand_written: Sequence[str],
    winner: Sequence[str],
    metric: MetricDefinition = ACCURACY,
    floor: float = 0.5,
    seed: int = 7,
) -> TestComparison:
    """Compares two prompts whose replies are given. A reply "?" cannot be read."""
    task = TaskDefinition(
        name="verdicts",
        render_input=lambda fields: json.dumps(fields["text"]),
        parse_output=lambda reply: Unreadable("unsure") if reply == "?" else reply,
        score_example=same,
        metric=metric,
        write_feedback=feedback_from_label_and_comment,
    )
    replies = {"hand-written": hand_written, "winner": winner}

    def reply(request: ModelRequest) -> str:
        return replies[request.instruction or ""][int(request.input_text)]

    measurer = PromptMeasurer(
        task,
        {example.id: example for example in test},
        ScriptedModel("made-up", reply, longest_reply=10),
        Meter(ModelBudget(1000, 1.0)),
        time_out_seconds=30,
        retries=0,
        completeness_floor=floor,
        measurements_path=tmp_path / "measurements.jsonl",
    )

    def on_test(prompt: str) -> SplitMeasurement:
        return measurer.measure_split(prompt, "test", [example.id for example in test])

    return compare_on_test(on_test("hand-written"), on_test("winner"), test, task, seed)


def singles(count: int) -> list[Example]:
    """Examples of a group each, all labelled pass."""
    return examples_of([f"g{n}" for n in range(count)], ["pass"] * count)


def test_a_large_difference_is_improved_and_worse_the_other_way_round(
    tmp_path: Path,
) -> None:
    mostly_wrong = ["fail"] * 16 + ["pass"] * 4
    mostly_right = ["pass"] * 19 + ["fail"]

    better = compared(tmp_path, singles(20), mostly_wrong, mostly_right)
    worse = compared(tmp_path, singles(20), mostly_right, mostly_wrong)

    assert (better.verdict, better.difference) == ("improved", pytest.approx(0.75))
    assert better.interval_low is not None
    assert better.interval_high is not None
    assert 0 < better.interval_low < 0.75 < better.interval_high
    assert (worse.verdict, worse.difference) == ("worse", pytest.approx(-0.75))


def test_a_small_difference_over_few_groups_is_inconclusive(tmp_path: Path) -> None:
    comparison = compared(
        tmp_path, singles(4), ["fail", "pass", "pass", "pass"], ["pass"] * 4
    )

    assert (comparison.verdict, comparison.difference) == ("inconclusive", 0.25)
    assert comparison.reason == "the interval of the difference is not clear of zero"


def test_identical_results_give_zero_and_inconclusive(tmp_path: Path) -> None:
    replies = ["pass", "fail", "pass", "pass"]

    comparison = compared(tmp_path, singles(4), replies, replies)

    assert comparison.verdict == "inconclusive"
    assert comparison.difference == 0
    assert (comparison.interval_low, comparison.interval_high) == (0, 0)


def test_an_example_that_counts_for_one_prompt_only_is_not_in_the_difference(
    tmp_path: Path,
) -> None:
    comparison = compared(
        tmp_path,
        singles(5),
        ["fail", "fail", "pass", "pass", "?"],
        ["?", "pass", "pass", "pass", "?"],
    )

    assert (comparison.hand_written_metric, comparison.winner_metric) == (0.5, 1.0)
    assert comparison.difference == pytest.approx(1 / 3)
    assert (comparison.examples, comparison.groups) == (3, 3)
    assert comparison.hand_written_not_counted == 1
    assert comparison.winner_not_counted == 2


def test_a_group_is_drawn_whole_so_that_copies_of_an_example_add_no_certainty(
    tmp_path: Path,
) -> None:
    # One group of ten gains and one of ten does not. Drawn one by one, the twenty
    # examples would put the interval above zero.
    test = examples_of(["a"] * 10 + ["b"] * 10, ["pass"] * 20)

    comparison = compared(tmp_path, test, ["fail"] * 20, ["pass"] * 10 + ["fail"] * 10)

    assert (comparison.interval_low, comparison.interval_high) == (0, 1)
    assert comparison.verdict == "inconclusive"


def test_the_same_seed_gives_the_same_interval(tmp_path: Path) -> None:
    hand_written = ["fail"] * 5 + ["pass"] * 7
    winner = ["pass"] * 10 + ["fail"] * 2

    first, second = (
        compared(tmp_path, singles(12), hand_written, winner, seed=3) for _ in range(2)
    )

    assert first == second


def test_below_the_completeness_floor_the_verdict_is_inconclusive(tmp_path: Path) -> None:
    comparison = compared(
        tmp_path, singles(4), ["fail"] * 4, ["pass", "pass", "pass", "?"], floor=0.9
    )

    assert (comparison.verdict, comparison.winner_metric) == ("inconclusive", None)
    assert comparison.reason == "a test measurement has no metric"
    assert comparison.difference is None


def test_one_group_counted_for_both_is_inconclusive(tmp_path: Path) -> None:
    test = examples_of(["a", "a", "b"], ["pass"] * 3)

    comparison = compared(tmp_path, test, ["fail", "fail", "?"], ["pass"] * 3)

    assert (comparison.verdict, comparison.groups) == ("inconclusive", 1)
    assert (comparison.difference, comparison.interval_low) == (1.0, None)
    assert "fewer than two groups" in comparison.reason


def test_kappa_that_most_resamples_could_lack_gives_no_interval(tmp_path: Path) -> None:
    # Each of the two groups holds one label, so half of the resamples hold one only.
    test = examples_of(["a", "a", "b", "b"], ["pass", "pass", "fail", "fail"])

    comparison = compared(
        tmp_path, test, ["pass"] * 4, ["pass", "pass", "fail", "fail"], KAPPA
    )

    assert (comparison.verdict, comparison.difference) == ("inconclusive", 1.0)
    assert "too many of the resamples" in comparison.reason


def test_kappa_gives_a_verdict_where_the_resamples_hold_both_labels(
    tmp_path: Path,
) -> None:
    labels = ["pass", "fail"] * 10
    test = examples_of([f"g{n}" for n in range(20)], labels)

    comparison = compared(tmp_path, test, ["pass"] * 20, labels, KAPPA)

    assert (comparison.verdict, comparison.difference) == ("improved", 1.0)


def test_kappa_with_no_number_over_the_shared_examples_is_inconclusive(
    tmp_path: Path,
) -> None:
    # Each prompt reads one of the two fails, so the shared examples are all a pass.
    test = examples_of(["a", "b", "c", "d"], ["pass", "pass", "fail", "fail"])

    comparison = compared(
        tmp_path,
        test,
        ["pass", "pass", "fail", "?"],
        ["pass", "pass", "?", "fail"],
        KAPPA,
    )

    assert (comparison.verdict, comparison.difference) == ("inconclusive", None)
    assert "over the examples counted for both" in comparison.reason


def test_a_metric_that_gives_nan_for_many_resamples_gives_no_interval(
    tmp_path: Path,
) -> None:
    def nan_without_a_fail(pairs: Pairs) -> float:
        return 1.0 if any(label == "fail" for label, _ in pairs) else math.nan

    test = examples_of(["a", "b"], ["pass", "fail"])
    metric = MetricDefinition("made-up", nan_without_a_fail)

    comparison = compared(tmp_path, test, ["pass"] * 2, ["fail"] * 2, metric)

    assert (comparison.verdict, comparison.interval_low) == ("inconclusive", None)
    assert "too many of the resamples" in comparison.reason


def test_resamples_with_no_number_count_as_the_worst_case_for_each_end() -> None:
    # Left out, the 200 with no number would put the end near zero on a nonzero difference.
    differences = [None] * 200 + [0.0] * 100 + [0.5] * 9_700

    assert _ends_of(differences) == (0.0, 0.5)
    mirrored = [None] * 200 + [0.0] * 100 + [-0.5] * 9_700
    assert _ends_of(mirrored) == (-0.5, 0.0)


def test_resamples_with_no_number_that_fill_a_tail_give_no_interval() -> None:
    assert _ends_of([None] * 249 + [0.5] * 9_751) == (0.5, 0.5)
    assert _ends_of([None] * 250 + [0.5] * 9_750) is None


@pytest.mark.parametrize(
    ("gain", "verdict"),
    [
        (1e-8, "improved"),
        (-1e-8, "worse"),
        (1e-10, "inconclusive"),
        (-1e-10, "inconclusive"),
    ],
)
def test_an_interval_within_the_rounding_tolerance_of_zero_is_inconclusive(
    tmp_path: Path, gain: float, verdict: str
) -> None:
    metric = MetricDefinition("made-up", lambda pairs: gain * (pairs[0][1] == "pass"))

    comparison = compared(tmp_path, singles(3), ["fail"] * 3, ["pass"] * 3, metric)

    assert (comparison.verdict, comparison.difference) == (verdict, gain)
