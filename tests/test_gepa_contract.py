"""What the library relies on in the pinned GEPA."""

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import gepa
import pytest
from gepa.core.adapter import EvaluationBatch, GEPAAdapter
from gepa.core.result import GEPAResult

TRAIN_IDS = [f"train-{number}" for number in range(6)]
VALIDATION_IDS = [f"validation-{number}" for number in range(4)]
EVALUATION_CAP = 60
HAND_WRITTEN = "a"


class LengthAdapter(GEPAAdapter[str, str, None]):
    """Scores a prompt by its length up to ten letters, or gives every example 0."""

    def __init__(self, every_score_is_zero: bool) -> None:
        self.every_score_is_zero = every_score_is_zero
        self.evaluations = 0

    def evaluate(
        self, batch: list[str], candidate: dict[str, str], capture_traces: bool = False
    ) -> EvaluationBatch[str, None]:
        self.evaluations += len(batch)
        length = len(candidate["instruction"])
        score = 0.0 if self.every_score_is_zero else min(length, 10) / 10
        return EvaluationBatch(
            outputs=[None] * len(batch),
            scores=[score] * len(batch),
            trajectories=list(batch) if capture_traces else None,
        )

    def make_reflective_dataset(
        self,
        candidate: dict[str, str],
        eval_batch: EvaluationBatch[str, None],
        components_to_update: list[str],
    ) -> Mapping[str, Sequence[Mapping[str, Any]]]:
        example_ids = eval_batch.trajectories or ()
        records = [{"Feedback": example_id} for example_id in example_ids]
        return {"instruction": records}


def optimize(adapter: LengthAdapter, requests: list[str], run_dir: Path) -> GEPAResult:
    """Runs GEPA with a function in place of the rewriting model."""

    def rewrite(prompt: str | list[dict[str, Any]]) -> str:
        requests.append(str(prompt))
        return "```\n" + "a" * (len(requests) + 1) + "\n```"

    return gepa.optimize(
        seed_candidate={"instruction": HAND_WRITTEN},
        trainset=TRAIN_IDS,
        valset=VALIDATION_IDS,
        adapter=adapter,
        reflection_lm=rewrite,
        reflection_minibatch_size=3,
        use_merge=False,
        max_metric_calls=EVALUATION_CAP,
        run_dir=str(run_dir),
        seed=0,
        raise_on_exception=True,
    )


@pytest.mark.parametrize("every_score_is_zero", [False, True])
def test_a_search_stops_at_its_evaluation_cap(
    every_score_is_zero: bool, tmp_path: Path
) -> None:
    adapter = LengthAdapter(every_score_is_zero)

    result = optimize(adapter, [], tmp_path)

    # GEPA checks the cap between its iterations, so the last one may pass it.
    largest_iteration = 2 * 3 + len(VALIDATION_IDS)
    assert EVALUATION_CAP <= adapter.evaluations < EVALUATION_CAP + largest_iteration
    assert result.candidates[0] == {"instruction": HAND_WRITTEN}


def test_a_search_keeps_better_rewrites_and_names_the_parent_of_each(
    tmp_path: Path,
) -> None:
    result = optimize(LengthAdapter(every_score_is_zero=False), [], tmp_path)

    lengths = [len(candidate["instruction"]) for candidate in result.candidates]
    assert len(lengths) > 1
    assert lengths == sorted(set(lengths))
    assert result.parents[0] == [None]
    assert len(result.parents) == len(lengths)
    for index, parents in enumerate(result.parents[1:], start=1):
        (parent,) = parents
        assert parent is not None and parent < index


def test_a_search_with_only_fallback_scores_keeps_no_rewrite(tmp_path: Path) -> None:
    requests: list[str] = []

    result = optimize(LengthAdapter(every_score_is_zero=True), requests, tmp_path)

    assert requests
    assert result.candidates == [{"instruction": HAND_WRITTEN}]


def test_the_rewriting_model_is_given_the_records_of_training_examples_only(
    tmp_path: Path,
) -> None:
    requests: list[str] = []

    optimize(LengthAdapter(every_score_is_zero=False), requests, tmp_path)

    assert any("train-" in request for request in requests)
    assert not any("validation-" in request for request in requests)
