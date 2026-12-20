"""What another project gets when it installs the package."""

from importlib.resources import files


def test_the_package_carries_the_marker_that_its_types_are_checked() -> None:
    assert files("prompt_optimization").joinpath("py.typed").is_file()
