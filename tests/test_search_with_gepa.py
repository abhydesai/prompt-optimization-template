"""Rules 6, 7, 25 and 46, on a search with a scripted task and rewriting model."""

import inspect
import itertools
from collections.abc import Callable, Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any

import gepa
import pytest

from examples.scripted_models import ScriptedModel
from prompt_optimization.aggregate_metrics import mean_score_with
from prompt_optimization.measure_prompt import PromptMeasurer, scores_for_search
from prompt_optimization.meter_spend import Meter
from prompt_optimization.run_settings import ModelBudget
from prompt_optimization.search_with_gepa import search_with_gepa
from prompt_optimization.swap_points import (
    ModelRequest,
    Proposal,
    SearchInputs,
    SearchOutcome,
)
from prompt_optimization.task_definition import (
    Example,
    ExampleResult,
    JsonValue,
    MetricDefinition,
    TaskDefinition,
    Unreadable,
    feedback_from_label_and_comment,
)

HAND_WRITTEN = "Give a number.\n"  # the newline is one GEPA would strip from a rewrite
PLENTY = ModelBudget(10_000, 1_000.0)
SPLITS = {"train": 7, "validation": 4}


def closeness(output: JsonValue, label: JsonValue) -> float:
    assert isinstance(output, float) and isinstance(label, float)
    return max(0.0, 1 - abs(output - label))


TASK = TaskDefinition(
    name="numbers",
    render_input=lambda fields: str(fields["text"]),
    parse_output=float,
    score_example=closeness,
    metric=MetricDefinition("mean score", mean_score_with(closeness)),
    write_feedback=feedback_from_label_and_comment,
)
EXAMPLES = {
    f"{split}-{n}": Example(
        id=f"{split}-{n}",
        group=f"{split}-{n}",
        input={"text": f"{split} input {n}"},
        label=1.0,
        label_comment=f"{split} comment {n}",
    )
    for split, count in SPLITS.items()
    for n in range(count)
}
TRAIN = tuple(e for e in EXAMPLES.values() if e.id.startswith("train"))
VALIDATION_IDS = tuple(i for i in EXAMPLES if i.startswith("validation"))


class Run:
    """A search's inputs over two metered, scripted models, and every request sent."""

    def __init__(
        self,
        work_dir: Path,
        task_budget: ModelBudget = PLENTY,
        rewrite_budget: ModelBudget = PLENTY,
        write_rewrite: Callable[[int], str] = lambda n: f"Rewrite {n}",
        task: TaskDefinition = TASK,
    ) -> None:
        self.task_requests: list[ModelRequest] = []
        self.rewrite_requests: list[str] = []
        self.requests_after_a_refusal = 0
        self._meters = (Meter(task_budget), Meter(rewrite_budget))
        self._write_rewrite = write_rewrite
        measurer = PromptMeasurer(
            task,
            EXAMPLES,
            ScriptedModel("task", self._answer, longest_reply=10),
            self._meters[0],
            time_out_seconds=30,
            retries=0,
            completeness_floor=0.5,
            measurements_path=work_dir / "measurements.jsonl",
        )

        def score_on_validation(prompt: str, ids: Sequence[str]) -> tuple[float, ...]:
            split = measurer.measure_split(prompt, "validation", ids)
            return scores_for_search(split.measurement, ids)

        self.inputs = SearchInputs(
            hand_written_prompt=HAND_WRITTEN,
            task=task,
            train=TRAIN,
            validation_ids=VALIDATION_IDS,
            measure_on_train=measurer.measure_batch,
            score_on_validation=score_on_validation,
            rewrite=self._rewrite,
            budget_was_refused=self._was_refused,
            max_example_evaluations=100,
            seed=0,
            work_dir=work_dir / "search",
        )

    def _was_refused(self) -> bool:
        return any(meter.has_refused() for meter in self._meters)

    def _answer(self, request: ModelRequest) -> str:
        """Answer closer to the label of 1 with each rewrite, but worse on every third."""
        self.requests_after_a_refusal += self._was_refused()
        self.task_requests.append(request)
        last_word = (request.instruction or "").split(" ")[-1]
        number = int(last_word) if last_word.isdigit() else 0
        return "0.0" if number % 3 == 2 else str(min(number, 40) / 50)

    def _rewrite(self, request: str) -> str | None:
        self.requests_after_a_refusal += self._was_refused()
        if not self._meters[1].reserve(1.0):
            return None
        self.rewrite_requests.append(request)
        return f"```\n{self._write_rewrite(len(self.rewrite_requests))}\n```"


class Spy:
    """Calls the real `gepa.optimize`, and keeps what it was given and gave back."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.parameters = inspect.signature(gepa.optimize).parameters
        self.positional: tuple[Any, ...] = ()
        self.named: dict[str, Any] = {}
        self.result: Any = None
        self._optimize = gepa.optimize
        monkeypatch.setattr(gepa, "optimize", self)

    def __call__(self, *positional: Any, **named: Any) -> Any:
        self.positional, self.named = positional, named
        self.result = self._optimize(*positional, **named)
        return self.result


def parents_by_prompt(outcome: SearchOutcome) -> dict[str, str]:
    return {p.prompt: p.parent_prompt for p in outcome.proposals}


def test_the_parents_agree_with_those_gepa_gives_for_the_candidates_it_kept(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    spy = Spy(monkeypatch)

    outcome = search_with_gepa(Run(tmp_path).inputs)

    kept = [candidate["instruction"] for candidate in spy.result.candidates]
    parents = parents_by_prompt(outcome)
    assert kept[0] == HAND_WRITTEN
    assert len(kept) > 3
    assert len(set(parents.values())) > 2
    for prompt, (parent,) in list(zip(kept, spy.result.parents, strict=True))[1:]:
        assert parents[prompt] == kept[parent]


def test_proposals_that_gepa_dropped_are_listed_too_in_the_order_found(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    spy = Spy(monkeypatch)
    run = Run(tmp_path)

    outcome = search_with_gepa(run.inputs)

    count = len(run.rewrite_requests)
    assert [p.prompt for p in outcome.proposals] == [
        f"Rewrite {n}" for n in range(1, count + 1)
    ]
    assert [p.order for p in outcome.proposals] == list(range(1, count + 1))
    assert len(spy.result.candidates) - 1 < count
    assert outcome.how_it_ended == "search_completed"


def test_a_prompt_proposed_twice_or_equal_to_the_hand_written_one_is_listed_once(
    tmp_path: Path,
) -> None:
    run = Run(tmp_path, write_rewrite=lambda n: ["Rewrite 2", "Give a number."][n % 2])
    run.inputs = replace(run.inputs, hand_written_prompt="Give a number.")

    outcome = search_with_gepa(run.inputs)

    assert len(run.rewrite_requests) > 2
    assert outcome.proposals == (Proposal("Rewrite 2", "Give a number.", 1),)


def test_every_parameter_is_passed_by_a_name_that_the_pinned_gepa_has(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    spy = Spy(monkeypatch)

    search_with_gepa(Run(tmp_path).inputs)

    assert spy.positional == ()
    assert spy.named.keys() <= spy.parameters.keys()
    assert spy.named["use_merge"] is False


def test_the_rewriting_model_sees_training_examples_and_nothing_of_validation(
    tmp_path: Path,
) -> None:
    run = Run(tmp_path)

    search_with_gepa(run.inputs)

    requests = "\n".join(run.rewrite_requests)
    for n in range(SPLITS["train"]):
        assert f"train input {n}" in requests
        assert f"train comment {n}" in requests
    assert "validation" not in requests
    assert any(
        request.input_text.startswith("validation") for request in run.task_requests
    )


def test_an_example_that_gepa_repeats_in_a_batch_is_written_up_and_shown_once(
    tmp_path: Path,
) -> None:
    """Seven training examples do not fill batches of three, so GEPA repeats some."""
    written_up: list[str] = []

    def write_feedback(example: Example, result: ExampleResult) -> str:
        written_up.append(example.id)
        return feedback_from_label_and_comment(example, result)

    run = Run(tmp_path, task=replace(TASK, write_feedback=write_feedback))

    search_with_gepa(run.inputs)

    shown = [request.count("# Example ") for request in run.rewrite_requests]
    # GEPA asks for the records of a batch for the prompt and again for its rewrite.
    assert len(written_up) == 2 * sum(shown)
    assert min(shown) < 3
    for request in run.rewrite_requests:
        assert all(request.count(f"train input {n}\n") <= 1 for n in range(7))


@pytest.mark.parametrize("calls", range(1, 40))
def test_after_the_task_model_s_budget_refuses_a_call_the_search_makes_no_other(
    calls: int, tmp_path: Path
) -> None:
    run = Run(tmp_path, task_budget=ModelBudget(calls, 1_000.0))

    outcome = search_with_gepa(run.inputs)

    assert outcome.how_it_ended == "budget_spent"
    assert len(run.task_requests) == calls
    assert run.requests_after_a_refusal == 0
    assert len(outcome.proposals) in (
        len(run.rewrite_requests),
        len(run.rewrite_requests) - 1,
    )


@pytest.mark.parametrize("calls", [0, 1, 4])
def test_after_the_rewriting_model_s_budget_refuses_a_call_the_search_makes_no_other(
    calls: int, tmp_path: Path
) -> None:
    run = Run(tmp_path, rewrite_budget=ModelBudget(calls, 1_000.0))

    outcome = search_with_gepa(run.inputs)

    assert outcome.how_it_ended == "budget_spent"
    assert run.requests_after_a_refusal == 0
    assert [p.prompt for p in outcome.proposals] == [
        f"Rewrite {n}" for n in range(1, calls + 1)
    ]


def test_an_error_of_the_rewriting_model_costs_an_iteration_and_not_the_search(
    tmp_path: Path,
) -> None:
    attempts = itertools.count(1)

    def fail_twice(number: int) -> str:
        if next(attempts) <= 2:
            raise ConnectionError("no route")
        return f"Rewrite {number}"

    run = Run(tmp_path, write_rewrite=fail_twice)

    outcome = search_with_gepa(run.inputs)

    assert outcome.proposals[0].prompt == "Rewrite 3"
    assert "no route" in (run.inputs.work_dir / "gepa_log.txt").read_text()


def test_an_error_in_the_task_s_own_feedback_ends_the_search(tmp_path: Path) -> None:
    def broken(example: Example, result: object) -> str:
        raise KeyError("a defect of the task")

    run = Run(tmp_path, task=replace(TASK, write_feedback=broken))

    with pytest.raises(KeyError, match="a defect of the task"):
        search_with_gepa(run.inputs)


def test_the_same_inputs_give_the_same_proposals_and_nothing_is_printed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    runs = []
    for name in ("first", "second"):
        (tmp_path / name).mkdir()
        runs.append(Run(tmp_path / name))

    first, second = (search_with_gepa(run.inputs) for run in runs)

    assert first == second
    assert runs[0].task_requests == runs[1].task_requests
    assert capsys.readouterr().out == ""


def test_a_blank_rewrite_is_neither_measured_nor_a_proposal(tmp_path: Path) -> None:
    run = Run(tmp_path, write_rewrite=lambda n: "" if n == 1 else f"Rewrite {n}")

    outcome = search_with_gepa(run.inputs)

    assert outcome.proposals[0] == Proposal("Rewrite 2", HAND_WRITTEN, 1)
    assert all(request.instruction for request in run.task_requests)


def test_a_blank_hand_written_prompt_is_measured_like_any_other(tmp_path: Path) -> None:
    run = Run(tmp_path)
    run.inputs = replace(run.inputs, hand_written_prompt="")

    outcome = search_with_gepa(run.inputs)

    measured = {r.input_text for r in run.task_requests if not r.instruction}
    assert {f"validation input {n}" for n in range(SPLITS["validation"])} <= measured
    assert "train input" in run.rewrite_requests[0]
    assert outcome.proposals[0] == Proposal("Rewrite 1", "", 1)


def test_an_empty_reply_is_not_shown_as_a_missing_one(tmp_path: Path) -> None:
    class RunWithEmptyReplies(Run):
        def _answer(self, request: ModelRequest) -> str:
            return ""

    task = replace(TASK, parse_output=lambda reply: Unreadable("empty"))
    run = RunWithEmptyReplies(tmp_path, task=task)

    search_with_gepa(run.inputs)

    assert "The reply could not be read" in run.rewrite_requests[0]
    assert "(no reply)" not in run.rewrite_requests[0]
