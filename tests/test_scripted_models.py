"""Rule 23 for the examples' scripted models: the bill is within the worst case."""

from examples.scripted_models import ScriptedModel, replies_in_turn
from prompt_optimization.swap_points import ModelRequest

REQUEST = ModelRequest(instruction="Grade it.", input_text="An answer.")


def test_a_bill_is_within_the_worst_case_also_when_the_script_writes_more() -> None:
    for written in ("", "pass", "x" * 50):
        model = ScriptedModel("scripted", lambda _, text=written: text, longest_reply=10)

        reply = model(REQUEST)

        assert reply.text == written[:10]
        assert 0 < reply.usd <= model.worst_case_usd(REQUEST)


def test_replies_are_given_in_turn_and_the_last_one_again() -> None:
    write_reply = replies_in_turn(["first", "second"])

    assert [write_reply(REQUEST) for _ in range(3)] == ["first", "second", "second"]
