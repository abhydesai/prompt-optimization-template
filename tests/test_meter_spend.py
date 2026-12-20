"""Rules 21 to 24 on the meter alone: no call passes a cap or the held-back share."""

import random
import threading
from collections.abc import Callable

import pytest

from prompt_optimization.meter_spend import Meter, stop_when_budget_cannot_cover
from prompt_optimization.run_settings import ModelBudget


@pytest.mark.parametrize("seed", range(20))
def test_spend_never_passes_a_cap_or_reaches_into_the_held_back_share(seed: int) -> None:
    chance = random.Random(seed)
    cap = ModelBudget(chance.randint(5, 60), chance.uniform(0.1, 2))
    held_back = ModelBudget(chance.randint(0, 5), cap.usd * chance.uniform(0, 0.5))
    meter = Meter(cap, held_back)

    refused = 0
    for _ in range(100):
        worst_case = chance.uniform(0, 0.1)
        if not meter.reserve(worst_case):
            refused += 1
        elif chance.random() < 0.8:  # the others never bring a bill
            meter.settle(worst_case, worst_case * chance.random())
        spent = meter.spent()
        assert spent.calls <= cap.calls - held_back.calls
        assert spent.usd <= cap.usd - held_back.usd + 1e-12
    assert refused


def test_calls_that_add_up_to_the_cap_as_written_all_fit() -> None:
    meter = Meter(ModelBudget(10, 0.3))

    assert [meter.reserve(0.1) for _ in range(4)] == [True, True, True, False]
    assert meter.spent() == ModelBudget(3, 0.3)


def test_a_call_past_the_number_of_calls_is_refused_though_the_dollars_last() -> None:
    meter = Meter(ModelBudget(1, 5.0))

    assert meter.reserve(0.1)
    assert not meter.reserve(0.1)
    assert meter.spent() == ModelBudget(1, 0.1)


@pytest.mark.parametrize("ask", [Meter.can_cover, Meter.reserve])
def test_a_meter_remembers_a_refusal_after_a_smaller_call_fits(
    ask: Callable[[Meter, float], bool],
) -> None:
    meter = Meter(ModelBudget(5, 1.0))

    assert ask(meter, 0.5)
    assert not meter.has_refused()
    assert not ask(meter, 2.0)
    assert ask(meter, 0.1)
    assert meter.has_refused()


def test_the_held_back_share_can_be_spent_once_it_is_released() -> None:
    meter = Meter(ModelBudget(3, 3.0), held_back=ModelBudget(2, 2.0))

    assert meter.reserve(1.0)
    assert not meter.reserve(0.0)
    meter.release_held_back()
    assert [meter.reserve(1.0) for _ in range(3)] == [True, True, False]


def test_a_bill_below_the_worst_case_gives_back_the_rest() -> None:
    meter = Meter(ModelBudget(5, 1.0))

    assert meter.reserve(0.9)
    assert not meter.reserve(0.5)
    meter.settle(0.9, 0.2)
    assert meter.reserve(0.8)
    assert meter.spent() == ModelBudget(2, 1.0)


def test_a_call_with_no_bill_keeps_its_reservation_until_a_late_reply_settles() -> None:
    meter = Meter(ModelBudget(5, 1.0))
    meter.reserve(0.6)
    meter.reserve(0.4)
    meter.settle(0.4, 0.1)

    assert meter.spent() == ModelBudget(2, 0.7)
    assert meter.reserve(0.3)
    meter.settle(0.6, 0.6)
    assert meter.spent() == ModelBudget(3, 1.0)


def test_calls_from_several_threads_stay_under_the_caps() -> None:
    meter = Meter(ModelBudget(100, 1.0))
    together = threading.Barrier(8)
    reserved: list[bool] = []

    def call_often() -> None:
        together.wait()
        for _ in range(50):
            if meter.reserve(0.1):
                reserved.append(True)
                meter.settle(0.1, 0.02)

    callers = [threading.Thread(target=call_often) for _ in range(8)]
    for caller in callers:
        caller.start()
    for caller in callers:
        caller.join()

    spent = meter.spent()
    assert spent.calls == len(reserved)
    assert spent.usd == pytest.approx(0.02 * len(reserved))
    assert spent.usd <= 1.0
    assert not meter.reserve(0.1)


def test_a_read_stops_at_the_first_call_the_budget_cannot_cover() -> None:
    meter = Meter(ModelBudget(5, 1.0))
    worst_cases = iter([0.7, 0.3, 0.4])
    should_stop = stop_when_budget_cannot_cover(meter, lambda: next(worst_cases))

    assert not should_stop()
    meter.reserve(0.7)
    assert not should_stop()
    assert should_stop()
    assert meter.spent() == ModelBudget(1, 0.7)
