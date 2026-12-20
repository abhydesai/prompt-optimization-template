"""The types of the swap points: what a model call is given, and what it gives back."""

from dataclasses import dataclass
from typing import Protocol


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
