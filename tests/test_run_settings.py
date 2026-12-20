"""Rule 5, the refusals of rules 10 and 30, and the share of the budget held back."""

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from prompt_optimization.meter_spend import Meter
from prompt_optimization.run_settings import (
    AcceptanceRule,
    Budget,
    ModelBudget,
    ModelSettings,
    RunSettings,
    SettingsError,
    check_settings_before_run,
    held_back_for_test,
)
from prompt_optimization.split_examples import Splits
from prompt_optimization.swap_points import ModelCalls, ModelReply, ModelRequest
from prompt_optimization.task_definition import (
    Example,
    MetricDefinition,
    TaskDefinition,
    feedback_from_label_and_comment,
)

PROMPT = "Grade it."
IDS = ("train", "validation-1", "validation-2", "test-1", "test-2", "test-3")
EXAMPLES = [Example(i, i, {"text": i * 3}, "pass", None) for i in IDS]
SPLITS = Splits(IDS[:1], IDS[1:3], IDS[3:], "sha-1", 0, None)
TASK = TaskDefinition(
    name="made-up",
    render_input=lambda fields: str(fields["text"]),
    parse_output=lambda text: text,
    score_example=lambda output, label: float(output == label),
    metric=MetricDefinition("count", lambda pairs: float(len(pairs))),
    write_feedback=feedback_from_label_and_comment,
)
MODEL = ModelSettings("made-up", 0.0, 10, 1.0, 1.0)
SETTINGS = RunSettings(
    task_model=MODEL,
    rewrite_model=MODEL,
    rule=AcceptanceRule(min_gain=0.02),
    budget=Budget(ModelBudget(1000, 100.0), ModelBudget(10, 1.0)),
    call_time_out_seconds=30,
    completeness_floor=0.9,
    min_test_groups=3,
    max_prompt_chars=20,
    retries=1,
)


class PricedByTheByte:
    """A model that is never called, at a hundredth of a cent per byte sent."""

    def worst_case_usd(self, request: ModelRequest) -> float:
        sent = (request.instruction or "") + request.input_text
        return len(sent.encode()) * 0.0001

    def __call__(self, request: ModelRequest) -> ModelReply:
        raise AssertionError("the check calls no model")


MODELS = ModelCalls(task=PricedByTheByte(), rewrite=PricedByTheByte())


def check(
    run_dir: Path,
    settings: RunSettings = SETTINGS,
    splits: Splits = SPLITS,
    prompt: str = PROMPT,
) -> None:
    check_settings_before_run(settings, splits, EXAMPLES, prompt, TASK, MODELS, run_dir)


def with_task_budget(calls: int, usd: float) -> RunSettings:
    budget = replace(SETTINGS.budget, task_model=ModelBudget(calls, usd))
    return replace(SETTINGS, budget=budget)


def test_a_run_that_is_set_right_may_start_in_a_folder_not_made_yet(
    tmp_path: Path,
) -> None:
    check(tmp_path / "run")


def test_a_test_split_that_was_scored_is_refused(tmp_path: Path) -> None:
    with pytest.raises(SettingsError, match="scored by run run-1"):
        check(tmp_path, splits=replace(SPLITS, test_scored_by="run-1"))


def test_a_test_split_with_too_few_groups_is_refused(tmp_path: Path) -> None:
    with pytest.raises(SettingsError, match="has 3 groups, and min_test_groups is 4"):
        check(tmp_path, replace(SETTINGS, min_test_groups=4))


def test_a_hand_written_prompt_longer_than_the_longest_accepted_is_refused(
    tmp_path: Path,
) -> None:
    check(tmp_path, prompt="x" * 20)
    with pytest.raises(SettingsError, match="has 21 characters"):
        check(tmp_path, prompt="x" * 21)


@pytest.mark.parametrize("name", ["run.json", "record.json", "report.md", "reads"])
def test_a_folder_that_holds_an_earlier_run_is_refused(tmp_path: Path, name: str) -> None:
    (tmp_path / name).touch()

    with pytest.raises(SettingsError, match=f"holds {name}"):
        check(tmp_path)


def test_a_budget_that_covers_only_part_of_the_test_and_one_validation_read_is_refused(
    tmp_path: Path,
) -> None:
    # Two attempts each. Test: three inputs of 18 bytes, after 9 and after 80 bytes.
    # Validation: two inputs of 36 bytes after 9 bytes.
    calls = 2 * (2 * 3 + 2)
    usd = 2 * (3 * (9 + 18) + 3 * (80 + 18) + 2 * (9 + 36)) / 10_000

    check(tmp_path, with_task_budget(calls, usd + 0.00001))
    with pytest.raises(SettingsError, match="can take 16 calls"):
        check(tmp_path, with_task_budget(calls - 1, usd + 0.00001))
    with pytest.raises(SettingsError, match="the task model's budget"):
        check(tmp_path, with_task_budget(calls, usd - 0.0001))


def test_a_budget_the_calls_fit_exactly_is_not_refused_over_a_rounding_error(
    tmp_path: Path,
) -> None:
    class OnePriceACall(PricedByTheByte):
        def worst_case_usd(self, request: ModelRequest) -> float:
            return 0.058823529411764705  # 17 calls come to just under a dollar

    ids = [str(n) for n in range(13)]
    examples = [Example(i, i, {"text": i}, "pass", None) for i in ids]
    splits = Splits((), tuple(ids[:9]), tuple(ids[9:]), "sha-1", 0, None)
    models = ModelCalls(task=OnePriceACall(), rewrite=OnePriceACall())
    settings = replace(with_task_budget(17, 1.0), retries=0)

    check_settings_before_run(
        settings, splits, examples, PROMPT, TASK, models, tmp_path / "run"
    )


@pytest.mark.parametrize("winner", ["w" * 20, "\N{GRINNING FACE}" * 20])
def test_the_held_back_share_covers_every_attempt_on_a_winner_of_the_longest_length(
    winner: str,
) -> None:
    held_back = held_back_for_test(SETTINGS, SPLITS, EXAMPLES, PROMPT, TASK, MODELS)
    meter = Meter(held_back)

    for prompt in (PROMPT, winner):
        for example in EXAMPLES[3:]:
            request = ModelRequest(prompt, TASK.render_input(example.input))
            for _ in range(1 + SETTINGS.retries):
                assert meter.reserve(MODELS.task.worst_case_usd(request))
    assert meter.spent().calls == held_back.calls


@pytest.mark.parametrize("usd_per_byte", [0.1 / 3, 0.2 / 7, 0.7 / 11, 1.1 / 13])
def test_the_held_back_share_is_not_rounded_below_the_calls_it_is_for(
    usd_per_byte: float,
) -> None:
    class UnevenlyPriced(PricedByTheByte):
        def worst_case_usd(self, request: ModelRequest) -> float:
            return super().worst_case_usd(request) * usd_per_byte

    model = UnevenlyPriced()
    models = ModelCalls(task=model, rewrite=model)
    settings = [replace(SETTINGS, max_prompt_chars=chars) for chars in range(10, 60)]
    for longest in settings:
        held_back = held_back_for_test(longest, SPLITS, EXAMPLES, PROMPT, TASK, models)
        meter = Meter(held_back)
        for prompt in (PROMPT, "\U0010ffff" * longest.max_prompt_chars):
            for example in EXAMPLES[3:]:
                request = ModelRequest(prompt, TASK.render_input(example.input))
                for _ in range(1 + SETTINGS.retries):
                    assert meter.reserve(model.worst_case_usd(request))


@pytest.mark.parametrize(
    "changed",
    [
        {"rule": AcceptanceRule(min_gain=-0.1)},
        {"completeness_floor": 90},
        {"task_model": replace(MODEL, usd_per_million_input_tokens=-1.0)},
        {"rewrite_model": replace(MODEL, max_output_tokens=0)},
        {"min_test_groups": 1},
        {"retries": -1},
        {"seed": -1},
        {"call_time_out_seconds": 0},
        {"call_time_out_seconds": float("inf")},
        {"budget": Budget(ModelBudget(1000, float("inf")), ModelBudget(10, 1.0))},
        {"budget": Budget(ModelBudget(1000, 100.0), ModelBudget(-1, 1.0))},
    ],
)
def test_a_setting_out_of_its_range_is_refused(
    tmp_path: Path, changed: dict[str, Any]
) -> None:
    with pytest.raises(SettingsError, match=r" is "):
        check(tmp_path, replace(SETTINGS, **changed))
