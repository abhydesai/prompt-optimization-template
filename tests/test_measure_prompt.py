"""Rules 14 to 17 and 41, and the meter and the retries inside one harness read."""

import json
import math
from collections.abc import Callable, Sequence
from dataclasses import replace
from enum import StrEnum
from pathlib import Path
from threading import Event, Thread

import pytest
from eval_harness.eval_definition import Case
from eval_harness.save_read_report import read_report_to_json

from examples.scripted_models import USD_PER_CHARACTER, ScriptedModel
from prompt_optimization.aggregate_metrics import cohen_kappa, kappa_has_number
from prompt_optimization.measure_prompt import (
    PromptMeasurer,
    _MeteredCalls,
    prompt_id_of,
    scores_for_search,
)
from prompt_optimization.meter_spend import Meter
from prompt_optimization.run_record import save_test_read
from prompt_optimization.run_settings import ModelBudget
from prompt_optimization.swap_points import ModelCall, ModelReply, ModelRequest
from prompt_optimization.task_definition import (
    Example,
    JsonValue,
    MetricDefinition,
    Pairs,
    TaskDefinition,
    Unreadable,
    feedback_from_label_and_comment,
)

PROMPT = "Say pass or fail."
KAPPA = MetricDefinition("kappa", cohen_kappa, kappa_has_number)


def read_verdict(reply: str) -> JsonValue | Unreadable:
    return reply if reply in ("pass", "fail") else Unreadable("not a verdict")


def same(output: JsonValue, label: JsonValue) -> float:
    return float(output == label)


def task_with(
    metric: MetricDefinition = KAPPA,
    score_example: Callable[[JsonValue, JsonValue], float] = same,
) -> TaskDefinition:
    return TaskDefinition(
        name="verdicts",
        render_input=lambda fields: str(fields["text"]),
        parse_output=read_verdict,
        score_example=score_example,
        metric=metric,
        write_feedback=feedback_from_label_and_comment,
    )


def labelled(*labels: str) -> dict[str, Example]:
    """Examples named a, b, c and so on, each with its name as its text."""
    ids = "abcdefgh"[: len(labels)]
    return {
        i: Example(i, i, {"text": i}, label, None)
        for i, label in zip(ids, labels, strict=True)
    }


class Replies:
    """A scripted model that replies by the example's text, and notes what it was sent."""

    def __init__(self, **scripts: Sequence[str | Exception]) -> None:
        self.sent: list[str] = []
        self._left = {text: list(script) for text, script in scripts.items()}

    def __call__(self, request: ModelRequest) -> str:
        self.sent.append(request.input_text)
        left = self._left[request.input_text]
        reply = left.pop(0) if len(left) > 1 else left[0]
        if isinstance(reply, Exception):
            raise reply
        return reply

    def as_model(self) -> ScriptedModel:
        return ScriptedModel("made-up", self, longest_reply=10)


def measurer(
    examples: dict[str, Example],
    model: ModelCall,
    tmp_path: Path,
    task: TaskDefinition | None = None,
    budget: ModelBudget = ModelBudget(100, 1.0),  # noqa: B008 - frozen
    retries: int = 0,
    floor: float = 0.5,
    time_out_seconds: float = 30,
) -> PromptMeasurer:
    return PromptMeasurer(
        task or task_with(),
        examples,
        model,
        Meter(budget),
        time_out_seconds,
        retries,
        floor,
        tmp_path / "measurements.jsonl",
    )


def test_the_metric_is_the_task_s_own_over_the_examples_that_count(
    tmp_path: Path,
) -> None:
    replies = Replies(a=["pass"], b=["pass"], c=["fail"], d=["hm"], e=[OSError("down")])
    examples = labelled("pass", "fail", "fail", "fail", "pass")

    split = measurer(examples, replies.as_model(), tmp_path).measure_split(
        PROMPT, "validation", list(examples)
    )

    counted = [("pass", "pass"), ("fail", "pass"), ("fail", "fail")]
    assert split.metric == split.read.metric_reports[0].number == cohen_kappa(counted)
    assert split.completeness == 0.6
    assert split.outcome == "Evaluable"
    assert [r.state for r in split.measurement.results] == [
        "Succeeded",
        "Succeeded",
        "Succeeded",
        "Malformed",
        "Errored",
    ]


def test_only_a_succeeded_response_is_scored_and_the_search_gets_0_for_the_rest(
    tmp_path: Path,
) -> None:
    scored: list[JsonValue] = []

    def score(output: JsonValue, label: JsonValue) -> float:
        scored.append(output)
        return 0.75

    replies = Replies(a=["pass"], b=["hm"], c=[OSError("down")])
    examples = labelled("pass", "fail", "fail")

    measurement = measurer(
        examples, replies.as_model(), tmp_path, task_with(score_example=score)
    ).measure_batch(PROMPT, ["a", "b", "c"])

    assert scored == ["pass"]
    first, unread, errored = measurement.results
    assert (first.output, first.score) == ("pass", 0.75)
    assert (unread.raw_output, unread.output, unread.score) == ("hm", None, None)
    assert (errored.raw_output, errored.output, errored.score) == (None, None, None)
    assert scores_for_search(measurement, ["c", "a", "b"]) == (0.0, 0.75, 0.0)


@pytest.mark.parametrize("score", [1.5, -0.1, math.nan])
def test_a_score_that_is_not_from_0_to_1_is_refused(tmp_path: Path, score: float) -> None:
    task = task_with(score_example=lambda output, label: score)
    model = Replies(a=["pass"]).as_model()

    with pytest.raises(ValueError, match="a score is from 0 to 1"):
        measurer(labelled("pass"), model, tmp_path, task).measure_batch(PROMPT, ["a"])


def test_below_the_completeness_floor_there_is_no_metric(tmp_path: Path) -> None:
    replies = Replies(a=["pass"], b=["fail"], c=["hm"])
    examples = labelled("pass", "fail", "fail")

    split = measurer(examples, replies.as_model(), tmp_path, floor=0.7).measure_split(
        PROMPT, "validation", list(examples)
    )

    assert (split.metric, split.outcome) == (None, "Ineligible")
    assert split.completeness == pytest.approx(2 / 3)


def test_a_metric_with_no_number_for_the_pairs_gives_none_and_a_read_that_saves(
    tmp_path: Path,
) -> None:
    replies = Replies(a=["pass"], b=["fail"])
    examples = labelled("pass", "pass")

    split = measurer(examples, replies.as_model(), tmp_path).measure_split(
        PROMPT, "test", list(examples)
    )

    assert (split.metric, split.outcome) == (None, "Not qualified")
    assert split.completeness == 1.0
    saved_read = tmp_path / "reads" / "winner_test.json"
    save_test_read(split.read, saved_read)
    assert saved_read.read_text(encoding="utf-8") == read_report_to_json(split.read)


def test_an_output_of_an_enum_is_kept_as_text_and_one_json_cannot_hold_is_refused(
    tmp_path: Path,
) -> None:
    class Verdict(StrEnum):
        PASS = "pass"
        FAIL = "fail"

    examples = labelled("pass", "fail")
    model = Replies(a=["pass"], b=["fail"]).as_model()

    split = measurer(
        examples, model, tmp_path, replace(task_with(), parse_output=Verdict)
    ).measure_split(PROMPT, "test", list(examples))

    assert split.metric == 1.0
    assert json.loads(read_report_to_json(split.read))
    with pytest.raises(ValueError, match="not JSON compliant"):
        measurer(
            examples,
            model,
            tmp_path,
            replace(task_with(), parse_output=lambda _: math.nan),
        ).measure_batch(PROMPT, ["a"])


def test_a_metric_that_gives_nan_where_it_claims_a_number_is_refused(
    tmp_path: Path,
) -> None:
    def broken(pairs: Pairs) -> float:
        return math.nan

    task = task_with(MetricDefinition("broken", broken))
    model = Replies(a=["pass"]).as_model()

    with pytest.raises(ValueError, match="'broken' gave nan"):
        measurer(labelled("pass"), model, tmp_path, task).measure_split(
            PROMPT, "validation", ["a"]
        )


def test_a_prompt_and_example_pair_is_sent_once(tmp_path: Path) -> None:
    replies = Replies(a=["pass"], b=["hm"], c=["fail"], d=["fail"])
    examples = labelled("pass", "fail", "fail", "pass")
    measure = measurer(examples, replies.as_model(), tmp_path)

    first = measure.measure_batch(PROMPT, ["a", "b"])
    second = measure.measure_batch(PROMPT, ["b", "c", "b"])
    split = measure.measure_split(PROMPT, "validation", ["d"])

    assert replies.sent == ["a", "b", "c", "d"]
    assert second.results[0] == first.results[1]
    assert [result.example_id for result in second.results] == ["b", "c"]
    assert measure.measure_split(PROMPT, "validation", ["d"]) is split
    measure.measure_batch(PROMPT + " Be strict.", ["a"])
    assert replies.sent == ["a", "b", "c", "d", "a"]


def test_a_split_measured_in_part_before_is_refused_and_sends_nothing(
    tmp_path: Path,
) -> None:
    replies = Replies(a=["pass"], b=["fail"])
    measure = measurer(labelled("pass", "fail"), replies.as_model(), tmp_path)
    measure.measure_split(PROMPT, "validation", ["a"])

    with pytest.raises(ValueError, match="a split is measured whole"):
        measure.measure_split(PROMPT, "validation", ["a", "b"])
    with pytest.raises(ValueError, match="part of the test split was measured before"):
        measure.measure_split(PROMPT, "test", ["a"])
    assert replies.sent == ["a"]


def test_a_retry_replaces_the_reply_and_both_attempts_are_billed(tmp_path: Path) -> None:
    replies = Replies(a=["hm", "pass"], b=[OSError("down"), "hm"])
    examples = labelled("pass", "fail")

    measurement = measurer(
        examples, replies.as_model(), tmp_path, retries=1
    ).measure_batch(PROMPT, ["a", "b"])

    a, b = measurement.results
    assert (a.state, a.raw_output) == ("Succeeded", "pass")
    assert (b.state, b.raw_output) == ("Malformed", "hm")
    sent = len(PROMPT) + 1
    assert a.usd == pytest.approx((2 * sent + 2 + 4) * USD_PER_CHARACTER)
    # The first attempt on b brought no bill, so it stands at its worst case.
    assert b.usd == pytest.approx((2 * sent + 10 + 2) * USD_PER_CHARACTER)


def test_examples_the_budget_cannot_cover_are_not_reached_and_count_against_the_floor(
    tmp_path: Path,
) -> None:
    replies = Replies(a=["pass"], b=["fail"], c=["fail"])
    examples = labelled("pass", "fail", "fail")
    measure = measurer(examples, replies.as_model(), tmp_path, budget=ModelBudget(1, 1.0))

    split = measure.measure_split(PROMPT, "validation", list(examples))

    assert replies.sent == ["a"]
    assert [r.state for r in split.measurement.results] == [
        "Succeeded",
        "Not reached",
        "Not reached",
    ]
    assert (split.metric, split.completeness) == (None, pytest.approx(1 / 3))
    assert split.measurement.results[1].usd == 0


@pytest.mark.parametrize("texts", [("long" * 50, "b"), ("a", "long" * 50)])
def test_a_budget_of_every_attempt_s_worst_case_sends_every_attempt(
    tmp_path: Path, texts: tuple[str, str]
) -> None:
    examples = {text: Example(text, text, {"text": text}, "pass", None) for text in texts}
    sent: list[str] = []

    def always_unreadable_at_full_length(request: ModelRequest) -> str:
        sent.append(request.input_text)
        return "x" * 10

    model = ScriptedModel("made-up", always_unreadable_at_full_length, longest_reply=10)
    worst = [model.worst_case_usd(ModelRequest(PROMPT, text)) for text in texts]
    budget = ModelBudget(4, round(2 * sum(worst), 9))

    measurer(examples, model, tmp_path, budget=budget, retries=1).measure_batch(
        PROMPT, texts
    )

    assert sent == [texts[0], texts[0], texts[1], texts[1]]


def test_a_small_example_is_sent_after_a_large_one_that_would_no_longer_fit(
    tmp_path: Path,
) -> None:
    texts = ("long" * 50, "b")
    examples = {text: Example(text, text, {"text": text}, "pass", None) for text in texts}
    model = ScriptedModel("made-up", lambda request: "pass", longest_reply=10)
    worst = [model.worst_case_usd(ModelRequest(PROMPT, text)) for text in texts]
    budget = ModelBudget(10, round(sum(worst), 9))

    measurement = measurer(
        examples, model, tmp_path, budget=budget, retries=1
    ).measure_batch(PROMPT, texts)

    assert [result.state for result in measurement.results] == ["Succeeded"] * 2


class WaitsOnTheFirstCall:
    """A model whose first call goes on until it is let go, and whose others do not."""

    def __init__(self) -> None:
        self.started, self.let_go = Event(), Event()

    def worst_case_usd(self, request: ModelRequest) -> float:
        return 0.5

    def __call__(self, request: ModelRequest) -> ModelReply:
        if self.started.is_set():
            return ModelReply("pass", 0.1, "made-up")
        self.started.set()
        self.let_go.wait()
        return ModelReply("late", 0.2, "made-up")


def test_a_call_that_times_out_is_not_returned_and_stands_at_its_worst_case(
    tmp_path: Path,
) -> None:
    model = WaitsOnTheFirstCall()
    measure = measurer(labelled("pass"), model, tmp_path, time_out_seconds=0.01)

    (result,) = measure.measure_batch(PROMPT, ["a"]).results
    model.let_go.set()

    assert (result.state, result.raw_output, result.usd) == ("Not returned", None, 0.5)


def test_a_late_reply_settles_its_own_attempt_and_leaves_the_retry_s_text() -> None:
    model = WaitsOnTheFirstCall()
    meter = Meter(ModelBudget(2, 1.0))
    calls = _MeteredCalls(model, meter, {"a": ModelRequest(PROMPT, "a")}, 2)
    timed_out = Thread(target=calls.send, args=[Case("a", "a")])
    timed_out.start()
    model.started.wait()

    calls.send(Case("a", "a"))
    model.let_go.set()
    timed_out.join()

    assert calls.last_text_of("a") == "pass"
    assert calls.usd_of("a") == meter.spent().usd == 0.3


def test_each_result_is_a_line_that_says_why_it_does_not_count(tmp_path: Path) -> None:
    replies = Replies(a=["pass"], b=["hm"], c=[OSError("down")])
    examples = labelled("pass", "fail", "fail")
    measure = measurer(examples, replies.as_model(), tmp_path)

    measure.measure_batch(PROMPT, ["a", "b"])
    measure.measure_split(PROMPT, "validation", ["c"])

    text = (tmp_path / "measurements.jsonl").read_text(encoding="utf-8")
    lines = [json.loads(line) for line in text.splitlines()]
    assert {line["prompt_id"] for line in lines} == {prompt_id_of(PROMPT)}
    shown = ("example_id", "split", "state", "problem", "raw_output", "score")
    assert [tuple(line[name] for name in shown) for line in lines] == [
        ("a", "train", "Succeeded", None, "pass", 1.0),
        ("b", "train", "Malformed", "not a verdict", "hm", None),
        ("c", "validation", "Errored", "OSError: down", None, None),
    ]
