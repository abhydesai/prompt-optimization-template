"""The built feedback tells the rewriting model what went wrong on an example."""

from prompt_optimization.task_definition import (
    Example,
    ExampleResult,
    feedback_from_label_and_comment,
)

EXAMPLE = Example("a", "a", {}, "pass", "Right city.")


def test_feedback_on_a_wrong_output_gives_the_label_the_output_and_the_comment() -> None:
    result = ExampleResult("a", "Succeeded", "It fails.", "fail", 0.0, 0.0)

    feedback = feedback_from_label_and_comment(EXAMPLE, result)

    assert 'right output is "pass"' in feedback
    assert 'read from the reply is "fail"' in feedback
    assert "Right city." in feedback


def test_feedback_tells_an_unreadable_reply_from_no_reply() -> None:
    unreadable = ExampleResult("a", "Malformed", "Perhaps.", None, None, 0.0)
    no_reply = ExampleResult("a", "Errored", None, None, None, 0.0)

    assert "could not be read" in feedback_from_label_and_comment(EXAMPLE, unreadable)
    assert "No reply came back" in feedback_from_label_and_comment(EXAMPLE, no_reply)
