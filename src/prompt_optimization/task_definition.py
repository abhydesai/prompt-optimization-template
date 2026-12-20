"""What the developer supplies: the examples' shape, the task and its metric."""

import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

type JsonValue = None | bool | int | float | str | list[JsonValue] | dict[str, JsonValue]


@dataclass(frozen=True)
class Example:
    """One labelled example. Examples of one group are never in two splits."""

    id: str
    group: str
    input: Mapping[str, JsonValue]
    label: JsonValue
    label_comment: str | None


@dataclass(frozen=True)
class Unreadable:
    """What a parser returns for a reply it cannot read."""

    reason: str


@dataclass(frozen=True)
class ExampleResult:
    """What one prompt gave on one example."""

    example_id: str
    state: str  # the harness's response state, such as "Malformed"
    raw_output: str | None
    output: JsonValue | None  # set only when the state is Succeeded
    score: float | None  # set only when the state is Succeeded
    usd: float


@dataclass(frozen=True)
class Measurement:
    """What one prompt gave on some examples."""

    prompt_id: str
    results: tuple[ExampleResult, ...]  # one per example, Not reached included


# (label, output), of the examples that count
type Pairs = Sequence[tuple[JsonValue, JsonValue]]


def _always_has_number(pairs: Pairs) -> bool:
    return True


def _as_it_is(value: float) -> float:
    return value


@dataclass(frozen=True)
class MetricDefinition:
    """The number a prompt is judged by. Higher is better."""

    name: str
    compute: Callable[[Pairs], float]
    has_number: Callable[[Pairs], bool] = _always_has_number
    shown_as: Callable[[float], float] = _as_it_is  # for the report


@dataclass(frozen=True)
class TaskDefinition:
    """The swap point for a task: how it is asked, read, scored and measured."""

    name: str
    render_input: Callable[[Mapping[str, JsonValue]], str]
    parse_output: Callable[[str], JsonValue | Unreadable]
    score_example: Callable[[JsonValue, JsonValue], float]  # (output, label); 0 to 1
    metric: MetricDefinition
    write_feedback: Callable[[Example, ExampleResult], str]


def feedback_from_label_and_comment(example: Example, result: ExampleResult) -> str:
    """Tell the rewriting model the label, what was read, and the labeller's comment."""
    lines = [f"The right output is {_as_json(example.label)}."]
    if result.score is not None:
        lines.append(
            f"The output read from the reply is {_as_json(result.output)}. "
            f"Its score is {result.score:g} on a scale from 0 to 1."
        )
    elif result.raw_output is not None:
        lines.append("The reply could not be read as an output.")
    else:
        lines.append("No reply came back.")
    if example.label_comment is not None:
        lines.append(f"The labeller's comment: {example.label_comment}")
    return "\n".join(lines)


def _as_json(value: JsonValue) -> str:
    return json.dumps(value, ensure_ascii=False)
