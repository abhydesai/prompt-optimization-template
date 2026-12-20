"""The pass or fail judge: agreement with reviewers' verdicts, measured by kappa."""

from collections import Counter
from collections.abc import Callable, Mapping, Sequence

from prompt_optimization.aggregate_metrics import cohen_kappa, kappa_has_number
from prompt_optimization.task_definition import (
    JsonValue,
    MetricDefinition,
    TaskDefinition,
    Unreadable,
    feedback_from_label_and_comment,
)

VERDICTS = ("pass", "fail")


def build_task(train_labels: Sequence[JsonValue]) -> TaskDefinition:
    """Build the task, with each score weighted by the label shares of the train split."""
    return TaskDefinition(
        name="pass or fail judge",
        render_input=render_input,
        parse_output=parse_verdict,
        score_example=score_weighted_by_label(train_labels),
        metric=MetricDefinition("kappa", cohen_kappa, has_number=kappa_has_number),
        write_feedback=feedback_from_label_and_comment,
    )


def render_input(fields: Mapping[str, JsonValue]) -> str:
    """Write the request. It asks for the format, so that no rewrite can lose it."""
    return (
        f"Question: {fields['question']}\n"
        f"Answer: {fields['answer']}\n\n"
        "Reply with one word: pass or fail."
    )


def parse_verdict(reply: str) -> JsonValue | Unreadable:
    """Read a reply of one word, whatever its case, with marks around it or none.

    A reply in another form is unreadable, and is not searched for a verdict.
    """
    word = reply.strip().strip(".*\"'").lower()
    return word if word in VERDICTS else Unreadable("the reply is not pass or fail")


def score_weighted_by_label(
    train_labels: Sequence[JsonValue],
) -> Callable[[JsonValue, JsonValue], float]:
    """Let the right answers on each label add up to the same, however rare the label.

    A right answer scores 1 on the rarer label, and the rarer label's share over its own
    on the other. With one label only, there is nothing to weigh, and it raises.
    """
    counts = Counter(train_labels)
    if counts.keys() != set(VERDICTS):
        raise ValueError("the training split needs both labels, pass and fail")
    weights = {label: min(counts.values()) / count for label, count in counts.items()}
    return lambda output, label: weights[label] if output == label else 0.0
