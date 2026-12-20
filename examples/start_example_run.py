"""What the three examples share: their splits, and the models that answer."""

import os
from collections.abc import Mapping
from dataclasses import replace
from datetime import datetime
from pathlib import Path

from prompt_optimization.call_model_with_openai import openai_model_call
from prompt_optimization.load_examples import load_examples, sha256_of_file
from prompt_optimization.optimize_prompt import OptimizationResult
from prompt_optimization.run_settings import ModelSettings, RunSettings
from prompt_optimization.split_examples import (
    SplitFractions,
    save_splits,
    split_examples_by_group,
)
from prompt_optimization.swap_points import ModelCalls

_FRACTIONS = SplitFractions(train=0.4, validation=0.3, test=0.3)


def make_splits_if_absent(examples_path: Path, splits_path: Path, seed: int) -> None:
    """Split the examples by group the first time, and keep those splits after that."""
    if splits_path.exists():
        return
    splits = split_examples_by_group(
        load_examples(examples_path), _FRACTIONS, seed, sha256_of_file(examples_path)
    )
    splits_path.parent.mkdir(parents=True, exist_ok=True)
    save_splits(splits, splits_path)


def choose_models(
    settings: RunSettings, scripted: ModelCalls
) -> tuple[RunSettings, ModelCalls]:
    """Take the models named in the environment, or the scripted ones with no endpoint.

    With `OPENAI_BASE_URL` set, the SDK needs `OPENAI_API_KEY`, and each model needs its
    name and its two prices, since the budget in dollars rests on them. One that is
    missing ends the run before any call.
    """
    if not os.environ.get("OPENAI_BASE_URL"):
        return settings, scripted
    task_model = _named_in(os.environ, "TASK_MODEL", settings.task_model)
    rewrite_model = _named_in(os.environ, "REWRITE_MODEL", settings.rewrite_model)
    return (
        replace(settings, task_model=task_model, rewrite_model=rewrite_model),
        ModelCalls(
            task=openai_model_call(task_model), rewrite=openai_model_call(rewrite_model)
        ),
    )


def new_run_dir(output_dir: Path) -> Path:
    """Name the folder of a run by the time it starts."""
    return output_dir / f"run-{datetime.now():%Y-%m-%d-%H%M%S}"


def print_result(result: OptimizationResult) -> None:
    """Say which models answered, how the run ended and where its report is."""
    print(f"Task model: {', '.join(result.record.task_model_versions) or 'no reply'}")
    print(f"Verdict: {result.verdict.replace('_', ' ')}")
    print(f"Report: {result.report_path}")


def _named_in(
    environment: Mapping[str, str], prefix: str, settings: ModelSettings
) -> ModelSettings:
    input_price = f"{prefix}_USD_PER_MILLION_INPUT_TOKENS"
    output_price = f"{prefix}_USD_PER_MILLION_OUTPUT_TOKENS"
    missing = [n for n in (prefix, input_price, output_price) if not environment.get(n)]
    if missing:
        raise ValueError(f"OPENAI_BASE_URL is set, but not {', '.join(missing)}")
    return replace(
        settings,
        name=environment[prefix],
        usd_per_million_input_tokens=float(environment[input_price]),
        usd_per_million_output_tokens=float(environment[output_price]),
    )
