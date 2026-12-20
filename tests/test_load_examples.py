"""Labelled examples are read whole, or the file is refused."""

import json
from pathlib import Path

import pytest

from prompt_optimization.load_examples import load_examples, sha256_of_file
from prompt_optimization.task_definition import Example

WHOLE = {"id": "a", "input": {"answer": "Paris"}, "label": "pass"}


def write_lines(path: Path, *records: object) -> Path:
    path.write_text("".join(f"{json.dumps(record)}\n" for record in records), "utf-8")
    return path


def without(name: str) -> dict[str, object]:
    return {key: value for key, value in WHOLE.items() if key != name}


def test_an_example_with_no_group_is_its_own_group(tmp_path: Path) -> None:
    grouped = {**WHOLE, "id": "b", "group": "g", "label_comment": "Right city."}

    examples = load_examples(write_lines(tmp_path / "examples.jsonl", WHOLE, grouped))

    assert examples == (
        Example("a", "a", {"answer": "Paris"}, "pass", None),
        Example("b", "g", {"answer": "Paris"}, "pass", "Right city."),
    )


def test_a_label_that_is_null_or_false_is_a_label(tmp_path: Path) -> None:
    records = ({**WHOLE, "label": None}, {**WHOLE, "id": "b", "label": False})

    examples = load_examples(write_lines(tmp_path / "examples.jsonl", *records))

    assert [example.label for example in examples] == [None, False]


@pytest.mark.parametrize(
    ("second", "message"),
    [
        (without("id"), "line 2: missing id"),
        (without("input"), "line 2: missing input"),
        (without("label"), "line 2: missing label"),
        (WHOLE, "line 2: the id 'a' is repeated"),
        ({**WHOLE, "id": 7}, "line 2: id is not a text"),
        ({**WHOLE, "id": "b", "group": 7}, "line 2: group is not a text"),
        ({**WHOLE, "id": "b", "input": "Paris"}, "line 2: input is not a JSON object"),
        (["b"], "line 2: an example is a JSON object"),
    ],
)
def test_a_file_with_a_line_that_cannot_be_used_is_refused(
    second: object, message: str, tmp_path: Path
) -> None:
    path = write_lines(tmp_path / "examples.jsonl", WHOLE, second)

    with pytest.raises(ValueError, match=message):
        load_examples(path)


def test_a_file_cut_off_in_the_middle_of_a_line_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "examples.jsonl"
    path.write_text(json.dumps(WHOLE) + '\n{"id": "b", "inp', "utf-8")

    with pytest.raises(ValueError, match="line 2"):
        load_examples(path)


def test_a_file_with_no_example_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "examples.jsonl"
    path.write_text("\n", "utf-8")

    with pytest.raises(ValueError, match="holds no examples"):
        load_examples(path)


def test_the_sha256_changes_when_one_label_does(tmp_path: Path) -> None:
    first = write_lines(tmp_path / "first.jsonl", WHOLE)
    same = write_lines(tmp_path / "same.jsonl", WHOLE)
    other = write_lines(tmp_path / "other.jsonl", {**WHOLE, "label": "fail"})

    assert sha256_of_file(first) == sha256_of_file(same)
    assert sha256_of_file(first) != sha256_of_file(other)
