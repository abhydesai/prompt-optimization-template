"""Runs the pass or fail judge from start to end.

From the project's folder: `uv run python -m examples.pass_fail_judge.run_example`.
With the models named in `.env`, put `--env-file .env` after `uv run`.
"""

from pathlib import Path

from examples.pass_fail_judge.scripted_replies import scripted_models
from examples.pass_fail_judge.task import build_task
from examples.start_example_run import (
    choose_models,
    make_splits_if_absent,
    new_run_dir,
    print_result,
)
from prompt_optimization.load_examples import load_examples, sha256_of_file
from prompt_optimization.optimize_prompt import OptimizationResult, optimize_prompt
from prompt_optimization.run_settings import (
    AcceptanceRule,
    Budget,
    ModelBudget,
    ModelSettings,
    RunSettings,
)
from prompt_optimization.split_examples import load_splits
from prompt_optimization.task_definition import JsonValue

FOLDER = Path(__file__).parent
EXAMPLES_PATH = FOLDER / "examples.jsonl"
HAND_WRITTEN_PROMPT = (FOLDER / "hand_written_prompt.txt").read_text("utf-8").strip()

# `choose_models` puts the names and prices in the environment in place of these. The
# scripted models bill by the character and read no prices.
SETTINGS = RunSettings(
    task_model=ModelSettings("scripted", 0.0, 1000, 0.0, 0.0),
    rewrite_model=ModelSettings("scripted", 1.0, 4000, 0.0, 0.0),
    rule=AcceptanceRule(min_gain=0.1),  # in kappa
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
        build_task(train_labels(splits_path)),
        HAND_WRITTEN_PROMPT,
        EXAMPLES_PATH,
        splits_path,
        settings,
        models,
        new_run_dir(output_dir),
    )


def train_labels(splits_path: Path) -> list[JsonValue]:
    """Give the labels of the training split, which the task's score is weighted by."""
    examples = load_examples(EXAMPLES_PATH)
    splits = load_splits(splits_path, examples, sha256_of_file(EXAMPLES_PATH))
    return [example.label for example in examples if example.id in splits.train]


if __name__ == "__main__":
    print_result(run_example(Path("runs/pass_fail_judge")))
