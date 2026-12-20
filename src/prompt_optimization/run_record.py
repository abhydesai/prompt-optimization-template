"""The record of a run: every prompt measured, the decisions, the test and the spend."""

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from eval_harness.run_read import ReadReport  # noqa: TID251
from eval_harness.save_read_report import read_report_to_json  # noqa: TID251

from prompt_optimization.accept_candidates import Decision
from prompt_optimization.compare_on_test import TestComparison
from prompt_optimization.run_settings import ModelBudget

_FILE_NAME = "record.json"


@dataclass(frozen=True)
class CandidateRecord:
    """One prompt of a run, with what it scored, what it cost and what became of it."""

    prompt_id: str
    prompt: str
    parent_id: str | None  # none for the hand-written prompt
    order: int
    train_examples_measured: int
    train_mean_score: float | None
    validation_metric: float | None
    validation_completeness: float | None
    task_calls: int
    task_usd: float
    rewrite_usd: float
    decision: Decision
    is_winner: bool


@dataclass(frozen=True)
class RunRecord:
    """What a run found and spent."""

    run_id: str
    candidates: tuple[CandidateRecord, ...]
    min_gain: float
    test: TestComparison
    search_ended: str
    task_model_spent: ModelBudget
    rewrite_model_spent: ModelBudget
    rewrite_calls_failed: int  # that ended in an error
    task_model_name: str  # as set
    rewrite_model_name: str
    task_model_versions: tuple[str, ...]  # as the replies gave them
    rewrite_model_versions: tuple[str, ...]


def save_run_record(record: RunRecord, run_dir: Path) -> None:
    """Write the record to a new file. One that is there is never overwritten."""
    text = json.dumps(asdict(record), ensure_ascii=False, indent=2, allow_nan=False)
    with (run_dir / _FILE_NAME).open("x", encoding="utf-8") as file:
        file.write(text + "\n")


def save_test_read(report: ReadReport, path: Path) -> None:
    """Write one test read as the harness's JSON, making its folder if there is none."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(read_report_to_json(report), encoding="utf-8")


def load_run_record(run_dir: Path) -> RunRecord:
    """Read back a record that `save_run_record` wrote.

    The file is trusted to be what that function wrote. It does not try to cover a file
    edited by hand: one that lacks a field ends in the error Python raises for it.
    """
    saved = json.loads((run_dir / _FILE_NAME).read_text(encoding="utf-8"))
    fields: dict[str, Any] = {
        **saved,
        "candidates": tuple(map(_candidate_from, saved["candidates"])),
        "test": TestComparison(**saved["test"]),
        "task_model_spent": ModelBudget(**saved["task_model_spent"]),
        "rewrite_model_spent": ModelBudget(**saved["rewrite_model_spent"]),
        "task_model_versions": tuple(saved["task_model_versions"]),
        "rewrite_model_versions": tuple(saved["rewrite_model_versions"]),
    }
    return RunRecord(**fields)


def _candidate_from(saved: dict[str, Any]) -> CandidateRecord:
    fields: dict[str, Any] = {**saved, "decision": Decision(**saved["decision"])}
    return CandidateRecord(**fields)
