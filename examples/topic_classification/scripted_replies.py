"""What the scripted models reply in the classification example."""

from examples.scripted_models import ScriptedModel, replies_in_turn
from prompt_optimization.swap_points import ModelCalls, ModelRequest

_WORDS = {
    "billing": ("charged", "invoice", "refund", "pay", "card", "price"),
    "account": ("password", "log in", "account", "email", "address"),
    "delivery": ("parcel", "courier", "deliver", "tracking", "address"),
    "returns": ("return", "exchange", "send", "sent"),
}
_AS_LISTED = tuple(_WORDS)

# Each rewrite, and the order in which the scripted model tries the topics under it.
REWRITES = {
    "Name the topic of the message. If in doubt, it is about the account.": (
        "account",
        "billing",
        "delivery",
        "returns",
    ),
    "Name the topic of the message.\n"
    "A refund for something sent back is about the return, not about billing. "
    "An address for a parcel is about the delivery, not about the account.": (
        "returns",
        "delivery",
        "billing",
        "account",
    ),
}


def _answer(request: ModelRequest) -> str:
    """Give the first topic with a word in the message, or say that none has one."""
    message = request.input_text.splitlines()[0].lower()
    for topic in REWRITES.get(request.instruction or "", _AS_LISTED):
        if any(word in message for word in _WORDS[topic]):
            return topic
    return "I am not sure."


def scripted_models() -> ModelCalls:
    """Build both models anew, so that the rewrites start from the first."""
    return ModelCalls(
        task=ScriptedModel("scripted-task-model", _answer, longest_reply=20),
        rewrite=ScriptedModel(
            "scripted-rewriting-model",
            replies_in_turn([f"```\n{rewrite}\n```" for rewrite in REWRITES]),
            longest_reply=1000,
        ),
    )
