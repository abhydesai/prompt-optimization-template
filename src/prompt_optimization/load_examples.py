"""Labelled examples read from a JSONL file, and the file's SHA-256."""

import hashlib
import json
from pathlib import Path

from prompt_optimization.task_definition import Example


def load_examples(path: Path) -> tuple[Example, ...]:
    """Read the examples, one per line, and refuse a file that cannot be used.

    It covers the normal ways a file of examples goes wrong: a line that is not a JSON
    object, a field that is missing or of the wrong type, a repeated id, no example at
    all. It does not try to cover every possible input. Blank lines are passed over, and
    so are fields it does not know.
    """
    examples: list[Example] = []
    ids: set[str] = set()
    with path.open(encoding="utf-8") as file:
        for number, line in enumerate(file, start=1):
            if not line.strip():
                continue
            try:
                example = _example_from(json.loads(line))
                if example.id in ids:
                    raise ValueError(f"the id {example.id!r} is repeated")
            except (TypeError, ValueError) as error:
                raise ValueError(f"{path.name}, line {number}: {error}") from error
            ids.add(example.id)
            examples.append(example)
    if not examples:
        raise ValueError(f"{path.name} holds no examples")
    return tuple(examples)


def sha256_of_file(path: Path) -> str:
    """Give the SHA-256 of the file's bytes, in hex."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _example_from(record: object) -> Example:
    if not isinstance(record, dict):
        raise TypeError("an example is a JSON object")
    missing = [name for name in ("id", "input", "label") if name not in record]
    if missing:
        raise ValueError(f"missing {', '.join(missing)}")
    if not isinstance(record["input"], dict):
        raise TypeError("input is not a JSON object")
    example_id = _text(record, "id")
    if example_id is None:
        raise ValueError("id is null")
    return Example(
        id=example_id,
        group=_text(record, "group") or example_id,
        input=record["input"],
        label=record["label"],
        label_comment=_text(record, "label_comment"),
    )


def _text(record: dict[str, object], name: str) -> str | None:
    """Give a text field, or none when it is absent or null."""
    value = record.get(name)
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} is not a text with something in it")
    return value
