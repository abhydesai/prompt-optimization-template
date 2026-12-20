"""Metrics over (label, output) pairs. Higher is better for each."""

from collections.abc import Callable

from sklearn.metrics import cohen_kappa_score

from prompt_optimization.task_definition import JsonValue, Pairs


def cohen_kappa(pairs: Pairs) -> float:
    """Give the agreement of outputs with labels beyond what chance would give.

    It is for pairs where `kappa_has_number` is true. The values are of one type, such as
    all strings, as scikit-learn asks.
    """
    labels, outputs = zip(*pairs, strict=True)
    return float(cohen_kappa_score(labels, outputs))


def kappa_has_number(pairs: Pairs) -> bool:
    """Say whether the labels take two values or more. With one, kappa says nothing."""
    return any(label != pairs[0][0] for label, _ in pairs)


def negative_mean_squared_error(pairs: Pairs) -> float:
    """Give the mean squared error below zero, so that fewer errors are higher."""
    return 0.0 - _mean(
        [(_number(output) - _number(label)) ** 2 for label, output in pairs]
    )


def mean_score_with(
    score_example: Callable[[JsonValue, JsonValue], float],
) -> Callable[[Pairs], float]:
    """Build the metric that is the mean of the task's own score per example."""
    return lambda pairs: _mean([score_example(output, label) for label, output in pairs])


def _mean(values: list[float]) -> float:
    return sum(values) / len(values)


def _number(value: JsonValue) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise TypeError(f"a squared error needs numbers, not {value!r}")
    return value
