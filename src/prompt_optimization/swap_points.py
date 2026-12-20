"""The types of the swap points: a model call, and the search for better prompts."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Protocol

from prompt_optimization.task_definition import Example, Measurement, TaskDefinition


@dataclass(frozen=True)
class ModelRequest:
    """What one model call sends."""

    instruction: str | None  # the system message; none for a rewrite request
    input_text: str


@dataclass(frozen=True)
class ModelReply:
    """What one model call brings back."""

    text: str
    usd: float
    model_version: str  # the model name the endpoint returned


class ModelCall(Protocol):
    """The swap point for a model: one request, one reply, and the most it can cost."""

    def worst_case_usd(self, request: ModelRequest) -> float:
        """Give a cost the bill of this request is never above.

        It is not lower for a text of at least as many characters and as many bytes. The
        test's share of the budget is worked out before the winner is known, from a
        stand-in of the longest accepted length. A model billed in another unit, such as
        words, states its worst case from the characters.
        """
        ...

    def __call__(self, request: ModelRequest) -> ModelReply:
        """Send the request, and wait for the reply."""
        ...


@dataclass(frozen=True)
class ModelCalls:
    """The two models of a run."""

    task: ModelCall
    rewrite: ModelCall


@dataclass(frozen=True)
class SearchInputs:
    """What a search is given. It holds no validation example, only their ids."""

    hand_written_prompt: str
    task: TaskDefinition
    train: tuple[Example, ...]
    validation_ids: tuple[str, ...]
    measure_on_train: Callable[[str, Sequence[str]], Measurement]  # (prompt, ids)
    score_on_validation: Callable[
        [str, Sequence[str]], tuple[float, ...]
    ]  # (prompt, ids)
    rewrite: Callable[[str], str | None]  # none when the budget refuses the call
    budget_was_refused: Callable[[], bool]  # true from the first call that did not fit
    max_example_evaluations: int
    seed: int
    work_dir: Path


@dataclass(frozen=True)
class Proposal:
    """A prompt the search came up with, and the one it was rewritten from."""

    prompt: str
    parent_prompt: str
    order: int  # from 1; the hand-written prompt is not a proposal


@dataclass(frozen=True)
class SearchOutcome:
    """Every prompt the search proposed, also those it dropped, in the order found."""

    proposals: tuple[Proposal, ...]
    how_it_ended: Literal["search_completed", "budget_spent"]


class Search(Protocol):
    """The swap point for a search.

    It scores a proposal on all of `validation_ids` to have the acceptance rule consider
    it, and makes no further call once `budget_was_refused` says so.
    """

    def __call__(self, inputs: SearchInputs) -> SearchOutcome:
        """Look for better prompts until the search or the budget ends."""
        ...
