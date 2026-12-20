"""One run: check, baseline, search, accept, test and save."""

import json
from collections import Counter, defaultdict
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from fractions import Fraction
from importlib.metadata import version
from pathlib import Path
from statistics import mean
from threading import Lock

from prompt_optimization.accept_candidates import (
    Decision,
    ValidationScore,
    accept_candidates,
    winner_of,
)
from prompt_optimization.compare_on_test import (
    TestComparison,
    Verdict,
    compare_on_test,
    no_test_was_run,
)
from prompt_optimization.load_examples import load_examples, sha256_of_file
from prompt_optimization.measure_prompt import (
    NOT_REACHED,
    PromptMeasurer,
    SplitMeasurement,
    prompt_id_of,
    scores_for_search,
)
from prompt_optimization.meter_spend import Meter
from prompt_optimization.render_run_report import render_run_report
from prompt_optimization.run_record import (
    CandidateRecord,
    RunRecord,
    save_run_record,
    save_test_read,
)
from prompt_optimization.run_settings import (
    RunSettings,
    check_settings_before_run,
    exact_usd,
    held_back_for_test,
)
from prompt_optimization.search_with_gepa import search_with_gepa
from prompt_optimization.split_examples import (
    Splits,
    load_splits,
    mark_test_split_scored,
)
from prompt_optimization.swap_points import (
    ModelCall,
    ModelCalls,
    ModelReply,
    ModelRequest,
    Proposal,
    Search,
    SearchInputs,
)
from prompt_optimization.task_definition import (
    Example,
    ExampleResult,
    Measurement,
    TaskDefinition,
)

_PACKAGES = ("eval-harness-template", "gepa", "numpy", "openai", "scikit-learn")


@dataclass(frozen=True)
class OptimizationResult:
    """What a run hands to the person who decides on the prompt."""

    proposed_prompt: str
    verdict: Verdict
    record: RunRecord
    report_path: Path


def optimize_prompt(
    task: TaskDefinition,
    hand_written_prompt: str,
    examples_path: Path,
    splits_path: Path,
    settings: RunSettings,
    models: ModelCalls,
    run_dir: Path,
    search: Search = search_with_gepa,
) -> OptimizationResult:
    """Look for a better prompt within the budget, test the one found and save the run.

    The name of the run's folder is the run's id. A run that cannot start raises before
    the first model call, as `load_splits` and `check_settings_before_run` say.
    """
    examples = load_examples(examples_path)
    examples_sha256 = sha256_of_file(examples_path)
    splits = load_splits(splits_path, examples, examples_sha256)
    check_settings_before_run(
        settings, splits, examples, hand_written_prompt, task, models, run_dir
    )
    run_id = run_dir.resolve().name
    run_dir.mkdir(parents=True, exist_ok=True)
    _save_what_was_set(
        run_dir / "run.json",
        {
            "run_id": run_id,
            "task": task.name,
            "settings": asdict(settings),
            "versions": {package: version(package) for package in _PACKAGES},
            "examples_sha256": examples_sha256,
            "splits_sha256": sha256_of_file(splits_path),
            "splits_seed": splits.seed,
        },
    )

    by_id = {example.id: example for example in examples}
    task_model = _NotedModel(models.task)
    rewrite_model = _NotedModel(models.rewrite)
    held_back = held_back_for_test(
        settings, splits, examples, hand_written_prompt, task, models
    )
    task_meter = Meter(settings.budget.task_model, held_back)
    rewrite_meter = Meter(settings.budget.rewrite_model)
    measurer = PromptMeasurer(
        task,
        by_id,
        task_model,
        task_meter,
        settings.call_time_out_seconds,
        settings.retries,
        settings.completeness_floor,
        run_dir / "measurements.jsonl",
    )
    notes = _SearchNotes(measurer, splits, rewrite_model, rewrite_meter)
    notes.measure_on_validation(hand_written_prompt)

    outcome = search(
        SearchInputs(
            hand_written_prompt=hand_written_prompt,
            task=task,
            train=tuple(by_id[i] for i in splits.train),
            validation_ids=splits.validation,
            measure_on_train=notes.measure_on_train,
            score_on_validation=notes.score_on_validation,
            rewrite=notes.rewrite,
            budget_was_refused=lambda: (
                task_meter.has_refused() or rewrite_meter.has_refused()
            ),
            max_example_evaluations=settings.budget.task_model.calls - held_back.calls,
            seed=settings.seed,
            work_dir=run_dir / "search",
        )
    )

    decisions = accept_candidates(
        notes.validation_score_of(hand_written_prompt),
        [notes.validation_score_of(proposal.prompt) for proposal in outcome.proposals],
        settings.rule,
        settings.max_prompt_chars,
    )
    winner_id = winner_of(decisions)
    prompts = [hand_written_prompt, *(p.prompt for p in outcome.proposals)]
    (winner,) = (prompt for prompt in prompts if prompt_id_of(prompt) == winner_id)

    if winner == hand_written_prompt:
        test = no_test_was_run()
    else:
        mark_test_split_scored(splits_path, run_id)
        task_meter.release_held_back()
        test = _test(
            measurer,
            hand_written_prompt,
            winner,
            [by_id[i] for i in splits.test],
            task,
            settings.seed,
            run_dir / "reads",
        )

    record = RunRecord(
        run_id=run_id,
        candidates=notes.candidates(
            hand_written_prompt, outcome.proposals, decisions, task_model
        ),
        min_gain=settings.rule.min_gain,
        test=test,
        search_ended=outcome.how_it_ended,
        task_model_spent=task_meter.spent(),
        rewrite_model_spent=rewrite_meter.spent(),
        rewrite_calls_failed=rewrite_model.calls_failed,
        task_model_name=settings.task_model.name,
        rewrite_model_name=settings.rewrite_model.name,
        task_model_versions=tuple(task_model.versions),
        rewrite_model_versions=tuple(rewrite_model.versions),
    )
    save_run_record(record, run_dir)
    _save_text(run_dir / "proposed_prompt.txt", winner)
    report_path = run_dir / "report.md"
    _save_text(report_path, render_run_report(record, hand_written_prompt, task))
    return OptimizationResult(winner, test.verdict, record, report_path)


def _test(
    measurer: PromptMeasurer,
    hand_written_prompt: str,
    winner: str,
    test: Sequence[Example],
    task: TaskDefinition,
    seed: int,
    reads_dir: Path,
) -> TestComparison:
    """Measure both prompts on test, each read saved as soon as it is made."""
    ids = [example.id for example in test]
    hand_written_on_test = measurer.measure_split(hand_written_prompt, "test", ids)
    save_test_read(hand_written_on_test.read, reads_dir / "hand_written_test.json")
    winner_on_test = measurer.measure_split(winner, "test", ids)
    save_test_read(winner_on_test.read, reads_dir / "winner_test.json")
    return compare_on_test(hand_written_on_test, winner_on_test, test, task, seed)


class _NotedModel:
    """A model call that notes the calls and dollars of each instruction it is sent.

    A call without a bill stands at its worst case, as on the meter. The lock is for a
    call that timed out, which runs on in its own thread.
    """

    def __init__(self, model_call: ModelCall) -> None:
        self.calls: Counter[str | None] = Counter()
        self.usd: defaultdict[str | None, Fraction] = defaultdict(Fraction)
        self.versions: dict[str, None] = {}  # in the order first seen
        self.calls_failed = 0
        self._model_call = model_call
        self._lock = Lock()

    def worst_case_usd(self, request: ModelRequest) -> float:
        """Give the model call's own worst case."""
        return self._model_call.worst_case_usd(request)

    def __call__(self, request: ModelRequest) -> ModelReply:
        """Call the model, and note what came of it."""
        worst_case = exact_usd(self.worst_case_usd(request))
        with self._lock:
            self.calls[request.instruction] += 1
            self.usd[request.instruction] += worst_case
        try:
            reply = self._model_call(request)
        except Exception:
            with self._lock:
                self.calls_failed += 1
            raise
        with self._lock:
            self.usd[request.instruction] += exact_usd(reply.usd) - worst_case
            self.versions[reply.model_version] = None
        return reply


class _SearchNotes:
    """What the search may call, and what each prompt it had measured gave and cost."""

    def __init__(
        self,
        measurer: PromptMeasurer,
        splits: Splits,
        rewrite_model: _NotedModel,
        rewrite_meter: Meter,
    ) -> None:
        self._measurer = measurer
        self._train_ids = frozenset(splits.train)
        self._validation_ids = splits.validation
        self._rewrite_model = rewrite_model
        self._rewrite_meter = rewrite_meter
        self._on_train: defaultdict[str, dict[str, ExampleResult]] = defaultdict(dict)
        self._on_validation: dict[str, SplitMeasurement] = {}
        self._rewrite_usd: dict[str, float] = {}

    def measure_on_train(self, prompt: str, example_ids: Sequence[str]) -> Measurement:
        """Measure a prompt on training examples, the only ones a search reads replies of."""
        others = sorted(set(example_ids) - self._train_ids)
        if others:
            raise ValueError(f"not in the training split: {', '.join(others)}")
        self._note_the_cost_of_writing(prompt)
        measurement = self._measurer.measure_batch(prompt, example_ids)
        self._on_train[prompt] |= {r.example_id: r for r in measurement.results}
        return measurement

    def measure_on_validation(self, prompt: str) -> SplitMeasurement:
        """Measure a prompt on the whole validation split."""
        self._note_the_cost_of_writing(prompt)
        self._on_validation[prompt] = self._measurer.measure_split(
            prompt, "validation", self._validation_ids
        )
        return self._on_validation[prompt]

    def score_on_validation(
        self, prompt: str, example_ids: Sequence[str]
    ) -> tuple[float, ...]:
        """Measure a prompt on the whole validation split; give the scores asked for."""
        return scores_for_search(
            self.measure_on_validation(prompt).measurement, example_ids
        )

    def rewrite(self, request_text: str) -> str | None:
        """Ask the rewriting model, or give none if its budget does not cover the call.

        A call that raises keeps its reservation, since it may have been billed.
        """
        request = ModelRequest(None, request_text)
        worst_case = self._rewrite_model.worst_case_usd(request)
        if not self._rewrite_meter.reserve(worst_case):
            return None
        reply = self._rewrite_model(request)
        self._rewrite_meter.settle(worst_case, reply.usd)
        return reply.text

    def validation_score_of(self, prompt: str) -> ValidationScore:
        """Give what the acceptance rule needs of a prompt."""
        split = self._on_validation.get(prompt)
        metric = split.metric if split else None
        was_measured = split is not None and any(
            result.state != NOT_REACHED for result in split.measurement.results
        )
        why_none = "not_measured" if was_measured else "search_dropped"
        return ValidationScore(
            prompt_id=prompt_id_of(prompt),
            prompt_chars=len(prompt),
            metric=metric,
            why_no_metric=why_none if metric is None else None,
        )

    def candidates(
        self,
        hand_written_prompt: str,
        proposals: Sequence[Proposal],
        decisions: Sequence[Decision],
        task_model: _NotedModel,
    ) -> tuple[CandidateRecord, ...]:
        """Write up the hand-written prompt and then each proposal."""
        origins = [(hand_written_prompt, None, 0)] + [
            (p.prompt, prompt_id_of(p.parent_prompt), p.order) for p in proposals
        ]
        return tuple(
            self._candidate(prompt, parent_id, order, decision, task_model)
            for (prompt, parent_id, order), decision in zip(
                origins, decisions, strict=True
            )
        )

    def _candidate(
        self,
        prompt: str,
        parent_id: str | None,
        order: int,
        decision: Decision,
        task_model: _NotedModel,
    ) -> CandidateRecord:
        # Each example once, with the score the search received: 0 if it does not count.
        train_scores = [
            result.score or 0.0
            for result in self._on_train[prompt].values()
            if result.state != NOT_REACHED
        ]
        on_validation = self._on_validation.get(prompt)
        return CandidateRecord(
            prompt_id=decision.prompt_id,
            prompt=prompt,
            parent_id=parent_id,
            order=order,
            train_examples_measured=len(train_scores),
            train_mean_score=mean(train_scores) if train_scores else None,
            validation_metric=on_validation.metric if on_validation else None,
            validation_completeness=on_validation.completeness if on_validation else None,
            task_calls=task_model.calls[prompt],
            task_usd=float(task_model.usd[prompt]),
            rewrite_usd=self._rewrite_usd.get(prompt, 0.0),
            decision=decision,
            is_winner=decision.kept,
        )

    def _note_the_cost_of_writing(self, prompt: str) -> None:
        """Put the rewriting calls not yet put to a prompt to this one, if it is new."""
        if prompt not in self._rewrite_usd:
            noted = sum(map(exact_usd, self._rewrite_usd.values()), Fraction(0))
            self._rewrite_usd[prompt] = float(self._rewrite_model.usd[None] - noted)


def _save_what_was_set(path: Path, what_was_set: dict[str, object]) -> None:
    text = json.dumps(what_was_set, ensure_ascii=False, indent=2, allow_nan=False)
    _save_text(path, text + "\n")


def _save_text(path: Path, text: str) -> None:
    """Write a new file, with the text's own line breaks."""
    with path.open("x", encoding="utf-8", newline="") as file:
        file.write(text)
