"""The three examples: whole runs, rules 18 and 19, and the models they choose."""

from collections.abc import Callable
from pathlib import Path

import pytest

from examples.pass_fail_judge import run_example as pass_fail_run
from examples.pass_fail_judge import task as pass_fail
from examples.score_judge import run_example as score_run
from examples.score_judge import task as score
from examples.start_example_run import choose_models
from examples.topic_classification import run_example as topic_run
from examples.topic_classification import task as topic
from prompt_optimization.optimize_prompt import OptimizationResult
from prompt_optimization.run_record import load_run_record
from prompt_optimization.run_settings import SettingsError
from prompt_optimization.split_examples import read_splits
from prompt_optimization.task_definition import JsonValue, TaskDefinition, Unreadable

IN_THE_ENVIRONMENT = {
    "OPENAI_BASE_URL": "http://localhost:1/v1",
    "OPENAI_API_KEY": "made-up",
    "TASK_MODEL": "small",
    "TASK_MODEL_USD_PER_MILLION_INPUT_TOKENS": "0.1",
    "TASK_MODEL_USD_PER_MILLION_OUTPUT_TOKENS": "0.4",
    "REWRITE_MODEL": "large",
    "REWRITE_MODEL_USD_PER_MILLION_INPUT_TOKENS": "2",
    "REWRITE_MODEL_USD_PER_MILLION_OUTPUT_TOKENS": "8",
}


@pytest.mark.parametrize(
    ("run_example", "verdict"),
    [
        (pass_fail_run.run_example, "improved"),
        (score_run.run_example, "improved"),
        (topic_run.run_example, "inconclusive"),
    ],
)
def test_each_example_runs_from_start_to_end_once_on_its_test_split(
    tmp_path: Path, run_example: Callable[[Path], OptimizationResult], verdict: str
) -> None:
    result = run_example(tmp_path)

    run_dir = result.report_path.parent
    assert result.verdict == verdict
    assert load_run_record(run_dir) == result.record
    assert {c.decision.reason for c in result.record.candidates} > {"accepted"}
    with pytest.raises(SettingsError, match="the test split was scored"):
        run_example(tmp_path)


# Rule 18
@pytest.mark.parametrize(
    ("task", "values"),
    [
        (pass_fail.build_task(["pass", "pass", "fail"]), pass_fail.VERDICTS),
        (score.TASK, (1, 2, 3, 4, 5)),
        (topic.TASK, topic.TOPICS),
    ],
)
def test_a_score_is_from_zero_to_one_and_highest_for_the_label(
    task: TaskDefinition, values: tuple[JsonValue, ...]
) -> None:
    for label in values:
        scores = {output: task.score_example(output, label) for output in values}

        assert all(0 <= score <= 1 for score in scores.values())
        assert max(scores, key=lambda output: scores[output]) == label


# Rule 19
def test_the_mean_score_of_the_pass_or_fail_example_follows_balanced_accuracy(
    tmp_path: Path,
) -> None:
    pass_fail_run.run_example(tmp_path)
    labels = pass_fail_run.train_labels(tmp_path / "splits.json")
    score_example = pass_fail.score_weighted_by_label(labels)
    # Right on every second example of each label, and on every example labelled pass.
    outputs_right = [n % 2 == 0 or label == "pass" for n, label in enumerate(labels)]

    scores = [
        score_example(label if right else "neither", label)
        for label, right in zip(labels, outputs_right, strict=True)
    ]

    shares_right = [
        sum(r for r, of in zip(outputs_right, labels, strict=True) if of == label)
        / labels.count(label)
        for label in pass_fail.VERDICTS
    ]
    rarer_share = min(labels.count(v) for v in pass_fail.VERDICTS) / len(labels)
    assert len(labels) == len(read_splits(tmp_path / "splits.json").train)
    assert shares_right[0] != shares_right[1]
    assert sum(scores) / len(scores) == pytest.approx(
        sum(shares_right) / 2 * 2 * rarer_share
    )


def test_a_training_split_with_one_label_cannot_weigh_the_score() -> None:
    with pytest.raises(ValueError, match="needs both labels"):
        pass_fail.score_weighted_by_label(["pass", "pass"])


@pytest.mark.parametrize(
    ("parse", "reply", "output"),
    [
        (pass_fail.parse_verdict, "**Pass**\n", "pass"),
        (pass_fail.parse_verdict, "This is not a pass", None),
        (score.parse_score, "4.", 4),
        (score.parse_score, "6", None),
        (score.parse_score, "3.5", None),
        (score.parse_score, ".5", None),
        (score.parse_score, "**4**.", 4),
        (topic.parse_topic, " Billing.", "billing"),
        (topic.parse_topic, "", None),
    ],
)
def test_a_reply_is_read_only_in_the_form_asked_for(
    parse: Callable[[str], JsonValue | Unreadable], reply: str, output: JsonValue
) -> None:
    read = parse(reply)

    assert isinstance(read, Unreadable) if output is None else read == output


def test_the_models_named_in_the_environment_take_the_place_of_the_scripted_ones(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    scripted = topic_run.scripted_models()
    assert choose_models(topic_run.SETTINGS, scripted) == (topic_run.SETTINGS, scripted)
    for name, value in IN_THE_ENVIRONMENT.items():
        monkeypatch.setenv(name, value)

    settings, models = choose_models(topic_run.SETTINGS, scripted)

    assert (settings.task_model.name, settings.rewrite_model.name) == ("small", "large")
    assert settings.task_model.usd_per_million_output_tokens == 0.4
    assert settings.rewrite_model.usd_per_million_input_tokens == 2
    assert models.task != scripted.task
    monkeypatch.delenv("REWRITE_MODEL_USD_PER_MILLION_INPUT_TOKENS")
    with pytest.raises(
        ValueError, match="not REWRITE_MODEL_USD_PER_MILLION_INPUT_TOKENS"
    ):
        choose_models(topic_run.SETTINGS, scripted)
