"""OpenAI-compatible chat completions over HTTP, with a stub transport."""

import json
from collections.abc import Callable

import httpx2
import pytest

from miyagi.llm.openai_compat import MAX_TOKENS, OpenAICompatibleProvider
from miyagi.llm.provider import ProviderError, UnusableAnswerError

URL = "http://127.0.0.1:8080/v1"
SCHEMA = {"type": "object"}
Handler = Callable[[httpx2.Request], httpx2.Response]


def provider(
    handler: Handler, *, api_key: str | None = None, log: Callable[[str], None] | None = None
) -> OpenAICompatibleProvider:
    """A provider whose HTTP requests go to `handler`."""
    return OpenAICompatibleProvider(
        model="local-model",
        base_url=URL,
        api_key=api_key,
        timeout_s=20,
        transport=httpx2.MockTransport(handler),
        log=log,
    )


def answer(content: str, finish_reason: str = "stop") -> httpx2.Response:
    """A chat completion with one choice."""
    choice = {"message": {"role": "assistant", "content": content}, "finish_reason": finish_reason}
    return httpx2.Response(200, json={"choices": [choice]})


def test_sends_system_messages_and_schema_and_reads_the_json() -> None:
    """The request is a chat completion asking for JSON; the answer is parsed."""
    seen: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        return answer('{"ok": true}')

    result = provider(handler, api_key="sk-local").complete(
        system="be brief", messages=[{"role": "user", "content": "hi"}], schema=SCHEMA
    )

    assert result == {"ok": True}
    body = json.loads(seen[0].content)
    assert str(seen[0].url) == f"{URL}/chat/completions"
    assert seen[0].headers["authorization"] == "Bearer sk-local"
    assert body["model"] == "local-model"
    assert body["max_tokens"] == MAX_TOKENS  # servers' defaults are too small for a file
    assert body["messages"] == [
        {"role": "system", "content": "be brief"},
        {"role": "user", "content": "hi"},
    ]
    assert body["response_format"]["json_schema"]["schema"] == SCHEMA


def test_no_key_sends_no_authorization() -> None:
    """A local server needs no key."""
    seen: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        return answer("{}")

    provider(handler).complete(system="s", messages=[], schema=SCHEMA)

    assert "authorization" not in seen[0].headers


def raise_error(error: Exception) -> Handler:
    """A handler that fails the way a network does."""

    def handler(_: httpx2.Request) -> httpx2.Response:
        raise error

    return handler


# @openspec llm-providers#local-server-down
@pytest.mark.parametrize(
    ("handler", "message"),
    [
        (raise_error(httpx2.ConnectError("refused")), f"the provider at {URL} is unreachable"),
        (raise_error(httpx2.ReadTimeout("slow")), "timed out after 20 s"),
        (lambda _: httpx2.Response(401, text="bad key"), "refused the request: 401 bad key"),
    ],
)
def test_failures_are_one_line_reasons(handler: Handler, message: str) -> None:
    """Unreachable, slow and refusing providers each say so."""
    with pytest.raises(ProviderError, match=message):
        provider(handler).complete(system="s", messages=[], schema=SCHEMA)


@pytest.mark.parametrize(
    ("response", "message"),
    [
        (answer("not json"), "not JSON"),
        (answer('{"a": 1', finish_reason="length"), "cut off"),
        (httpx2.Response(200, text="<html>"), "not a chat completion"),
        (httpx2.Response(200, json={"choices": []}), "not a chat completion"),
        (
            httpx2.Response(
                200,
                json={"choices": [{"finish_reason": "length", "message": {"reasoning": "hm"}}]},
            ),
            "ran out of tokens",
        ),
        (
            httpx2.Response(200, json={"error": {"message": "prompt too long"}}),
            "not a chat completion: .*prompt too long",
        ),
        (
            httpx2.Response(
                200,
                json={"choices": [{"message": {"content": None, "reasoning": "hmm"}}]},
            ),
            "no answer text",
        ),
    ],
)
def test_unusable_answers_keep_the_raw_text(response: httpx2.Response, message: str) -> None:
    """An answer that cannot be read is unusable, not a crash."""
    with pytest.raises(UnusableAnswerError, match=message) as caught:
        provider(lambda _: response).complete(system="s", messages=[], schema=SCHEMA)

    assert caught.value.raw


def test_verbose_logs_the_request_and_the_raw_reply() -> None:
    """With a log, each request is summarised and the server's reply is shown as sent."""
    lines: list[str] = []
    reply = answer('{"ok": true}')

    provider(lambda _: reply, log=lines.append).complete(
        system="sys", messages=[{"role": "user", "content": "hello"}], schema=SCHEMA
    )

    assert "1 message" in lines[0]
    assert "200" in lines[1]
    assert reply.text in lines[1]


# @openspec prompt-scaffolding#a-reply-that-cannot-be-read
def test_verbose_shows_a_reply_that_cannot_be_read() -> None:
    """A reply that is not a chat completion is logged in full before the error."""
    lines: list[str] = []
    reply = httpx2.Response(200, text="<html>busy</html>")

    with pytest.raises(UnusableAnswerError, match="not a chat completion"):
        provider(lambda _: reply, log=lines.append).complete(system="s", messages=[], schema=SCHEMA)

    assert "<html>busy</html>" in lines[-1]
