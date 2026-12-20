"""Metrics over (label, output) pairs. Higher is better for each."""

import math
from collections.abc import Callable
from statistics import mean

from sklearn.metrics import cohen_kappa_score

from prompt_optimization.task_definition import JsonValue, Pairs


def cohen_kappa(pairs: Pairs) -> float:
    """Give the agreement of outputs with labels beyond what chance would give.

    It is for pairs where `kappa_has_number` is true. The values are classes: all strings,
    or all whole numbers. scikit-learn refuses others, such as a score of 3.5.
    """
    labels, outputs = zip(*pairs, strict=True)
    return float(cohen_kappa_score(labels, outputs))


def kappa_has_number(pairs: Pairs) -> bool:
    """Say whether the labels take two values or more. With one, kappa says nothing."""
    return any(label != pairs[0][0] for label, _ in pairs)


def negative_mean_squared_error(pairs: Pairs) -> float:
    """Give the mean squared error below zero, so that fewer errors are higher.

    It raises for a value that is not a finite number, so the task's parser gives
    `Unreadable` for a reply such as "nan".
    """
    return 0.0 - mean(
        [(_number(output) - _number(label)) ** 2 for label, output in pairs]
    )


def mean_score_with(
    score_example: Callable[[JsonValue, JsonValue], float],
) -> Callable[[Pairs], float]:
    """Build the metric that is the mean of the task's own score per example."""
    return lambda pairs: mean([score_example(output, label) for label, output in pairs])


def _number(value: JsonValue) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise TypeError(f"a squared error needs numbers, not {value!r}")
    if not math.isfinite(value):
        raise ValueError(f"a squared error needs finite numbers, not {value!r}")
    return value
