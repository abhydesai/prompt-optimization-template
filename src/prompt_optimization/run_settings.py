"""What is set before a run, and its check before any model call."""

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from threading import TIMEOUT_MAX

from prompt_optimization.split_examples import Splits
from prompt_optimization.swap_points import ModelCall, ModelCalls, ModelRequest
from prompt_optimization.task_definition import Example, TaskDefinition

# No character is longer than this one in UTF-8. By the contract of `worst_case_usd`, a
# prompt made of it has a worst case no lower than any other of at most its length.
_WIDEST_CHARACTER = "\U0010ffff"

# What a run writes to its folder. One that is there already would stop the run at the
# end, with the budget spent and the test split scored.
_WRITTEN_BY_A_RUN = (
    "run.json",
    "measurements.jsonl",
    "search",
    "reads",
    "record.json",
    "proposed_prompt.txt",
    "report.md",
)


@dataclass(frozen=True)
class ModelSettings:
    """One model: its name, how it is called and its prices."""

    name: str
    temperature: float
    max_output_tokens: int
    usd_per_million_input_tokens: float
    usd_per_million_output_tokens: float


@dataclass(frozen=True)
class ModelBudget:
    """A number of calls and of dollars, as a cap or as what was spent."""

    calls: int
    usd: float


@dataclass(frozen=True)
class Budget:
    """The caps of one run."""

    task_model: ModelBudget
    rewrite_model: ModelBudget


@dataclass(frozen=True)
class AcceptanceRule:
    """What a rewrite has to gain on validation to be accepted."""

    min_gain: float  # in the metric's units, zero or more


@dataclass(frozen=True)
class RunSettings:
    """Everything a run is told before it starts."""

    task_model: ModelSettings
    rewrite_model: ModelSettings
    rule: AcceptanceRule
    budget: Budget
    call_time_out_seconds: float  # for the task model; the rewriting one sets its own
    completeness_floor: float  # from 0 to 1: the share of examples that must count
    min_test_groups: int  # 2 or more
    max_prompt_chars: int  # the longest prompt the run accepts
    retries: int = 0
    seed: int = 0


class SettingsError(Exception):
    """A run that cannot start as it is set."""


def check_settings_before_run(
    settings: RunSettings,
    splits: Splits,
    examples: Sequence[Example],
    hand_written_prompt: str,
    task: TaskDefinition,
    models: ModelCalls,
    run_dir: Path,
) -> None:
    """Raise `SettingsError` if the run cannot start, before any model is called.

    The splits are ones `load_splits` gave, which has checked them against the examples.
    The check covers the settings a developer would get wrong by mistake. It does not try
    to cover every possible value.
    """
    _refuse_values_out_of_range(settings)
    if splits.test_scored_by is not None:
        raise SettingsError(
            f"the test split was scored by run {splits.test_scored_by}; "
            "add new examples with extend_splits"
        )
    by_id = {example.id: example for example in examples}
    groups = len({by_id[example_id].group for example_id in splits.test})
    if groups < settings.min_test_groups:
        raise SettingsError(
            f"the test split has {groups} groups, "
            f"and min_test_groups is {settings.min_test_groups}"
        )
    if len(hand_written_prompt) > settings.max_prompt_chars:
        raise SettingsError(
            f"the hand-written prompt has {len(hand_written_prompt)} characters, "
            f"and max_prompt_chars is {settings.max_prompt_chars}"
        )
    for name in _WRITTEN_BY_A_RUN:
        if (run_dir / name).exists():
            raise SettingsError(f"{run_dir} holds {name} of an earlier run")

    test = held_back_for_test(
        settings, splits, examples, hand_written_prompt, task, models
    )
    validation_calls, validation_usd = _worst_case_of_measuring(
        [hand_written_prompt],
        splits.validation,
        by_id,
        task,
        models.task,
        settings.retries,
    )
    cap = settings.budget.task_model
    calls = test.calls + validation_calls
    usd = exact_usd(test.usd) + validation_usd
    if calls > cap.calls or usd > exact_usd(cap.usd):
        raise SettingsError(
            f"the task model's budget is {cap.calls} calls and ${cap.usd}; the test and "
            f"one validation measurement can take {calls} calls and ${_rounded_up(usd)}"
        )


def held_back_for_test(
    settings: RunSettings,
    splits: Splits,
    examples: Sequence[Example],
    hand_written_prompt: str,
    task: TaskDefinition,
    models: ModelCalls,
) -> ModelBudget:
    """Give the most the test can cost, whichever prompt the search finds.

    The winner is not known yet, so it is taken to be the costliest prompt of
    `max_prompt_chars`.
    """
    calls, usd = _worst_case_of_measuring(
        [hand_written_prompt, _WIDEST_CHARACTER * settings.max_prompt_chars],
        splits.test,
        {example.id: example for example in examples},
        task,
        models.task,
        settings.retries,
    )
    return ModelBudget(calls, _rounded_up(usd))


def exact_usd(usd: float) -> Fraction:
    """Give the amount as it is written, so that three times 0.1 is 0.3."""
    return Fraction(str(usd))


def _worst_case_of_measuring(
    prompts: Sequence[str],
    example_ids: Sequence[str],
    examples_by_id: Mapping[str, Example],
    task: TaskDefinition,
    model_call: ModelCall,
    retries: int,
) -> tuple[int, Fraction]:
    """Add up every attempt on every example, each at its worst case."""
    inputs = [task.render_input(examples_by_id[i].input) for i in example_ids]
    once = sum(
        (
            exact_usd(model_call.worst_case_usd(ModelRequest(prompt, input_text)))
            for prompt in prompts
            for input_text in inputs
        ),
        Fraction(0),
    )
    attempts = 1 + retries
    return len(prompts) * len(inputs) * attempts, once * attempts


def _rounded_up(amount: Fraction) -> float:
    """Give the amount as a float that is not below it."""
    usd = float(amount)
    return usd if exact_usd(usd) >= amount else math.nextafter(usd, math.inf)


def _refuse_values_out_of_range(settings: RunSettings) -> None:
    budgets = (settings.budget.task_model, settings.budget.rewrite_model)
    models = (settings.task_model, settings.rewrite_model)
    prices = [
        price
        for model in models
        for price in (
            model.usd_per_million_input_tokens,
            model.usd_per_million_output_tokens,
        )
    ]
    in_range = {
        "a price is zero or more, and finite": all(0 <= p < math.inf for p in prices),
        "max_output_tokens is 1 or more": all(m.max_output_tokens >= 1 for m in models),
        "min_gain is zero or more": 0 <= settings.rule.min_gain < math.inf,
        "completeness_floor is from 0 to 1": 0 <= settings.completeness_floor <= 1,
        "min_test_groups is 2 or more": settings.min_test_groups >= 2,
        "retries is zero or more": settings.retries >= 0,
        "seed is zero or more": settings.seed >= 0,
        "call_time_out_seconds is above zero, and one a thread can wait": (
            0 < settings.call_time_out_seconds <= TIMEOUT_MAX
        ),
        "a budget is zero or more calls and dollars, and finite": all(
            budget.calls >= 0 and 0 <= budget.usd < math.inf for budget in budgets
        ),
    }
    for requirement, holds in in_range.items():
        if not holds:
            raise SettingsError(requirement)
