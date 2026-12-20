"""The built model call: a chat completion at any endpoint in the OpenAI format."""

import openai  # noqa: TID251
from openai.types.chat import ChatCompletionMessageParam  # noqa: TID251

from prompt_optimization.run_settings import ModelSettings, exact_usd
from prompt_optimization.swap_points import ModelCall, ModelReply, ModelRequest

# What a chat format adds around each message. Most add fewer than ten tokens. Some models
# add a short header of their own, so this leaves room for one.
_TOKENS_AROUND_A_MESSAGE = 100


def openai_model_call(
    settings: ModelSettings, client: openai.OpenAI | None = None
) -> ModelCall:
    """Build the call of one model. With no client, the environment sets the endpoint.

    The SDK's own retries are turned off: the meter would not see them.
    """
    return _OpenAIModelCall(
        settings, (client or openai.OpenAI()).with_options(max_retries=0)
    )


class _OpenAIModelCall:
    def __init__(self, settings: ModelSettings, client: openai.OpenAI) -> None:
        self._settings = settings
        self._client = client

    def worst_case_usd(self, request: ModelRequest) -> float:
        """Take every byte sent as a token, and the longest reply the settings allow.

        It holds for an endpoint that adds at most `_TOKENS_AROUND_A_MESSAGE` of its own
        to each message and keeps to `max_completion_tokens`. One that bills a long hidden
        instruction, or that knows only the older `max_tokens`, needs another `ModelCall`.
        """
        contents = [request.instruction, request.input_text]
        input_tokens = sum(
            len(content.encode()) + _TOKENS_AROUND_A_MESSAGE
            for content in contents
            if content is not None
        )
        return self._usd(input_tokens, self._settings.max_output_tokens)

    def __call__(self, request: ModelRequest) -> ModelReply:
        """Send the request once. An error of the SDK goes to the caller as it is.

        A reply with no text is given as empty text, which the task's parser then reads. A
        reply with no token counts is billed at the worst case. Some endpoints send an
        error as a reply with no choices, which is raised with what they said. It does not
        try to cover every way an endpoint can depart from the OpenAI format.
        """
        messages: list[ChatCompletionMessageParam] = []
        if request.instruction is not None:
            messages.append({"role": "system", "content": request.instruction})
        messages.append({"role": "user", "content": request.input_text})
        completion = self._client.chat.completions.create(
            model=self._settings.name,
            messages=messages,
            temperature=self._settings.temperature,
            max_completion_tokens=self._settings.max_output_tokens,
        )
        if not completion.choices:
            said = (completion.model_extra or {}).get("error", "no reason given")
            raise ValueError(f"the endpoint sent a reply with no choices: {said}")
        usage = completion.usage
        return ModelReply(
            text=completion.choices[0].message.content or "",
            usd=self.worst_case_usd(request)
            if usage is None
            else self._usd(usage.prompt_tokens, usage.completion_tokens),
            model_version=completion.model,
        )

    def _usd(self, input_tokens: int, output_tokens: int) -> float:
        settings = self._settings
        usd_for_a_million_times_as_many = input_tokens * exact_usd(
            settings.usd_per_million_input_tokens
        ) + output_tokens * exact_usd(settings.usd_per_million_output_tokens)
        return float(usd_for_a_million_times_as_many / 1_000_000)
