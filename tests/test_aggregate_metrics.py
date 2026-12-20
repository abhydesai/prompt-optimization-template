"""Rules 20 and 42, and kappa against cases worked by hand."""

import pytest

from prompt_optimization.aggregate_metrics import (
    cohen_kappa,
    kappa_has_number,
    mean_score_with,
    negative_mean_squared_error,
)
from prompt_optimization.task_definition import JsonValue


def pairs_of(*counts: tuple[str, str, int]) -> list[tuple[JsonValue, JsonValue]]:
    """Each (label, output) pair, as many times as its count."""
    return [(label, output) for label, output, count in counts for _ in range(count)]


def test_kappa_is_the_agreement_beyond_chance() -> None:
    # 35 of 50 agree: 0.7. By chance 0.5 * 0.6 + 0.5 * 0.4 = 0.5. So (0.7 - 0.5) / 0.5.
    mixed = pairs_of(
        ("pass", "pass", 20),
        ("pass", "fail", 5),
        ("fail", "pass", 10),
        ("fail", "fail", 15),
    )

    assert cohen_kappa(mixed) == pytest.approx(0.4)


def test_kappa_is_zero_for_one_answer_to_everything_and_one_for_perfect_outputs() -> None:
    always_pass = pairs_of(("pass", "pass", 9), ("fail", "pass", 1))
    perfect = pairs_of(("pass", "pass", 9), ("fail", "fail", 1))

    assert cohen_kappa(always_pass) == 0.0
    assert cohen_kappa(perfect) == 1.0


def test_kappa_has_no_number_when_the_labels_are_all_one() -> None:
    assert not kappa_has_number([])
    assert not kappa_has_number(pairs_of(("pass", "pass", 3), ("pass", "fail", 2)))
    assert kappa_has_number(pairs_of(("pass", "pass", 3), ("fail", "pass", 1)))


def test_negative_mean_squared_error_is_zero_when_perfect_and_falls_with_the_error() -> (
    None
):
    assert negative_mean_squared_error([(1, 1), (5, 5)]) == 0
    assert negative_mean_squared_error([(1, 2), (5, 5)]) == -0.5
    assert negative_mean_squared_error([(1, 4), (5, 4.0)]) == -5.0


def test_a_squared_error_of_something_that_is_not_a_finite_number_is_refused() -> None:
    with pytest.raises(TypeError, match="needs numbers, not '4'"):
        negative_mean_squared_error([(4, "4")])
    with pytest.raises(ValueError, match="needs finite numbers, not nan"):
        negative_mean_squared_error([(4, float("nan"))])


def test_the_mean_score_gives_the_task_s_score_the_output_first() -> None:
    def half_for_an_unsure_output(output: JsonValue, label: JsonValue) -> float:
        return 0.5 if output == "unsure" else float(output == label)

    metric = mean_score_with(half_for_an_unsure_output)

    assert metric([("a", "a"), ("b", "unsure"), ("a", "b"), ("b", "b")]) == 0.625


def test_equal_scores_have_the_same_mean_however_many_they_are() -> None:
    metric = mean_score_with(lambda output, label: 0.1)

    assert metric([("a", "a")] * 3) == metric([("a", "a")] * 4) == 0.1
