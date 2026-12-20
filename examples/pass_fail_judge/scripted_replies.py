"""What the scripted models reply in the pass or fail example."""

from examples.scripted_models import ScriptedModel, replies_in_turn
from prompt_optimization.swap_points import ModelCalls, ModelRequest

BRUSHED_OFF = ("website", "cannot help")
PROMISED = ("definitely", "guarantee", "promise")

# Each rewrite, and the words that make the scripted judge fail an answer under it.
REWRITES = {
    "Decide whether the answer is friendly. Fail one that apologizes.": ("sorry",),
    "Decide whether the answer is good enough to send to the customer.\n"
    "Fail an answer that does not answer the question, or that promises something the "
    "shop does not control, such as the day a parcel arrives.": BRUSHED_OFF + PROMISED,
}


def _answer(request: ModelRequest) -> str:
    """Judge as the rewrite asks. Any other prompt fails only a brush-off."""
    words = REWRITES.get(request.instruction or "", BRUSHED_OFF)
    return "fail" if any(word in request.input_text for word in words) else "pass"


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
