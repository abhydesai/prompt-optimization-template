"""The built search: a GEPA adapter over the run's measurements, and one call to GEPA."""

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import gepa  # noqa: TID251
from gepa.core.adapter import EvaluationBatch, GEPAAdapter  # noqa: TID251

from prompt_optimization.swap_points import Proposal, SearchInputs, SearchOutcome
from prompt_optimization.task_definition import ExampleResult

_INSTRUCTION = "instruction"  # the one named text of a candidate
_EXAMPLES_PER_REWRITE = 3

type _Record = dict[str, str]  # one training example, as the rewriting model reads it
type _TrainingTrace = tuple[str, _Record]  # with the example's id


def search_with_gepa(inputs: SearchInputs) -> SearchOutcome:
    """Let GEPA rewrite the prompt until its evaluation cap or the budget is reached.

    GEPA checks both between its iterations. Once the budget refused a call, the adapter
    makes none for the rest of the iteration. An error of the rewriting model ends only
    its iteration, after GEPA asked once more; GEPA's log in `work_dir` holds it.
    """
    inputs.work_dir.mkdir(parents=True, exist_ok=True)
    adapter = _TrainAndValidationAdapter(inputs)
    gepa.optimize(
        seed_candidate={_INSTRUCTION: inputs.hand_written_prompt},
        trainset=[example.id for example in inputs.train],
        valset=list(inputs.validation_ids),
        adapter=adapter,
        reflection_lm=adapter.ask_for_a_rewrite,
        reflection_minibatch_size=_EXAMPLES_PER_REWRITE,
        use_merge=False,
        max_metric_calls=inputs.max_example_evaluations,
        stop_callbacks=lambda gepa_state: inputs.budget_was_refused(),
        logger=_LogFile(inputs.work_dir / "gepa_log.txt"),
        track_best_outputs=False,
        seed=inputs.seed,
        raise_on_exception=True,
    )
    return SearchOutcome(
        proposals=tuple(adapter.proposals),
        how_it_ended=(
            "budget_spent" if inputs.budget_was_refused() else "search_completed"
        ),
    )


class _TrainAndValidationAdapter(GEPAAdapter[str, _TrainingTrace, None]):
    """Scores prompts for GEPA, and notes each one it proposes with its parent.

    GEPA holds example ids only. It gets training results as records for the rewriting
    model, and validation results as scores.
    """

    def __init__(self, inputs: SearchInputs) -> None:
        self.proposals: list[Proposal] = []
        self._inputs = inputs
        self._train = {example.id: example for example in inputs.train}
        self._seen = {inputs.hand_written_prompt}
        self._parent = inputs.hand_written_prompt

    def evaluate(
        self, batch: list[str], candidate: dict[str, str], capture_traces: bool = False
    ) -> EvaluationBatch[_TrainingTrace, None]:
        """Score a prompt on training or validation examples.

        Once the budget is spent every score is 0, and so is each of a blank rewrite, which
        is what an empty reply of the rewriting model comes to. Neither sends a request.
        """
        prompt = candidate[_INSTRUCTION]
        traces: list[_TrainingTrace] = []
        is_blank_rewrite = (
            prompt != self._inputs.hand_written_prompt and not prompt.strip()
        )
        if self._inputs.budget_was_refused() or is_blank_rewrite:
            scores = [0.0] * len(batch)
        else:
            self._note_a_proposal(prompt)
            if self._train.keys() >= set(batch):
                results = {
                    result.example_id: result
                    for result in self._inputs.measure_on_train(prompt, batch).results
                }
                scores = [results[example_id].score or 0.0 for example_id in batch]
                if capture_traces:  # GEPA may repeat an example in a batch
                    records = {i: self._record_of(results[i]) for i in results}
                    traces = [(i, records[i]) for i in batch]
            else:
                scores = list(self._inputs.score_on_validation(prompt, batch))
        return EvaluationBatch(
            outputs=[None] * len(batch),
            scores=scores,
            trajectories=traces if capture_traces else None,
        )

    def make_reflective_dataset(
        self,
        candidate: dict[str, str],
        eval_batch: EvaluationBatch[_TrainingTrace, None],
        components_to_update: list[str],
    ) -> Mapping[str, Sequence[Mapping[str, Any]]]:
        """Give the records of a batch, each example once: GEPA may repeat one."""
        self._parent = candidate[_INSTRUCTION]
        return {_INSTRUCTION: list(dict(eval_batch.trajectories or ()).values())}

    def ask_for_a_rewrite(self, prompt: str | list[dict[str, Any]]) -> str:
        """Pass GEPA's request on, or give an empty text once the budget is spent.

        GEPA sends a list only for images, which no record holds.
        """
        if self._inputs.budget_was_refused():
            return ""
        return self._inputs.rewrite(str(prompt)) or ""

    def _note_a_proposal(self, prompt: str) -> None:
        if prompt not in self._seen:
            self._seen.add(prompt)
            order = len(self.proposals) + 1
            self.proposals.append(Proposal(prompt, self._parent, order))

    def _record_of(self, result: ExampleResult) -> _Record:
        """Write a training result up, here and not in `make_reflective_dataset`.

        GEPA logs an error raised there and goes on, and an error in the task's own
        functions is to end the run.
        """
        example = self._train[result.example_id]
        task = self._inputs.task
        return {
            "Inputs": task.render_input(example.input),
            "Generated Outputs": (
                "(no reply)" if result.raw_output is None else result.raw_output
            ),
            "Feedback": task.write_feedback(example, result),
        }


class _LogFile:
    """GEPA's log as a file. GEPA's own loggers also print every line."""

    def __init__(self, path: Path) -> None:
        self._path = path

    def log(self, message: str) -> None:
        """Append one message."""
        with self._path.open("a", encoding="utf-8") as lines:
            lines.write(f"{message}\n")
