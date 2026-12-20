"""What the library relies on in the pinned evaluation harness."""

from collections.abc import Callable

from eval_harness.eval_definition import (
    Case,
    Estimate,
    Eval,
    Finding,
    Here,
    Metric,
    ResponseSpec,
    WrongShape,
    one_observation_per_case_per_run,
)
from eval_harness.measurement_states import Outcome, ResponseState
from eval_harness.run_read import ReadReport, run_read
from eval_harness.swap_points import ReadSettings

CASE_IDS = ("first", "second", "third", "fourth")


def read_number(returned: object) -> Finding:
    text = str(returned)
    return Here(int(text)) if text.isdigit() else WrongShape("not a number")


def read_of_numbers(
    system: Callable[[Case], object],
    retries: int = 0,
    should_stop: Callable[[], bool] = lambda: False,
) -> ReadReport:
    """One read over four cases, whose metric is the count of the Complete ones."""
    metric = Metric(
        name="count",
        plan_observations=one_observation_per_case_per_run(["output"]),
        completeness_floor=0.5,
        calculate=lambda complete: Estimate(float(len(complete))),
    )
    evaluation = Eval(
        name="numbers",
        cases=tuple(Case(id=case_id, input=case_id, expected=1) for case_id in CASE_IDS),
        runs=1,
        responses=(ResponseSpec("output", read_number),),
        process_completed=lambda returned: True,
        metrics=(metric,),
    )
    settings = ReadSettings(time_out_seconds=30, retries=retries)
    return run_read(evaluation, system, settings, should_stop)


def states_by_case(report: ReadReport) -> dict[str, ResponseState]:
    return {
        address.case_id: response.state for address, response in report.responses.items()
    }


def test_a_read_counts_readable_replies_and_leaves_out_the_failures() -> None:
    def system(case: Case) -> object:
        if case.id == "third":
            raise ConnectionError("made up")
        return {"first": "1", "second": "one", "fourth": "4"}[case.id]

    report = read_of_numbers(system)

    assert states_by_case(report) == {
        "first": ResponseState.SUCCEEDED,
        "second": ResponseState.MALFORMED,
        "third": ResponseState.ERRORED,
        "fourth": ResponseState.SUCCEEDED,
    }
    (metric_report,) = report.metric_reports
    assert metric_report.outcome is Outcome.EVALUABLE
    assert metric_report.number == 2.0
    assert metric_report.completeness == 0.5


def test_a_malformed_response_is_retried_and_the_last_attempt_counts() -> None:
    sent: list[str] = []

    def system(case: Case) -> object:
        sent.append(case.id)
        return "one" if sent == ["first"] else "1"

    report = read_of_numbers(system, retries=1)

    assert set(states_by_case(report).values()) == {ResponseState.SUCCEEDED}
    assert sent == ["first", *CASE_IDS]


def test_cases_after_a_stop_are_not_reached_and_leave_the_metric_with_no_number() -> None:
    sent: list[str] = []

    def system(case: Case) -> object:
        sent.append(case.id)
        return "1"

    report = read_of_numbers(system, should_stop=lambda: len(sent) == 1)

    assert sent == ["first"]
    assert states_by_case(report) == {
        "first": ResponseState.SUCCEEDED,
        "second": ResponseState.NOT_REACHED,
        "third": ResponseState.NOT_REACHED,
        "fourth": ResponseState.NOT_REACHED,
    }
    (metric_report,) = report.metric_reports
    assert metric_report.outcome is Outcome.INELIGIBLE
    assert metric_report.number is None


def test_the_system_under_test_is_not_given_the_label() -> None:
    labels_sent: list[object] = []

    def system(case: Case) -> object:
        labels_sent.append(case.expected)
        return "1"

    read_of_numbers(system)

    assert labels_sent == [None] * len(CASE_IDS)
