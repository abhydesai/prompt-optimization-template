"""The suite runs with no network and no provider key."""

import os
import socket

import pytest
from pytest_socket import SocketBlockedError


@pytest.mark.filterwarnings("ignore:A test tried to use socket")
def test_a_test_that_opens_a_socket_fails() -> None:
    with pytest.raises(SocketBlockedError):
        socket.socket()


def test_no_test_sees_a_provider_key() -> None:
    assert "OPENAI_API_KEY" not in os.environ
    assert "OPENAI_BASE_URL" not in os.environ
