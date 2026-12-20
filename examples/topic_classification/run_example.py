"""Runs the topic classification from start to end.

From the project's folder: `uv run python -m examples.topic_classification.run_example`.
With the models named in `.env`, put `--env-file .env` after `uv run`.
"""

from pathlib import Path

from examples.start_example_run import (
    choose_models,
    make_splits_if_absent,
    new_run_dir,
    print_result,
)
from examples.topic_classification.scripted_replies import scripted_models
from examples.topic_classification.task import TASK
from prompt_optimization.optimize_prompt import OptimizationResult, optimize_prompt
from prompt_optimization.run_settings import (
    AcceptanceRule,
    Budget,
    ModelBudget,
    ModelSettings,
    RunSettings,
)

FOLDER = Path(__file__).parent
EXAMPLES_PATH = FOLDER / "examples.jsonl"
HAND_WRITTEN_PROMPT = (FOLDER / "hand_written_prompt.txt").read_text("utf-8").strip()

# `choose_models` puts the names and prices in the environment in place of these. The
# scripted models bill by the character and read no prices.
SETTINGS = RunSettings(
    task_model=ModelSettings("scripted", 0.0, 1000, 0.0, 0.0),
    rewrite_model=ModelSettings("scripted", 1.0, 4000, 0.0, 0.0),
    rule=AcceptanceRule(min_gain=0.05),  # in accuracy
    budget=Budget(task_model=ModelBudget(250, 0.5), rewrite_model=ModelBudget(10, 0.5)),
    call_time_out_seconds=60,
    completeness_floor=0.8,
    min_test_groups=5,
    max_prompt_chars=2000,
)


def run_example(output_dir: Path) -> OptimizationResult:
    """Run once. The splits stay in `output_dir`, so their test split is used once."""
    splits_path = output_dir / "splits.json"
    make_splits_if_absent(EXAMPLES_PATH, splits_path, SETTINGS.seed)
    settings, models = choose_models(SETTINGS, scripted_models())
    return optimize_prompt(
        TASK,
        HAND_WRITTEN_PROMPT,
        EXAMPLES_PATH,
        splits_path,
        settings,
        models,
        new_run_dir(output_dir),
    )


if __name__ == "__main__":
    print_result(run_example(Path("runs/topic_classification")))
