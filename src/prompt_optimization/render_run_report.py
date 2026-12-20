"""The record of a run as a Markdown report, for the person who decides on the prompt."""

import re
from difflib import unified_diff

from prompt_optimization.accept_candidates import ROUNDING, ReasonCode
from prompt_optimization.run_record import CandidateRecord, RunRecord
from prompt_optimization.run_settings import ModelBudget
from prompt_optimization.task_definition import MetricDefinition, TaskDefinition

_NONE = "none"
_REASONS: dict[ReasonCode, str] = {
    "hand_written": "the prompt the run started from",
    "accepted": "accepted: the largest gain on validation of those that may win",
    "gain_below_minimum": (
        "the gain on validation is below the smallest gain, or not above zero"
    ),
    "below_winner": (
        "another rewrite has a larger gain on validation, or the same and came first"
    ),
    "too_long": "longer than the longest prompt the run accepts",
    "no_baseline": "the hand-written prompt has no validation metric to compare with",
    "search_dropped": "dropped by the search before it was measured on validation",
    "not_measured": "its validation measurement has no number",
}


def render_run_report(
    record: RunRecord, hand_written_prompt: str, task: TaskDefinition
) -> str:
    """Write the report: the verdict and the test first, then the prompt and the rest."""
    (winner,) = (candidate for candidate in record.candidates if candidate.is_winner)
    sections = [
        f"# Prompt optimization report: {task.name}",
        f"Run `{record.run_id}`.",
        *_verdict_and_test(record, task.metric),
        *_proposed_prompt(winner.prompt, hand_written_prompt),
        *_candidates(record, task.metric),
        *_spend(record),
    ]
    return "\n\n".join(sections) + "\n"


def _verdict_and_test(record: RunRecord, metric: MetricDefinition) -> list[str]:
    test = record.test
    sections = [
        "## Verdict",
        f"**{test.verdict.replace('_', ' ').capitalize()}**: {test.reason}.",
    ]
    if test.verdict == "no_rewrite_accepted":
        if record.candidates[0].validation_metric is None:
            sections.append(
                "The hand-written prompt has no metric on validation, so there was "
                "nothing to compare a rewrite with. Too few of its examples count, for "
                "reasons held in `measurements.jsonl`, or the metric has no number for "
                "those that do."
            )
        return [
            *sections,
            f"The smallest gain set before the run: {_number(record.min_gain)}.",
        ]
    interval = (
        _NONE
        if test.interval_low is None or test.interval_high is None
        else f"{_signed(test.interval_low)} to {_signed(test.interval_high)}"
    )
    return [
        *sections,
        "## The test",
        _table(
            ["On the test split", "Hand-written prompt", "Proposed prompt"],
            [
                metric.name,
                _shown(test.hand_written_metric, metric),
                _shown(test.winner_metric, metric),
            ],
            [
                "Completeness",
                _share(test.hand_written_completeness),
                _share(test.winner_completeness),
            ],
            [
                "Examples that do not count",
                str(test.hand_written_not_counted),
                str(test.winner_not_counted),
            ],
        ),
        _table(
            ["Difference", "95% interval", "Smallest gain set", "Examples", "Groups"],
            [
                _signed(test.difference),
                interval,
                _number(record.min_gain),
                str(test.examples),
                str(test.groups),
            ],
        ),
        (
            "The difference is the proposed prompt less the hand-written one, over the "
            "examples that count for both, so it can differ from the two numbers above it. "
            "It is in the units in which the run compares prompts, where higher is better. "
            "The smallest gain is the one a rewrite needed on validation, in the same "
            "units."
        ),
    ]


def _proposed_prompt(proposed: str, hand_written: str) -> list[str]:
    heading = "## The proposed prompt"
    if proposed == hand_written:
        return [heading, "The hand-written prompt is kept:", _fenced(proposed, "text")]
    diff = unified_diff(
        hand_written.split("\n"),
        proposed.split("\n"),
        "hand-written",
        "proposed",
        lineterm="",
    )
    return [
        heading,
        _fenced(proposed, "text"),
        "Its changes from the hand-written prompt:",
        _fenced("\n".join(diff), "diff"),
    ]


def _candidates(record: RunRecord, metric: MetricDefinition) -> list[str]:
    return [
        "## The candidates",
        _table(
            [
                "Order",
                "Prompt",
                "Rewritten from",
                f"{metric.name} on validation",
                "Completeness on validation",
                "Gain",
                "Dollars",
                "Decision",
            ],
            *(_candidate_row(candidate, metric) for candidate in record.candidates),
        ),
        (
            "The texts of all of them are in `record.json`. The gain is over the hand-written "
            "prompt, in the units in which the run compares prompts."
        ),
    ]


def _candidate_row(candidate: CandidateRecord, metric: MetricDefinition) -> list[str]:
    return [
        str(candidate.order),
        f"`{candidate.prompt_id}`",
        _NONE if candidate.parent_id is None else f"`{candidate.parent_id}`",
        _shown(candidate.validation_metric, metric),
        _share(candidate.validation_completeness),
        _signed(candidate.decision.gain),
        _dollars(candidate.task_usd + candidate.rewrite_usd),
        _REASONS[candidate.decision.reason],
    ]


def _spend(record: RunRecord) -> list[str]:
    search_ended = f"How the search ended: {record.search_ended.replace('_', ' ')}."
    if record.rewrite_calls_failed:
        search_ended += (
            f" Of the {record.rewrite_model_spent.calls} calls to the rewriting model, "
            f"{record.rewrite_calls_failed} ended in an error; the search's log is in "
            "`search/`."
        )
    return [
        "## The models and the spend",
        _table(
            ["Model", "Name set", "Versions that replied", "Calls", "Dollars"],
            _model_row(
                "Task model",
                record.task_model_name,
                record.task_model_versions,
                record.task_model_spent,
            ),
            _model_row(
                "Rewriting model",
                record.rewrite_model_name,
                record.rewrite_model_versions,
                record.rewrite_model_spent,
            ),
        ),
        search_ended,
    ]


def _model_row(
    role: str, name: str, versions: tuple[str, ...], spent: ModelBudget
) -> list[str]:
    replied = ", ".join(f"`{version}`" for version in versions) or _NONE
    return [role, f"`{name}`", replied, str(spent.calls), _dollars(spent.usd)]


def _table(heading: list[str], *rows: list[str]) -> str:
    """Lay out a table. A `|` in a cell, as a metric's name may hold, is escaped."""
    lines = [heading, ["---"] * len(heading), *rows]
    return "\n".join(
        f"| {' | '.join(cell.replace('|', r'\|') for cell in line)} |" for line in lines
    )


def _fenced(text: str, language: str) -> str:
    """Put a text in a fence longer than any run of backticks in it."""
    longest_run = max(map(len, re.findall("`+", text)), default=0)
    fence = "`" * max(3, longest_run + 1)
    return f"{fence}{language}\n{text}\n{fence}"


def _shown(value: float | None, metric: MetricDefinition) -> str:
    return _NONE if value is None else _number(metric.shown_as(value))


def _signed(value: float | None) -> str:
    return _NONE if value is None else _digits(value, "+", 6)


def _number(value: float) -> str:
    return _digits(value, "", 4)


def _digits(value: float, sign: str, digits: int) -> str:
    """Write a number, as zero if the run reads it as zero.

    A metric gets four digits. A difference gets six, so that a gain just short of the
    smallest one does not look equal to it. A large number keeps a decimal, so that two
    that differ by a few units do not look the same.
    """
    if abs(value) <= ROUNDING:
        value = 0.0
    return f"{value:{sign}.{digits}g}" if abs(value) < 1000 else f"{value:{sign}.1f}"


def _share(value: float | None) -> str:
    return _NONE if value is None else f"{value:.1%}"


def _dollars(usd: float) -> str:
    return f"{usd:.4f}"
