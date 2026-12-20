"""Rules 1 to 4, and the mark of rule 30: the splits hold still and stay apart."""

import json
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

import pytest

from prompt_optimization.split_examples import (
    SplitFractions,
    Splits,
    extend_splits,
    load_splits,
    mark_test_split_scored,
    save_splits,
    split_examples_by_group,
)
from prompt_optimization.task_definition import Example

FRACTIONS = SplitFractions(train=0.4, dev=0.3, test=0.3)


def examples_in_groups(first: int, last: int) -> list[Example]:
    """Groups g<first> to g<last - 1>, of one to four examples each."""
    return [
        Example(f"g{group}-{member}", f"g{group}", {}, "pass", None)
        for group in range(first, last)
        for member in range(1 + group % 4)
    ]


EARLIER = examples_in_groups(0, 20)
WITH_NEW = EARLIER + examples_in_groups(20, 32)


def groups_of(ids: Sequence[str]) -> set[str]:
    return {example_id.split("-")[0] for example_id in ids}


def split_earlier(seed: int = 0) -> Splits:
    return split_examples_by_group(EARLIER, FRACTIONS, seed, "sha-1")


def scored_splits(seed: int = 0) -> Splits:
    return replace(split_earlier(seed), test_scored_by="run-1")


def assert_each_group_is_in_one_split(splits: Splits, examples: list[Example]) -> None:
    ids = splits.train + splits.dev + splits.test
    assert sorted(ids) == sorted(example.id for example in examples)
    train, dev, test = map(groups_of, (splits.train, splits.dev, splits.test))
    assert not (train & dev or train & test or dev & test)


@pytest.mark.parametrize("seed", range(5))
def test_each_example_is_in_one_split_and_no_group_is_in_two(seed: int) -> None:
    splits = split_earlier(seed)

    assert_each_group_is_in_one_split(splits, EARLIER)
    for ids, share in ((splits.train, 0.4), (splits.dev, 0.3), (splits.test, 0.3)):
        assert abs(len(ids) - share * len(EARLIER)) <= 4  # the largest group


def test_the_same_seed_gives_the_same_splits_and_another_seed_gives_others() -> None:
    assert split_earlier(seed=1) == split_earlier(seed=1)
    assert split_earlier(seed=1).test != split_earlier(seed=2).test


def test_examples_of_too_few_groups_are_not_split() -> None:
    with pytest.raises(ValueError, match="too few groups"):
        split_examples_by_group(examples_in_groups(0, 2), FRACTIONS, 0, "sha-1")


@pytest.mark.parametrize("shares", [(0.5, 0.5, 0.0), (0.5, 0.5, 0.5), (40, 30, 30)])
def test_fractions_that_do_not_share_out_the_whole_are_refused(
    shares: tuple[float, float, float],
) -> None:
    with pytest.raises(ValueError, match="add up to 1"):
        SplitFractions(*shares)


def test_saved_splits_are_read_back_and_are_not_overwritten(tmp_path: Path) -> None:
    path = tmp_path / "splits.json"
    save_splits(split_earlier(), path)

    with pytest.raises(FileExistsError):
        save_splits(split_earlier(seed=1), path)
    assert load_splits(path, EARLIER, "sha-1") == split_earlier()


def test_a_missing_splits_file_is_refused(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        load_splits(tmp_path / "splits.json", EARLIER, "sha-1")


def test_splits_that_do_not_fit_the_examples_file_are_refused(tmp_path: Path) -> None:
    path = tmp_path / "splits.json"
    save_splits(split_earlier(), path)

    with pytest.raises(ValueError, match="another version"):
        load_splits(path, EARLIER, "sha-2")
    with pytest.raises(ValueError, match="not in the examples file: g0-0"):
        load_splits(path, EARLIER[1:], "sha-1")
    with pytest.raises(ValueError, match="in no split: new"):
        load_splits(path, [*EARLIER, Example("new", "new", {}, 1, None)], "sha-1")


def test_splits_edited_so_that_an_id_or_a_group_is_in_two_are_refused(
    tmp_path: Path,
) -> None:
    splits = split_earlier()
    of_a_larger_group = next(i for i in splits.train if i.endswith("-1"))
    repeated = replace(splits, dev=(*splits.dev, of_a_larger_group))
    moved = replace(
        repeated, train=tuple(i for i in splits.train if i != of_a_larger_group)
    )
    save_splits(repeated, tmp_path / "repeated.json")
    save_splits(moved, tmp_path / "moved.json")

    with pytest.raises(ValueError, match="examples in more than one split"):
        load_splits(tmp_path / "repeated.json", EARLIER, "sha-1")
    with pytest.raises(ValueError, match="groups in more than one split"):
        load_splits(tmp_path / "moved.json", EARLIER, "sha-1")


def test_the_mark_of_a_scored_test_split_is_written_once(tmp_path: Path) -> None:
    path = tmp_path / "splits.json"
    save_splits(split_earlier(), path)

    mark_test_split_scored(path, "run-1")

    with pytest.raises(ValueError, match="scored by run run-1"):
        mark_test_split_scored(path, "run-2")
    assert load_splits(path, EARLIER, "sha-1") == scored_splits()
    assert json.loads(path.read_text("utf-8"))["test_scored_by"] == "run-1"
    assert list(tmp_path.iterdir()) == [path]


@pytest.mark.parametrize("seed", range(5))
def test_extended_splits_keep_earlier_places_and_test_on_new_groups_only(
    seed: int,
) -> None:
    before = scored_splits(seed)

    after = extend_splits(before, WITH_NEW, FRACTIONS, seed, "sha-2")

    assert_each_group_is_in_one_split(after, WITH_NEW)
    assert set(before.train) <= set(after.train)
    assert set(before.dev) <= set(after.dev)
    assert set(before.test) <= set(after.train + after.dev)
    assert set(before.test) & set(after.train) and set(before.test) & set(after.dev)
    assert not groups_of(after.test) & {example.group for example in EARLIER}
    assert (after.examples_sha256, after.test_scored_by) == ("sha-2", None)


def test_a_new_example_of_an_earlier_group_joins_that_group() -> None:
    before = scored_splits()
    joining = [
        Example(f"{group}-late", group, {}, "pass", None)
        for group in sorted({example.group for example in EARLIER})
    ]

    after = extend_splits(before, WITH_NEW + joining, FRACTIONS, 0, "sha-2")

    assert_each_group_is_in_one_split(after, WITH_NEW + joining)
    assert not any(example_id.endswith("-late") for example_id in after.test)


def test_splits_that_cannot_be_extended_are_refused() -> None:
    with pytest.raises(ValueError, match="was not scored"):
        extend_splits(split_earlier(), WITH_NEW, FRACTIONS, 0, "sha-2")
    with pytest.raises(ValueError, match="lacks earlier examples: g0-0"):
        extend_splits(scored_splits(), WITH_NEW[1:], FRACTIONS, 0, "sha-2")
    with pytest.raises(ValueError, match="nothing is left for test"):
        extend_splits(scored_splits(), EARLIER, FRACTIONS, 0, "sha-2")
