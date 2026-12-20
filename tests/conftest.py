"""What every test shares: no provider key in the environment."""

import pytest

PROVIDER_VARIABLES = ("OPENAI_API_KEY", "OPENAI_BASE_URL")


@pytest.fixture(autouse=True)
def without_provider_key(monkeypatch: pytest.MonkeyPatch) -> None:
    """Removes the provider's settings, so that no test can depend on them."""
    for name in PROVIDER_VARIABLES:
        monkeypatch.delenv(name, raising=False)
