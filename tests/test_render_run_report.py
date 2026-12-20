"""What a reader of the report needs to decide: the verdict first, the test, the prompt."""

from dataclasses import replace

import pytest

from prompt_optimization.accept_candidates import Decision
from prompt_optimization.aggregate_metrics import negative_mean_squared_error
from prompt_optimization.compare_on_test import TestComparison, no_test_was_run
from prompt_optimization.render_run_report import render_run_report
from prompt_optimization.run_record import CandidateRecord, RunRecord
from prompt_optimization.run_settings import ModelBudget
from prompt_optimization.task_definition import (
    MetricDefinition,
    TaskDefinition,
    feedback_from_label_and_comment,
)

HAND_WRITTEN = "Give a score.\nReply with a number."
REWRITE = "Give a score from 1 to 5.\nReply with a number."
SCORES = TaskDefinition(
    name="scores",
    render_input=str,
    parse_output=str,
    score_example=lambda output, label: float(output == label),
    metric=MetricDefinition(
        "mean squared error",
        negative_mean_squared_error,
        shown_as=lambda metric: -metric,
    ),
    write_feedback=feedback_from_label_and_comment,
)
TESTED = TestComparison(
    hand_written_metric=-1.5,
    winner_metric=-0.25,
    hand_written_completeness=0.9,
    winner_completeness=0.996,
    difference=1.125,
    interval_low=0.375,
    interval_high=1.75,
    examples=17,
    groups=6,
    hand_written_not_counted=2,
    winner_not_counted=1,
    verdict="improved",
    reason="the whole interval of the difference is above zero",
)


def candidate(prompt_id: str, prompt: str, decision: Decision) -> CandidateRecord:
    return CandidateRecord(
        prompt_id=prompt_id,
        prompt=prompt,
        parent_id=decision.compared_with,
        order=0 if decision.reason == "hand_written" else 1,
        train_examples_measured=3,
        train_mean_score=0.5,
        validation_metric=-1.0,
        validation_completeness=1.0,
        task_calls=7,
        task_usd=0.01,
        rewrite_usd=0.02,
        decision=decision,
        is_winner=decision.kept,
    )


def run_with(rewrite: str = REWRITE, test: TestComparison = TESTED) -> RunRecord:
    return RunRecord(
        run_id="run-1",
        candidates=(
            candidate(
                "aaa", HAND_WRITTEN, Decision("aaa", False, "hand_written", None, None)
            ),
            candidate("bbb", rewrite, Decision("bbb", True, "accepted", "aaa", 0.75)),
        ),
        min_gain=0.2,
        test=test,
        search_ended="budget_spent",
        task_model_spent=ModelBudget(40, 0.5),
        rewrite_model_spent=ModelBudget(2, 0.25),
        rewrite_calls_failed=0,
        task_model_name="small",
        rewrite_model_name="large",
        task_model_versions=("small-1", "small-2"),
        rewrite_model_versions=(),
    )


def test_the_verdict_and_the_test_come_before_the_proposed_prompt() -> None:
    report = render_run_report(run_with(), HAND_WRITTEN, SCORES)

    places = [
        report.index(text)
        for text in (
            "**Improved**: the whole interval of the difference is above zero.",
            "| mean squared error | 1.5 | 0.25 |",
            "| Completeness | 90.0% | 99.6% |",
            "| Examples that do not count | 2 | 1 |",
            "| +1.125 | +0.375 to +1.75 | 0.2 | 17 | 6 |",
            f"```text\n{REWRITE}\n```",
            "-Give a score.\n+Give a score from 1 to 5.\n Reply with a number.",
        )
    ]
    assert places == sorted(places)


def test_each_candidate_is_listed_with_its_reason_and_the_models_with_their_spend() -> (
    None
):
    report = render_run_report(run_with(), HAND_WRITTEN, SCORES)

    assert "| 0 | `aaa` | none | 1 | 100.0% | none | 0.0300 | the prompt the" in report
    assert "| 1 | `bbb` | `aaa` | 1 | 100.0% | +0.75 | 0.0300 | accepted: " in report
    assert "| Task model | `small` | `small-1`, `small-2` | 40 | 0.5000 |" in report
    assert "| Rewriting model | `large` | none | 2 | 0.2500 |" in report
    assert "How the search ended: budget spent." in report


def test_a_run_that_accepted_no_rewrite_shows_the_hand_written_prompt_and_no_test() -> (
    None
):
    kept = candidate(
        "aaa", HAND_WRITTEN, Decision("aaa", True, "hand_written", None, None)
    )
    record = replace(run_with(), candidates=(kept,), test=no_test_was_run())

    report = render_run_report(record, HAND_WRITTEN, SCORES)

    assert "**No rewrite accepted**: no rewrite passed the acceptance rule" in report
    assert "The smallest gain set before the run: 0.2." in report
    assert f"The hand-written prompt is kept:\n\n```text\n{HAND_WRITTEN}\n```" in report
    assert "## The test" not in report
    assert "```diff" not in report


def test_a_test_with_no_numbers_says_none_in_their_place() -> None:
    test = replace(
        TESTED,
        winner_metric=None,
        difference=None,
        interval_low=None,
        interval_high=None,
        verdict="inconclusive",
        reason="a test measurement has no metric",
    )

    report = render_run_report(run_with(test=test), HAND_WRITTEN, SCORES)

    assert "| mean squared error | 1.5 | none |" in report
    assert "| none | none | 0.2 | 17 | 6 |" in report


def test_a_prompt_that_holds_a_fence_stays_inside_the_fence_of_the_report() -> None:
    rewrite = "Reply as:\n````json\n{}\n````"

    report = render_run_report(run_with(rewrite), HAND_WRITTEN, SCORES)

    assert f"`````text\n{rewrite}\n`````" in report


@pytest.mark.parametrize("difference", [0.0, -0.0, -1.1e-16])
def test_a_difference_the_run_reads_as_zero_is_shown_as_zero(difference: float) -> None:
    test = replace(TESTED, difference=difference, interval_low=-0.5, interval_high=0.5)

    report = render_run_report(run_with(test=test), HAND_WRITTEN, SCORES)

    assert "| +0 | -0.5 to +0.5 |" in report


def test_the_reasons_agree_with_a_metric_that_is_shown_as_lower_is_better() -> None:
    loser = replace(
        candidate("ccc", "Score it.", Decision("ccc", False, "below_winner", "aaa", 0.4)),
        validation_metric=-1.35,
    )
    record = run_with()
    record = replace(record, candidates=(*record.candidates, loser))

    report = render_run_report(record, HAND_WRITTEN, SCORES)

    assert (
        "| +0.75 | 0.0300 | accepted: the largest gain on validation of those" in report
    )
    assert "| 1.35 | 100.0% | +0.4 | 0.0300 | another rewrite has a larger gain" in report


def test_large_metrics_that_differ_by_a_few_units_do_not_look_the_same() -> None:
    test = replace(
        TESTED, hand_written_metric=-15234.4, winner_metric=-15226.1, difference=8.3
    )

    report = render_run_report(run_with(test=test), HAND_WRITTEN, SCORES)

    assert "| mean squared error | 15234.4 | 15226.1 |" in report


def test_a_bar_in_the_metric_s_name_does_not_add_a_column() -> None:
    task = replace(SCORES, metric=replace(SCORES.metric, name="a|b"))

    report = render_run_report(run_with(), HAND_WRITTEN, task)

    assert r"| a\|b | 1.5 | 0.25 |" in report


def test_a_gain_just_short_of_the_smallest_does_not_look_equal_to_it() -> None:
    short = candidate(
        "ccc", "Score it.", Decision("ccc", False, "gain_below_minimum", "aaa", 0.199999)
    )
    record = run_with()
    record = replace(record, candidates=(*record.candidates, short))

    report = render_run_report(record, HAND_WRITTEN, SCORES)

    assert (
        "| +0.199999 | 0.0300 | the gain on validation is below the smallest gain"
        in report
    )
