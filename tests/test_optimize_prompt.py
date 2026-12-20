"""Whole runs with scripted models: rules 6, 12, 21, 22, 26 to 30, 35 to 37, 39 and 40."""

import json
from collections.abc import Callable, Sequence
from dataclasses import replace
from pathlib import Path

import pytest

from examples.scripted_models import ScriptedModel, replies_in_turn
from prompt_optimization.aggregate_metrics import mean_score_with
from prompt_optimization.load_examples import sha256_of_file
from prompt_optimization.measure_prompt import prompt_id_of
from prompt_optimization.optimize_prompt import OptimizationResult, optimize_prompt
from prompt_optimization.run_record import load_run_record
from prompt_optimization.run_settings import (
    AcceptanceRule,
    Budget,
    ModelBudget,
    ModelSettings,
    RunSettings,
    SettingsError,
)
from prompt_optimization.search_with_gepa import search_with_gepa
from prompt_optimization.split_examples import Splits, read_splits, save_splits
from prompt_optimization.swap_points import (
    ModelCalls,
    ModelRequest,
    Proposal,
    Search,
    SearchInputs,
    SearchOutcome,
)
from prompt_optimization.task_definition import (
    JsonValue,
    MetricDefinition,
    TaskDefinition,
    Unreadable,
    feedback_from_label_and_comment,
)

HAND_WRITTEN = "Say yes or nah."
BETTER = "Say yes."
SIZE = 8  # of each split, with every example in a group of its own
IDS = {s: tuple(f"{s}-{n}" for n in range(SIZE)) for s in ("train", "validation", "test")}
TEST_CALLS = 2 * SIZE


def is_label(output: JsonValue, label: JsonValue) -> float:
    return float(output == label)


TASK = TaskDefinition(
    name="yes or nah",
    render_input=lambda fields: str(fields["text"]),
    parse_output=lambda reply: Unreadable("unclear") if reply == "?" else reply,
    score_example=is_label,
    metric=MetricDefinition("accuracy", mean_score_with(is_label)),
    write_feedback=feedback_from_label_and_comment,
)
MODEL = ModelSettings("made-up", 0.0, 10, 1.0, 1.0)
SETTINGS = RunSettings(
    task_model=replace(MODEL, name="small"),
    rewrite_model=replace(MODEL, name="large"),
    rule=AcceptanceRule(min_gain=0.1),
    budget=Budget(ModelBudget(80, 100.0), ModelBudget(10, 100.0)),
    call_time_out_seconds=30,
    completeness_floor=0.5,
    min_test_groups=2,
    max_prompt_chars=20,
)

# How many of a split's examples a prompt gets right. One it does not name gets none.
type RightAnswers = dict[str, dict[str, int]]
IMPROVES: RightAnswers = {BETTER: {"train": 6, "validation": 6, "test": 8}}
GETS_WORSE: RightAnswers = {
    HAND_WRITTEN: {"train": 0, "validation": 0, "test": 8},
    BETTER: {"train": 6, "validation": 6, "test": 0},
}
NO_DIFFERENCE: RightAnswers = {BETTER: {"train": 6, "validation": 6, "test": 0}}
NO_GAIN: RightAnswers = {BETTER: {"train": 6, "validation": 0, "test": 8}}


class Workspace:
    """The files and scripted models of one run, and every request in its order."""

    def __init__(
        self,
        folder: Path,
        right_answers: RightAnswers,
        rewrites: Sequence[str] = (BETTER,),
        settings: RunSettings = SETTINGS,
    ) -> None:
        folder.mkdir(exist_ok=True)
        self.run_dir = folder / "run-1"
        self.examples_path = folder / "examples.jsonl"
        self.splits_path = folder / "splits.json"
        self.settings = settings
        self.task_requests: list[tuple[str, str]] = []  # the prompt and the example's id
        self.rewrite_requests: list[str] = []
        self.tests_marked_by: set[str | None] = set()
        self.run_json_was_there = True
        self.fails_on: set[str] = set()
        self.unclear_on: set[str] = set()
        self._right_answers = right_answers
        self.write_rewrite: Callable[[ModelRequest], str] = replies_in_turn(
            [f"```\n{rewrite}\n```" for rewrite in rewrites]
        )
        lines = [
            {
                "id": i,
                "group": i,
                "input": {"text": f"{i} text"},
                "label": "yes",
                "label_comment": f"{i} comment",
            }
            for ids in IDS.values()
            for i in ids
        ]
        self.examples_path.write_text("\n".join(map(json.dumps, lines)))
        sha256 = sha256_of_file(self.examples_path)
        splits = Splits(IDS["train"], IDS["validation"], IDS["test"], sha256, 7, None)
        save_splits(splits, self.splits_path)

    def run(self, search: Search = search_with_gepa) -> OptimizationResult:
        # Every reply has the longest length, so every bill is the worst case.
        return optimize_prompt(
            TASK,
            HAND_WRITTEN,
            self.examples_path,
            self.splits_path,
            self.settings,
            ModelCalls(
                task=ScriptedModel("small-1", self._answer, longest_reply=3),
                rewrite=ScriptedModel("large-1", self._rewrite, longest_reply=60),
            ),
            self.run_dir,
            search,
        )

    def sent(self, split: str) -> list[tuple[str, str]]:
        return [request for request in self.task_requests if request[1] in IDS[split]]

    def measured_prompt_ids(self) -> set[str]:
        lines = (self.run_dir / "measurements.jsonl").read_text().splitlines()
        return {json.loads(line)["prompt_id"] for line in lines}

    def _answer(self, request: ModelRequest) -> str:
        prompt, example_id = str(request.instruction), request.input_text.split()[0]
        split, number = example_id.split("-")
        self.run_json_was_there &= (self.run_dir / "run.json").exists()
        if split == "test":
            self.tests_marked_by.add(read_splits(self.splits_path).test_scored_by)
        self.task_requests.append((prompt, example_id))
        if example_id in self.fails_on:
            raise ConnectionError("no route")
        if example_id in self.unclear_on:
            return "?"
        right = self._right_answers.get(prompt, {}).get(split, 0)
        return "yes" if int(number) < right else "nah"

    def _rewrite(self, request: ModelRequest) -> str:
        assert request.instruction is None
        self.rewrite_requests.append(request.input_text)
        return self.write_rewrite(request)


def with_task_budget(calls: int, usd: float = 100.0) -> RunSettings:
    budget = replace(SETTINGS.budget, task_model=ModelBudget(calls, usd))
    return replace(SETTINGS, budget=budget)


@pytest.mark.parametrize(
    ("right_answers", "verdict"),
    [(IMPROVES, "improved"), (GETS_WORSE, "worse"), (NO_DIFFERENCE, "inconclusive")],
)
def test_a_tested_run_proposes_the_validation_winner_whatever_the_verdict(
    tmp_path: Path, right_answers: RightAnswers, verdict: str
) -> None:
    work = Workspace(tmp_path, right_answers)

    result = work.run()

    assert (result.verdict, result.proposed_prompt) == (verdict, BETTER)
    assert (work.run_dir / "proposed_prompt.txt").read_text() == BETTER
    report = result.report_path.read_text()
    assert report.index(f"**{verdict.capitalize()}**") < report.index(BETTER)
    assert {p.name for p in (work.run_dir / "reads").iterdir()} == {
        "hand_written_test.json",
        "winner_test.json",
    }


def test_a_run_that_accepts_no_rewrite_leaves_the_test_split_unused(
    tmp_path: Path,
) -> None:
    work = Workspace(tmp_path, NO_GAIN)

    result = work.run()

    assert result.verdict == "no_rewrite_accepted"
    assert result.proposed_prompt == HAND_WRITTEN
    assert (work.run_dir / "proposed_prompt.txt").read_text() == HAND_WRITTEN
    assert work.sent("test") == []
    assert read_splits(work.splits_path).test_scored_by is None


def test_the_test_is_marked_before_it_starts_and_sends_each_example_once_per_prompt(
    tmp_path: Path,
) -> None:
    work = Workspace(tmp_path, IMPROVES)

    work.run()

    in_order = [(p, i) for p in (HAND_WRITTEN, BETTER) for i in IDS["test"]]
    assert work.task_requests[-TEST_CALLS:] == work.sent("test") == in_order
    assert work.tests_marked_by == {"run-1"}


def test_a_second_run_on_a_tested_split_is_refused_before_any_call(
    tmp_path: Path,
) -> None:
    work = Workspace(tmp_path, IMPROVES)
    work.run()
    sent = len(work.task_requests)
    work.run_dir = tmp_path / "run-2"

    with pytest.raises(SettingsError, match="scored by run run-1"):
        work.run()
    assert len(work.task_requests) == sent
    assert not work.run_dir.exists()


def test_what_was_set_is_saved_before_the_first_call(tmp_path: Path) -> None:
    work = Workspace(tmp_path, IMPROVES)
    splits_sha256 = sha256_of_file(work.splits_path)  # the run marks the file

    work.run()

    assert work.run_json_was_there
    saved = json.loads((work.run_dir / "run.json").read_text())
    assert saved["settings"]["rule"] == {"min_gain": 0.1}
    assert saved["settings"]["budget"]["task_model"] == {"calls": 80, "usd": 100.0}
    assert saved["versions"]["gepa"] == "0.1.4"
    assert saved["splits_sha256"] == splits_sha256
    assert (saved["settings"]["seed"], saved["splits_seed"]) == (0, 7)
    assert saved["examples_sha256"] == sha256_of_file(work.examples_path)


def test_the_rewriting_model_sees_training_examples_and_none_of_validation_or_test(
    tmp_path: Path,
) -> None:
    work = Workspace(tmp_path, IMPROVES)

    work.run()

    requests = "\n".join(work.rewrite_requests)
    assert "train-" in requests
    assert "validation-" not in requests
    assert "test-" not in requests


# The test and one validation measurement take 24 calls, so these end at many points of
# a search.
@pytest.mark.parametrize("calls", range(TEST_CALLS + SIZE, 60, 3))
def test_no_budget_of_calls_is_passed_and_a_test_that_starts_is_whole(
    tmp_path: Path, calls: int
) -> None:
    work = Workspace(tmp_path, IMPROVES, settings=with_task_budget(calls))

    result = work.run()

    assert len(work.task_requests) == result.record.task_model_spent.calls <= calls
    assert len(work.task_requests) - len(work.sent("test")) <= calls - TEST_CALLS
    assert len(work.sent("test")) in (0, TEST_CALLS)
    assert (result.verdict == "improved") == (len(work.sent("test")) == TEST_CALLS)


@pytest.mark.parametrize("usd", [0.00091, 0.0011, 0.0013, 0.0015])
def test_no_budget_of_dollars_is_passed_and_the_longest_winner_is_tested_whole(
    tmp_path: Path, usd: float
) -> None:
    longest = BETTER.ljust(SETTINGS.max_prompt_chars, "!")
    settings = with_task_budget(1000, usd)
    work = Workspace(tmp_path, {longest: IMPROVES[BETTER]}, (longest,), settings)

    result = work.run()

    assert result.record.search_ended == "budget_spent"
    assert result.record.task_model_spent.usd <= usd
    assert len(work.sent("test")) == (TEST_CALLS if result.verdict == "improved" else 0)


def test_every_prompt_measured_is_in_the_record_once_with_its_parent_and_cost(
    tmp_path: Path,
) -> None:
    rewrites = ("Say nah.", BETTER, "A prompt that is too long.", "Say it.")
    right_answers = IMPROVES | {rewrites[2]: {"train": 8, "validation": 8, "test": 8}}
    work = Workspace(tmp_path, right_answers, rewrites, with_task_budget(120))

    record = work.run().record

    assert load_run_record(work.run_dir) == record
    ids = [candidate.prompt_id for candidate in record.candidates]
    assert len(ids) == len(set(ids)) > 3
    assert set(ids) == work.measured_prompt_ids()
    hand_written, *proposals = record.candidates
    assert (hand_written.prompt, hand_written.parent_id) == (HAND_WRITTEN, None)
    assert all(proposal.parent_id in ids for proposal in proposals)
    reasons = {c.prompt: c.decision.reason for c in record.candidates}
    assert reasons[rewrites[0]] == "search_dropped"
    assert reasons[rewrites[2]] == "too_long"
    assert [c.prompt for c in record.candidates if c.is_winner] == [BETTER]
    assert sum(c.task_calls for c in record.candidates) == record.task_model_spent.calls
    assert sum(c.task_usd for c in record.candidates) == pytest.approx(
        record.task_model_spent.usd
    )


def test_the_cost_of_a_rewrite_is_put_to_the_prompt_it_gave(tmp_path: Path) -> None:
    work = Workspace(tmp_path, IMPROVES, ("Say nah.", BETTER))

    candidates = work.run().record.candidates

    assert candidates[0].rewrite_usd == 0
    assert all(candidate.rewrite_usd > 0 for candidate in candidates[1:])


def test_the_record_lists_the_names_set_and_the_versions_that_replied(
    tmp_path: Path,
) -> None:
    record = Workspace(tmp_path, IMPROVES).run().record

    assert (record.task_model_name, record.rewrite_model_name) == ("small", "large")
    assert record.task_model_versions == ("small-1",)
    assert record.rewrite_model_versions == ("large-1",)


def test_the_same_run_twice_gives_the_same_record(tmp_path: Path) -> None:
    first, second = (Workspace(tmp_path / n, IMPROVES).run() for n in ("a", "b"))

    assert first.record == second.record


def test_a_run_in_which_every_rewrite_failed_says_so(tmp_path: Path) -> None:
    def fail(request: ModelRequest) -> str:
        raise ConnectionError("no route")

    work = Workspace(tmp_path, IMPROVES)
    work.write_rewrite = fail

    result = work.run()

    failed = result.record.rewrite_calls_failed
    assert failed == result.record.rewrite_model_spent.calls == len(work.rewrite_requests)
    assert failed > 0
    assert f"calls to the rewriting model, {failed} ended in an error" in (
        result.report_path.read_text()
    )
    assert "no route" in (work.run_dir / "search" / "gepa_log.txt").read_text()
    assert prompt_id_of(HAND_WRITTEN) == result.record.candidates[0].prompt_id


def test_failed_and_unclear_replies_count_in_the_record_as_they_did_in_the_run(
    tmp_path: Path,
) -> None:
    def measure_one_rewrite(inputs: SearchInputs) -> SearchOutcome:
        inputs.measure_on_train(BETTER, IDS["train"][:4])
        inputs.score_on_validation(BETTER, inputs.validation_ids)
        return SearchOutcome((Proposal(BETTER, HAND_WRITTEN, 1),), "search_completed")

    settings = replace(SETTINGS, retries=1, completeness_floor=0.9)
    work = Workspace(tmp_path, IMPROVES, settings=settings)
    work.fails_on, work.unclear_on = {"train-0"}, {"train-1", "validation-0"}

    result = work.run(measure_one_rewrite)

    record = result.record
    hand_written, rewrite = record.candidates
    assert (rewrite.train_examples_measured, rewrite.train_mean_score) == (4, 0.5)
    assert rewrite.task_calls == (4 + 2) + (SIZE + 1)  # three were asked again
    assert (rewrite.validation_metric, rewrite.decision.reason) == (None, "not_measured")
    assert hand_written.task_usd + rewrite.task_usd == pytest.approx(
        record.task_model_spent.usd
    )
    assert "The hand-written prompt has no metric on validation" in (
        result.report_path.read_text()
    )


@pytest.mark.parametrize("split", ["validation", "test"])
def test_a_search_cannot_read_the_replies_on_validation_or_test(
    tmp_path: Path, split: str
) -> None:
    def read_held_out_replies(inputs: SearchInputs) -> SearchOutcome:
        inputs.measure_on_train(BETTER, IDS[split])
        return SearchOutcome((), "search_completed")

    work = Workspace(tmp_path, IMPROVES)

    with pytest.raises(ValueError, match=f"not in the training split: {split}-0"):
        work.run(read_held_out_replies)
    assert len(work.task_requests) == SIZE  # the hand-written prompt on validation
