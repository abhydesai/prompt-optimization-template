"""What the scripted models reply in the example that scores 1 to 5."""

from examples.scripted_models import ScriptedModel, replies_in_turn
from prompt_optimization.swap_points import ModelCalls, ModelRequest

_MATERIAL = ("made of",)
_SIZE = (" cm",)
_CARE = ("Wash", "washed", "Wipe", "Clean", "clean it")
_DELIVERY = (" days.",)

# Each rewrite, and the facts the scripted judge looks for under it, by their words.
REWRITES = {
    "Give 1 point, and 2 more for each of these facts the description gives: "
    "the material and the size.": (_MATERIAL, _MATERIAL, _SIZE, _SIZE),
    "Give 1 point, and 1 more for each of these facts the description gives: "
    "the material, the size, how to care for it, and the delivery time.": (
        _MATERIAL,
        _SIZE,
        _CARE,
        _DELIVERY,
    ),
}


def _answer(request: ModelRequest) -> str:
    """Count the facts as the rewrite asks. Any other prompt gives 4 to everything."""
    facts = REWRITES.get(request.instruction or "")
    if facts is None:
        return "4"
    return str(1 + sum(any(w in request.input_text for w in words) for words in facts))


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
