"""The classification task: the share of messages that get the right topic."""

from collections.abc import Mapping

from prompt_optimization.aggregate_metrics import mean_score_with
from prompt_optimization.task_definition import (
    JsonValue,
    MetricDefinition,
    TaskDefinition,
    Unreadable,
    feedback_from_label_and_comment,
)

TOPICS = ("account", "billing", "delivery", "returns")


def render_input(fields: Mapping[str, JsonValue]) -> str:
    """Write the request. It asks for the format, so that no rewrite can lose it."""
    return (
        f"Message: {fields['message']}\n\n"
        f"Reply with one of these words: {', '.join(TOPICS)}."
    )


def parse_topic(reply: str) -> JsonValue | Unreadable:
    """Read a reply of one topic, whatever its case, with marks around it or none.

    A reply in another form is unreadable, and is not searched for a topic.
    """
    word = reply.strip().strip(".*\"'").lower()
    return word if word in TOPICS else Unreadable("the reply is not one of the topics")


def score_exact_match(output: JsonValue, label: JsonValue) -> float:
    """Give 1 for the right topic, and 0 for another."""
    return float(output == label)


TASK = TaskDefinition(
    name="topic classification",
    render_input=render_input,
    parse_output=parse_topic,
    score_example=score_exact_match,
    metric=MetricDefinition("accuracy", mean_score_with(score_exact_match)),
    write_feedback=feedback_from_label_and_comment,
)
