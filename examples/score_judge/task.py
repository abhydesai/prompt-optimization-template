"""The judge that scores 1 to 5: its squared error against reviewers' scores."""

from collections.abc import Mapping

from prompt_optimization.aggregate_metrics import negative_mean_squared_error
from prompt_optimization.task_definition import (
    JsonValue,
    MetricDefinition,
    TaskDefinition,
    Unreadable,
    feedback_from_label_and_comment,
)

_SCORES = {str(score): score for score in range(1, 6)}
_LARGEST_SQUARED_ERROR = 16  # between 1 and 5


def render_input(fields: Mapping[str, JsonValue]) -> str:
    """Write the request. It asks for the format, so that no rewrite can lose it."""
    return (
        f"Product: {fields['product']}\n"
        f"Description: {fields['description']}\n\n"
        "Reply with one whole number from 1 to 5."
    )


def parse_score(reply: str) -> JsonValue | Unreadable:
    """Read a reply of one whole number from 1 to 5, with marks around it or none.

    A reply in another form is unreadable, and is not searched for a score.
    """
    return _SCORES.get(
        reply.strip().strip("*\"'").removesuffix("."),
        Unreadable("the reply is not a whole number from 1 to 5"),
    )


def score_by_distance(output: JsonValue, label: JsonValue) -> float:
    """Give 1 for the reviewer's score, down to 0 for the other end of the scale."""
    return 1 + negative_mean_squared_error([(label, output)]) / _LARGEST_SQUARED_ERROR


TASK = TaskDefinition(
    name="judge that scores 1 to 5",
    render_input=render_input,
    parse_output=parse_score,
    score_example=score_by_distance,
    metric=MetricDefinition(
        "mean squared error",
        negative_mean_squared_error,
        shown_as=lambda negative: 0.0 - negative,
    ),
    write_feedback=feedback_from_label_and_comment,
)
