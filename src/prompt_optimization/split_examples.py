"""Train, validation and test splits by group: made, saved, checked, marked, extended."""

import json
import math
import os
import random
from collections import Counter
from collections.abc import Collection, Mapping, Sequence
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Literal

from prompt_optimization.task_definition import Example

SplitName = Literal["train", "validation", "test"]


@dataclass(frozen=True)
class SplitFractions:
    """The share of the examples each split is to hold."""

    train: float
    validation: float
    test: float

    def __post_init__(self) -> None:
        shares = (self.train, self.validation, self.test)
        if min(shares) <= 0 or not math.isclose(sum(shares), 1):
            raise ValueError("the three fractions are above zero and add up to 1")


@dataclass(frozen=True)
class Splits:
    """The ids of each split, and the examples file they were made from."""

    train: tuple[str, ...]
    validation: tuple[str, ...]
    test: tuple[str, ...]
    examples_sha256: str
    seed: int
    test_scored_by: str | None  # the run id that scored the test split


def split_examples_by_group(
    examples: Sequence[Example],
    fractions: SplitFractions,
    seed: int,
    examples_sha256: str,
) -> Splits:
    """Put each group in one split, so that the splits come near the fractions."""
    wanted: dict[SplitName, float] = {
        "train": fractions.train * len(examples),
        "validation": fractions.validation * len(examples),
        "test": fractions.test * len(examples),
    }
    split_of_group = _share_out(_group_sizes(examples), wanted, seed)
    return _splits_from(examples, split_of_group, seed, examples_sha256)


def save_splits(splits: Splits, path: Path) -> None:
    """Write the splits to a new file. A file that is there is never overwritten."""
    with path.open("x", encoding="utf-8") as file:
        file.write(_as_json(splits))


def load_splits(path: Path, examples: Sequence[Example], examples_sha256: str) -> Splits:
    """Read saved splits, and refuse them if they do not fit the examples file.

    It covers splits made from another file and a file edited by hand so that an id or a
    group is out of place. It does not try to cover every way JSON can be wrong: a file
    that does not hold the fields of `Splits` ends in the error Python raises for it.
    """
    splits = read_splits(path)
    _refuse_ids_that_differ(splits, examples)
    _refuse_a_group_in_two_splits(splits, examples)
    if splits.examples_sha256 != examples_sha256:
        raise ValueError(
            f"{path.name} was made from another version of the examples file"
        )
    return splits


def read_splits(path: Path) -> Splits:
    """Read saved splits with no check, to give them to `extend_splits`.

    `load_splits` is for a run. It refuses tested splits once the examples file holds new
    examples.
    """
    fields = json.loads(path.read_text(encoding="utf-8"))
    ids = {name: tuple(fields[name]) for name in ("train", "validation", "test")}
    return Splits(**(fields | ids))


def mark_test_split_scored(splits_path: Path, run_id: str) -> None:
    """Write in the splits file which run scored its test split. Only one run can.

    The new text goes into a claim file that only one run can create, and which then
    takes the place of the splits file. So two runs at once cannot both make the mark,
    and a crash leaves the splits file whole.
    """
    claim = splits_path.with_name(f"{splits_path.name}.claim")
    try:
        file = claim.open("x", encoding="utf-8")
    except FileExistsError as error:
        raise ValueError(
            f"another run is marking {splits_path.name}; if none is running, "
            f"delete {claim.name}"
        ) from error
    try:
        with file:
            splits = read_splits(splits_path)
            if splits.test_scored_by is not None:
                raise ValueError(
                    f"the test split was scored by run {splits.test_scored_by}"
                )
            file.write(_as_json(replace(splits, test_scored_by=run_id)))
        os.replace(claim, splits_path)
    except BaseException:
        claim.unlink(missing_ok=True)
        raise


def extend_splits(
    splits: Splits,
    examples: Sequence[Example],
    fractions: SplitFractions,
    seed: int,
    examples_sha256: str,
) -> Splits:
    """Make the next splits after a tested run, with a test split of new groups only.

    `examples` holds the earlier examples and the new ones. The earlier ones keep their
    split, apart from the scored test split's, which move to train and validation. They
    must also keep their group: the splits hold ids, so a changed group is not noticed.
    """
    if splits.test_scored_by is None:
        raise ValueError("the test split was not scored, so it can still be used")
    ids = {example.id for example in examples}
    gone = sorted(set(_ids_of(splits)) - ids)
    if gone:
        raise ValueError(f"the examples file lacks earlier examples: {_some(gone)}")
    _refuse_a_group_in_two_splits(splits, examples)

    sizes = _group_sizes(examples)
    earlier = _split_of_each_group(splits, examples)
    # Weighed without their new examples, so that the tested ones move in proportion.
    tested_ids = set(splits.test)
    tested = _group_sizes([example for example in examples if example.id in tested_ids])
    train_share = fractions.train / (fractions.train + fractions.validation)
    moved = sum(tested.values())
    split_of_group = earlier | _share_out(
        tested,
        {"train": train_share * moved, "validation": (1 - train_share) * moved},
        seed,
        ("train", "validation"),
    )

    held: Counter[SplitName] = Counter()
    for group, name in split_of_group.items():
        held[name] += sizes[group]
    new = {group: size for group, size in sizes.items() if group not in earlier}
    still_wanted: dict[SplitName, float] = {
        "train": fractions.train * len(examples) - held["train"],
        "validation": fractions.validation * len(examples) - held["validation"],
        "test": fractions.test * len(examples),
    }
    split_of_group |= _share_out(new, still_wanted, seed, ("train", "validation"))
    return _splits_from(examples, split_of_group, seed, examples_sha256)


def _share_out(
    group_sizes: Mapping[str, int],
    wanted: Mapping[SplitName, float],
    seed: int,
    already_filled: Collection[SplitName] = (),
) -> dict[str, SplitName]:
    """Give each group, in a seeded order, to the split that is furthest below.

    A split left empty then takes the smallest group another split can spare.
    """
    groups = sorted(group_sizes)
    random.Random(seed).shuffle(groups)
    still_wanted = dict(wanted)
    split_of_group: dict[str, SplitName] = {}
    for group in groups:
        name = max(still_wanted, key=lambda split: still_wanted[split])
        split_of_group[group] = name
        still_wanted[name] -= group_sizes[group]

    for empty in wanted:
        held = Counter(split_of_group.values())
        if held[empty] or empty in already_filled:
            continue
        to_spare = [
            group
            for group, name in split_of_group.items()
            if held[name] > 1 or name in already_filled
        ]
        if to_spare:
            split_of_group[min(to_spare, key=lambda group: group_sizes[group])] = empty
    return split_of_group


def _splits_from(
    examples: Sequence[Example],
    split_of_group: Mapping[str, SplitName],
    seed: int,
    examples_sha256: str,
) -> Splits:
    ids: dict[SplitName, list[str]] = {"train": [], "validation": [], "test": []}
    for example in examples:
        ids[split_of_group[example.group]].append(example.id)
    empty = [name for name, members in ids.items() if not members]
    if empty:
        raise ValueError(f"too few groups: nothing is left for {', '.join(empty)}")
    return Splits(
        train=tuple(ids["train"]),
        validation=tuple(ids["validation"]),
        test=tuple(ids["test"]),
        examples_sha256=examples_sha256,
        seed=seed,
        test_scored_by=None,
    )


def _group_sizes(examples: Sequence[Example]) -> Counter[str]:
    return Counter(example.group for example in examples)


def _ids_of(splits: Splits) -> tuple[str, ...]:
    return splits.train + splits.validation + splits.test


def _split_of_each_group(
    splits: Splits, examples: Sequence[Example]
) -> dict[str, SplitName]:
    split_of_id: dict[str, SplitName] = {
        **dict.fromkeys(splits.train, "train"),
        **dict.fromkeys(splits.validation, "validation"),
        **dict.fromkeys(splits.test, "test"),
    }
    return {
        example.group: split_of_id[example.id]
        for example in examples
        if example.id in split_of_id
    }


def _refuse_ids_that_differ(splits: Splits, examples: Sequence[Example]) -> None:
    counts = Counter(_ids_of(splits))
    ids = {example.id for example in examples}
    problems = {
        "in more than one split": [name for name, count in counts.items() if count > 1],
        "not in the examples file": sorted(counts.keys() - ids),
        "in no split": sorted(ids - counts.keys()),
    }
    for problem, names in problems.items():
        if names:
            raise ValueError(f"examples {problem}: {_some(names)}")


def _refuse_a_group_in_two_splits(splits: Splits, examples: Sequence[Example]) -> None:
    group_of = {example.id: example.group for example in examples}
    groups = [
        {group_of[i] for i in ids}
        for ids in (splits.train, splits.validation, splits.test)
    ]
    counts = Counter(group for members in groups for group in members)
    shared = sorted(group for group, count in counts.items() if count > 1)
    if shared:
        raise ValueError(f"groups in more than one split: {_some(shared)}")


def _some(names: Sequence[str]) -> str:
    """Name the first few, so that a message stays short."""
    more = f" and {len(names) - 3} more" if len(names) > 3 else ""
    return ", ".join(names[:3]) + more


def _as_json(splits: Splits) -> str:
    return json.dumps(asdict(splits), indent=2, ensure_ascii=False) + "\n"
