"""Rule 23 for the built model call, and what a reply carries, with no network."""

import json
from collections.abc import Callable
from dataclasses import replace

import httpx2
import openai
import pytest

from prompt_optimization.call_model_with_openai import openai_model_call
from prompt_optimization.run_settings import ModelSettings
from prompt_optimization.swap_points import ModelCall, ModelRequest

SETTINGS = ModelSettings(
    name="small-model",
    temperature=0.2,
    max_output_tokens=50,
    usd_per_million_input_tokens=1.0,
    usd_per_million_output_tokens=4.0,
)
REQUEST = ModelRequest(instruction="Grade it.", input_text="An answer.")


def completion(content: str | None, usage: dict[str, int] | None) -> httpx2.Response:
    message = {"role": "assistant", "content": content}
    choice = {"index": 0, "finish_reason": "stop", "message": message}
    body = {
        "id": "made-up",
        "object": "chat.completion",
        "created": 0,
        "model": "small-model-2026-12-01",
        "choices": [choice],
        "usage": usage,
    }
    return httpx2.Response(200, json=body)


def tokens(sent: int, returned: int) -> dict[str, int]:
    return {
        "prompt_tokens": sent,
        "completion_tokens": returned,
        "total_tokens": sent + returned,
    }


def call_answered_by(answer: Callable[[httpx2.Request], httpx2.Response]) -> ModelCall:
    client = openai.OpenAI(
        api_key="made-up",
        base_url="https://model.invalid/v1",
        http_client=httpx2.Client(transport=httpx2.MockTransport(answer)),
    )
    return openai_model_call(SETTINGS, client)


def test_the_request_holds_the_messages_and_settings_and_the_reply_its_bill() -> None:
    sent: list[dict[str, object]] = []

    def answer(request: httpx2.Request) -> httpx2.Response:
        sent.append(json.loads(request.content))
        return completion("pass", tokens(sent=20, returned=10))

    reply = call_answered_by(answer)(REQUEST)

    assert (reply.text, reply.model_version) == ("pass", "small-model-2026-12-01")
    assert reply.usd == 0.00006
    assert sent == [
        {
            "model": "small-model",
            "messages": [
                {"role": "system", "content": "Grade it."},
                {"role": "user", "content": "An answer."},
            ],
            "temperature": 0.2,
            "max_completion_tokens": 50,
        }
    ]


def test_a_request_with_no_instruction_sends_one_message() -> None:
    roles: list[str] = []

    def answer(request: httpx2.Request) -> httpx2.Response:
        roles.extend(m["role"] for m in json.loads(request.content)["messages"])
        return completion("A better prompt.", tokens(sent=10, returned=5))

    call_answered_by(answer)(ModelRequest(instruction=None, input_text="Rewrite it."))

    assert roles == ["user"]


@pytest.mark.parametrize("text", ["Plain words.", "\N{GRINNING FACE}é" * 40, ""])
@pytest.mark.parametrize("instruction", ["Grade it.", "", None])
def test_the_worst_case_is_not_below_a_bill_of_a_token_per_byte_and_the_longest_reply(
    text: str, instruction: str | None
) -> None:
    request = ModelRequest(instruction, text)
    messages = 1 if instruction is None else 2
    most_tokens = len((instruction or "").encode()) + len(text.encode()) + 100 * messages
    call = call_answered_by(
        lambda _: completion("x", tokens(most_tokens, SETTINGS.max_output_tokens))
    )

    assert call.worst_case_usd(request) >= call(request).usd


def test_a_budget_of_the_worst_case_as_written_covers_the_call() -> None:
    settings = replace(
        SETTINGS, usd_per_million_input_tokens=0.1, usd_per_million_output_tokens=0.4
    )
    call = openai_model_call(settings, openai.OpenAI(api_key="made-up"))

    # 19 bytes and two messages in, 50 tokens out.
    assert call.worst_case_usd(REQUEST) == 0.0000419


def test_a_reply_with_no_token_counts_is_billed_at_the_worst_case() -> None:
    call = call_answered_by(lambda _: completion(None, usage=None))

    reply = call(REQUEST)

    assert reply.text == ""
    assert reply.usd == call.worst_case_usd(REQUEST)


def test_an_error_sent_as_a_reply_with_no_choices_is_raised_with_its_message() -> None:
    body = {"error": {"message": "the provider is overloaded"}}
    call = call_answered_by(lambda _: httpx2.Response(200, json=body))

    with pytest.raises(ValueError, match="the provider is overloaded"):
        call(REQUEST)


def test_a_failed_request_is_sent_once_and_its_error_is_raised() -> None:
    requests: list[httpx2.Request] = []

    def answer(request: httpx2.Request) -> httpx2.Response:
        requests.append(request)
        return httpx2.Response(500, json={"error": {"message": "made up"}})

    with pytest.raises(openai.InternalServerError):
        call_answered_by(answer)(REQUEST)
    assert len(requests) == 1
