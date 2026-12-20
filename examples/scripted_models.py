"""Models that answer from a script, so that the examples run with no network or key."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from prompt_optimization.swap_points import ModelReply, ModelRequest

USD_PER_CHARACTER = 0.000001


@dataclass(frozen=True)
class ScriptedModel:
    """A model call whose replies are written by a function, billed by the character."""

    name: str
    write_reply: Callable[[ModelRequest], str]
    longest_reply: int  # in characters

    def worst_case_usd(self, request: ModelRequest) -> float:
        """Give the cost of the request with the longest reply."""
        return _usd(request, self.longest_reply)

    def __call__(self, request: ModelRequest) -> ModelReply:
        """Write the reply, cut at the longest length as a real model's would be."""
        text = self.write_reply(request)[: self.longest_reply]
        return ModelReply(text, _usd(request, len(text)), self.name)


def replies_in_turn(replies: Sequence[str]) -> Callable[[ModelRequest], str]:
    """Build a script that gives each reply once, and then the last one again."""
    left = list(replies)
    return lambda request: left.pop(0) if len(left) > 1 else left[0]


def _usd(request: ModelRequest, reply_characters: int) -> float:
    sent = len(request.instruction or "") + len(request.input_text)
    return (sent + reply_characters) * USD_PER_CHARACTER
