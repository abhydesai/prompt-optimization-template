"""Rule 38: a record saved and read back is equal to the original."""

from pathlib import Path

import pytest

from prompt_optimization.accept_candidates import Decision
from prompt_optimization.compare_on_test import TestComparison, no_test_was_run
from prompt_optimization.run_record import (
    CandidateRecord,
    RunRecord,
    load_run_record,
    save_run_record,
)
from prompt_optimization.run_settings import ModelBudget

TESTED = TestComparison(
    hand_written_metric=0.1 + 0.2,
    winner_metric=0.75,
    hand_written_completeness=0.9,
    winner_completeness=1.0,
    difference=0.45,
    interval_low=0.1,
    interval_high=0.7,
    examples=9,
    groups=5,
    hand_written_not_counted=1,
    winner_not_counted=0,
    verdict="improved",
    reason="the whole interval of the difference is above zero",
)


def record_with(test: TestComparison) -> RunRecord:
    hand_written = CandidateRecord(
        prompt_id="aaa",
        prompt='Say "pass" or "fail".\n',
        parent_id=None,
        order=0,
        train_examples_measured=3,
        train_mean_score=1 / 3,
        validation_metric=0.5,
        validation_completeness=1.0,
        task_calls=7,
        task_usd=0.01,
        rewrite_usd=0.0,
        decision=Decision("aaa", False, "hand_written", None, None),
        is_winner=False,
    )
    rewrite = CandidateRecord(
        prompt_id="bbb",
        prompt="Décide: ✓ ou ✗.",
        parent_id="aaa",
        order=1,
        train_examples_measured=0,
        train_mean_score=None,
        validation_metric=0.75,
        validation_completeness=1.0,
        task_calls=4,
        task_usd=0.02,
        rewrite_usd=0.03,
        decision=Decision("bbb", True, "accepted", "aaa", 0.25),
        is_winner=True,
    )
    return RunRecord(
        run_id="run-1",
        candidates=(hand_written, rewrite),
        min_gain=0.1,
        test=test,
        search_ended="search_completed",
        task_model_spent=ModelBudget(11, 0.03),
        rewrite_model_spent=ModelBudget(1, 0.03),
        rewrite_calls_failed=0,
        task_model_name="small",
        rewrite_model_name="large",
        task_model_versions=("small-1", "small-2"),
        rewrite_model_versions=(),
    )


@pytest.mark.parametrize("test", [TESTED, no_test_was_run()])
def test_a_record_saved_and_read_back_is_equal(
    tmp_path: Path, test: TestComparison
) -> None:
    record = record_with(test)

    save_run_record(record, tmp_path)

    assert load_run_record(tmp_path) == record


def test_a_record_that_is_there_is_not_overwritten(tmp_path: Path) -> None:
    save_run_record(record_with(TESTED), tmp_path)

    with pytest.raises(FileExistsError):
        save_run_record(record_with(no_test_was_run()), tmp_path)
    assert load_run_record(tmp_path).test == TESTED
