"""One prompt measured on a set of examples, through one read of the evaluation harness."""

import hashlib
import json
import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from typing import Literal, cast

from eval_harness.eval_definition import (  # noqa: TID251
    Bar,
    Calculate,
    Case,
    Compared,
    Criterion,
    Direction,
    Estimate,
    Eval,
    Finding,
    Here,
    Metric,
    NotHere,
    ResponseSpec,
    WrongShape,
    one_observation_per_case_per_run,
)
from eval_harness.measurement_states import (  # noqa: TID251
    Observation,
    ResponseAddress,
    ResponseState,
)
from eval_harness.run_read import ReadReport, run_read  # noqa: TID251
from eval_harness.swap_points import ReadSettings  # noqa: TID251

from prompt_optimization.meter_spend import Meter, stop_when_budget_cannot_cover
from prompt_optimization.run_settings import exact_usd
from prompt_optimization.swap_points import ModelCall, ModelReply, ModelRequest
from prompt_optimization.task_definition import (
    Example,
    ExampleResult,
    JsonValue,
    MetricDefinition,
    Pairs,
    TaskDefinition,
    Unreadable,
)

_RESPONSE = "output"
_ONE_RUN = 1


@dataclass(frozen=True)
class Measurement:
    """What one prompt gave on some examples."""

    prompt_id: str
    results: tuple[ExampleResult, ...]  # one per example, Not reached included


@dataclass(frozen=True)
class SplitMeasurement:
    """One prompt measured on a whole split, with the number the harness reports."""

    measurement: Measurement
    metric: float | None  # none unless the outcome is Evaluable
    completeness: float
    outcome: str  # the harness's outcome, such as "Ineligible"
    read: ReadReport


def prompt_id_of(prompt: str) -> str:
    """Name a prompt by the first 12 hex characters of its text's SHA-256."""
    return hashlib.sha256(prompt.encode()).hexdigest()[:12]


def scores_for_search(
    measurement: Measurement, example_ids: Sequence[str]
) -> tuple[float, ...]:
    """Give each example its score, and 0 to one that did not count."""
    scores = {result.example_id: result.score for result in measurement.results}
    return tuple(scores[example_id] or 0.0 for example_id in example_ids)


def as_harness_calculation(metric: MetricDefinition) -> Calculate:
    """Wrap the task's metric as the harness's calculation over Complete observations.

    A metric that gives no finite number raises, which ends the read: the task's
    `has_number` should have said so, and a saved read cannot hold such a number.
    """

    def calculate(complete: Sequence[Observation]) -> Estimate:
        number = float(metric.compute(_pairs_of(complete)))
        if not math.isfinite(number):
            raise ValueError(f"the metric {metric.name!r} gave {number}")
        return Estimate(number)

    return calculate


class PromptMeasurer:
    """Measures prompts for one run, and sends each prompt and example pair once.

    A model error, a time-out, an unreadable reply and a spent budget become states of
    the results. An error raised by the task's own functions ends the read and the run:
    it is a defect in the task, and no state is made up for it.
    """

    def __init__(
        self,
        task: TaskDefinition,
        examples_by_id: Mapping[str, Example],
        model_call: ModelCall,
        meter: Meter,
        time_out_seconds: float,
        retries: int,
        completeness_floor: float,
        measurements_path: Path,
    ) -> None:
        self._task = task
        self._examples_by_id = examples_by_id
        self._model_call = model_call
        self._meter = meter
        self._read_settings = ReadSettings(time_out_seconds, retries)
        self._completeness_floor = completeness_floor
        self._measurements_path = measurements_path
        self._results: dict[tuple[str, str], ExampleResult] = {}  # by prompt, example
        self._splits: dict[tuple[str, str, tuple[str, ...]], SplitMeasurement] = {}

    def measure_batch(self, prompt: str, example_ids: Sequence[str]) -> Measurement:
        """Measure a training batch, sending only the pairs not measured before.

        The results are in the order of the ids. An id given twice has one result.
        """
        prompt_id = prompt_id_of(prompt)
        distinct_ids = tuple(dict.fromkeys(example_ids))
        new_ids = [i for i in distinct_ids if (prompt_id, i) not in self._results]
        if new_ids:
            self._read(prompt, "train", new_ids)
        return self._measurement(prompt_id, distinct_ids)

    def measure_split(
        self, prompt: str, split: Literal["dev", "test"], example_ids: Sequence[str]
    ) -> SplitMeasurement:
        """Measure the whole of a split in one read, or give the one measured before."""
        prompt_id = prompt_id_of(prompt)
        key = (prompt_id, split, tuple(example_ids))
        if key in self._splits:
            return self._splits[key]
        if any((prompt_id, example_id) in self._results for example_id in example_ids):
            raise ValueError(
                f"part of the {split} split was measured before for the prompt "
                f"{prompt_id}; a split is measured whole, in one order"
            )
        read = self._read(prompt, split, example_ids)
        (metric_report,) = read.metric_reports
        self._splits[key] = SplitMeasurement(
            measurement=self._measurement(prompt_id, example_ids),
            metric=metric_report.number,
            completeness=metric_report.completeness,
            outcome=metric_report.outcome.value,
            read=read,
        )
        return self._splits[key]

    def _measurement(self, prompt_id: str, example_ids: Sequence[str]) -> Measurement:
        results = tuple(self._results[prompt_id, i] for i in example_ids)
        return Measurement(prompt_id, results)

    def _read(self, prompt: str, split: str, example_ids: Sequence[str]) -> ReadReport:
        """Run one harness read, and keep and save its results."""
        examples = [self._examples_by_id[example_id] for example_id in example_ids]
        calls = _MeteredCalls(
            self._model_call,
            self._meter,
            {
                example.id: ModelRequest(prompt, self._task.render_input(example.input))
                for example in examples
            },
            attempts_per_example=1 + self._read_settings.retries,
        )
        read = run_read(
            self._eval_of(examples, calls),
            calls.send,
            self._read_settings,
            stop_when_budget_cannot_cover(self._meter, calls.next_worst_case_usd),
        )
        prompt_id = prompt_id_of(prompt)
        with self._measurements_path.open("a", encoding="utf-8") as lines:
            for example in examples:
                result, problem = self._result_of(example, read, calls)
                self._results[prompt_id, example.id] = result
                line = {
                    "prompt_id": prompt_id,
                    "split": split,
                    "example_id": example.id,
                    "state": result.state,
                    "problem": problem,
                    "raw_output": result.raw_output,
                    "score": result.score,
                    "usd": result.usd,
                }
                lines.write(json.dumps(line) + "\n")
        return read

    def _eval_of(self, examples: Sequence[Example], calls: "_MeteredCalls") -> Eval:
        def read_reply(returned: object) -> Finding:
            if not isinstance(returned, ModelReply):
                return NotHere()  # the meter refused the call
            output = self._task.parse_output(returned.text)
            if isinstance(output, Unreadable):
                return WrongShape(output.reason)
            calls.note_that_the_reply_was_read()
            return Here(_as_plain_json(output))

        metric = self._task.metric
        return Eval(
            name=self._task.name,
            cases=tuple(Case(e.id, e.id, expected=e.label) for e in examples),
            runs=_ONE_RUN,
            responses=(ResponseSpec(_RESPONSE, read_reply),),
            process_completed=lambda returned: isinstance(returned, ModelReply),
            metrics=(
                Metric(
                    name=metric.name,
                    plan_observations=one_observation_per_case_per_run([_RESPONSE]),
                    completeness_floor=self._completeness_floor,
                    calculate=as_harness_calculation(metric),
                    bar=_bar_that_asks_for_a_number(metric),
                ),
            ),
        )

    def _result_of(
        self, example: Example, read: ReadReport, calls: "_MeteredCalls"
    ) -> tuple[ExampleResult, str | None]:
        """Give an example's result, and what went wrong if it does not count."""
        response = read.responses[ResponseAddress(_ONE_RUN, example.id, _RESPONSE)]
        output: JsonValue = None
        raw_output: str | None = None
        score: float | None = None
        problem = response.kind
        if response.state in (ResponseState.SUCCEEDED, ResponseState.MALFORMED):
            raw_output = calls.last_text_of(example.id)
        if response.state is ResponseState.ERRORED:
            problem = calls.last_error_of(example.id)
        if response.state is ResponseState.SUCCEEDED:
            output = cast(JsonValue, response.value)  # what the task's parser gave
            score = float(self._task.score_example(output, example.label))
            if not 0 <= score <= 1:
                raise ValueError(
                    f"score_example gave {score} for the example {example.id!r}; "
                    "a score is from 0 to 1"
                )
        result = ExampleResult(
            example_id=example.id,
            state=response.state.value,
            raw_output=raw_output,
            output=output,
            score=score,
            usd=calls.usd_of(example.id),
        )
        return result, problem


class _MeteredCalls:
    """The system under test of one read: model calls that the meter allows.

    It keeps each reply's text, error and bill, since the harness keeps a value only for
    a reply that was read. A call that times out runs on in its own thread, so what each
    attempt brings is kept apart: a late reply never takes the place of a later one.
    """

    def __init__(
        self,
        model_call: ModelCall,
        meter: Meter,
        requests: Mapping[str, ModelRequest],
        attempts_per_example: int,
    ) -> None:
        self._model_call = model_call
        self._meter = meter
        self._requests = requests
        self._attempts_per_example = attempts_per_example
        self._worst_cases = {
            example_id: model_call.worst_case_usd(request)
            for example_id, request in requests.items()
        }
        self._not_started = list(requests)
        self._current: str | None = None
        self._reply_was_read = False
        self._bills: dict[str, list[float]] = {example_id: [] for example_id in requests}
        # By example and attempt. An attempt that brought nothing has none.
        self._texts: dict[tuple[str, int], str] = {}
        self._errors: dict[tuple[str, int], str] = {}

    def next_worst_case_usd(self) -> float:
        """Give the worst case of the attempt the harness is asking about.

        The harness asks before a case and before a retry, and does not say which. A
        retry follows an attempt that was not read, while the example has attempts left.
        """
        current = self._current
        if (
            current is not None
            and not self._reply_was_read
            and len(self._bills[current]) < self._attempts_per_example
        ):
            return self._worst_cases[current]
        return self._worst_cases[self._not_started[0]]

    def note_that_the_reply_was_read(self) -> None:
        """Take note that the current example needs no retry."""
        self._reply_was_read = True

    def send(self, case: Case) -> ModelReply | None:
        """Reserve the worst case, call the model and settle; none if it does not fit.

        A call that raises keeps its reservation, since it may have been billed.
        """
        if case.id != self._current:
            self._current = case.id
            self._not_started.remove(case.id)
        self._reply_was_read = False
        worst_case = self._worst_cases[case.id]
        bills = self._bills[case.id]
        attempt = len(bills)
        if not self._meter.reserve(worst_case):
            return None
        bills.append(worst_case)
        try:
            reply = self._model_call(self._requests[case.id])
            self._meter.settle(worst_case, reply.usd)
        except Exception as error:
            self._errors[case.id, attempt] = f"{type(error).__name__}: {error}"
            raise
        bills[attempt] = reply.usd
        self._texts[case.id, attempt] = reply.text
        return reply

    def last_text_of(self, example_id: str) -> str | None:
        """Give the text of an example's last attempt, if it brought one."""
        return self._texts.get((example_id, len(self._bills[example_id]) - 1))

    def last_error_of(self, example_id: str) -> str | None:
        """Give the error of an example's last attempt, if it raised one."""
        return self._errors.get((example_id, len(self._bills[example_id]) - 1))

    def usd_of(self, example_id: str) -> float:
        """Add up an example's attempts, one with no bill at its worst case."""
        return float(sum(map(exact_usd, self._bills[example_id]), Fraction(0)))


def _as_plain_json(output: JsonValue) -> JsonValue:
    """Give the output as it reads back from JSON, which is all a saved read can hold.

    A member of a text enum becomes plain text, and a tuple a list. An output that JSON
    cannot hold raises here, at the first reply, and not when the paid test is saved.
    """
    return json.loads(json.dumps(output, allow_nan=False))


def _pairs_of(complete: Sequence[Observation]) -> Pairs:
    """Give the (label, output) pair of each Complete observation, which holds one case."""
    pairs: list[tuple[JsonValue, JsonValue]] = []
    for observation in complete:
        (response,) = observation.responses.values()
        label = observation.expected[response.address.case_id]
        pairs.append((cast(JsonValue, label), cast(JsonValue, response.value)))
    return pairs


def _bar_that_asks_for_a_number(metric: MetricDefinition) -> Bar:
    """Make a read whose metric has no number Not qualified, as the harness does.

    The harness holds such a condition on a bar, and a bar has a target. This one is met
    by every number: the acceptance rule compares two prompts, and no target is set.
    """
    has_number: Callable[[Sequence[Observation]], bool] = lambda complete: (
        metric.has_number(_pairs_of(complete))
    )
    return Bar(
        target=-math.inf,
        compared=Compared.NUMBER,
        direction=Direction.AT_OR_ABOVE,
        words_when_met="no target is set",
        words_when_not_met="no target is set",
        criteria=(Criterion("the metric has a number for these pairs", has_number),),
    )
