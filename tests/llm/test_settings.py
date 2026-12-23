"""Choosing a provider per job from `.miyagi/settings.toml`, and checking them."""

import httpx2
import pytest

from miyagi import MiyagiError
from miyagi.instance import Instance
from miyagi.llm.anthropic import AnthropicProvider
from miyagi.llm.openai_compat import OpenAICompatibleProvider
from miyagi.llm.settings import check_jobs, make_provider, settings_for

LOCAL = "http://127.0.0.1:8080/v1"
BOTH = f"""
[complete]
kind = "anthropic"
model = "claude-opus-5-5"

[hint]
kind = "openai-compatible"
model = "qwen"
base_url = "{LOCAL}"
"""


def write_settings(instance: Instance, text: str) -> None:
    """Write the instance's settings."""
    (instance.root / ".miyagi" / "settings.toml").write_text(text)


# @openspec llm-providers#cloud-for-completion-local-for-hints
def test_cloud_for_generation_local_for_hints(instance: Instance) -> None:
    """Each job gets the provider its section names, with the job's default timeout."""
    write_settings(instance, BOTH)
    env = {"ANTHROPIC_API_KEY": "sk-test"}

    complete = make_provider(settings_for(instance, "complete"), env=env)
    hint = make_provider(settings_for(instance, "hint"), env=env)

    assert isinstance(complete, AnthropicProvider)
    assert (complete.model, complete.timeout_s) == ("claude-opus-5-5", 120)
    assert isinstance(hint, OpenAICompatibleProvider)
    assert (hint.base_url, hint.timeout_s) == (LOCAL, 20)


# @openspec llm-providers#not-configured
def test_not_configured_shows_how_to_set_one(instance: Instance) -> None:
    """No settings, or no section for the job: say so and show an example."""
    with pytest.raises(MiyagiError, match=r"no provider is configured for `complete`") as caught:
        settings_for(instance, "complete")
    assert "[complete]" in str(caught.value)

    write_settings(instance, '[hint]\nkind = "anthropic"\nmodel = "m"\n')
    with pytest.raises(MiyagiError, match="no provider is configured for `complete`"):
        settings_for(instance, "complete")


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("[complete\n", "unreadable"),
        ('[complete]\nkind = "gemini"\nmodel = "m"\n', "kind must be one of anthropic"),
        ('[complete]\nkind = "anthropic"\n', "needs a model"),
        ('[complete]\nkind = "openai-compatible"\nmodel = "m"\n', "needs a base_url"),
        ('[complete]\nkind = "anthropic"\nmodel = "m"\ntimeout = 0\n', "timeout must be"),
        ('[complete]\nkind = "anthropic"\nmodel = "m"\napi_key = "sk"\n', "never put a key"),
    ],
)
def test_invalid_settings_are_refused(instance: Instance, text: str, message: str) -> None:
    """A mistake in the settings names the file and the problem."""
    write_settings(instance, text)

    with pytest.raises(MiyagiError, match=message):
        settings_for(instance, "complete")


# @openspec llm-providers#missing-key
def test_missing_key_names_the_variable(instance: Instance) -> None:
    """The key comes from the environment; an unset variable is named, and nothing is sent."""
    write_settings(instance, BOTH + '\n[other]\nkind = "x"\n')

    with pytest.raises(MiyagiError, match="ANTHROPIC_API_KEY is not set"):
        make_provider(settings_for(instance, "complete"), env={})


def test_key_env_is_configurable(instance: Instance) -> None:
    """`key_env` names another variable, also for an OpenAI-compatible server."""
    write_settings(
        instance,
        f'[complete]\nkind = "openai-compatible"\nmodel = "m"\nbase_url = "{LOCAL}"\n'
        'key_env = "MY_KEY"\ntimeout = 5\n',
    )
    settings = settings_for(instance, "complete")

    with pytest.raises(MiyagiError, match="MY_KEY is not set"):
        make_provider(settings, env={})
    provider = make_provider(settings, env={"MY_KEY": "k"})
    assert isinstance(provider, OpenAICompatibleProvider)
    assert provider.timeout_s == 5


def test_check_reports_each_job(instance: Instance) -> None:
    """A working job, an unreachable one, and one with no provider."""
    write_settings(
        instance,
        f'[complete]\nkind = "openai-compatible"\nmodel = "good"\nbase_url = "{LOCAL}"\n'
        '[hint]\nkind = "openai-compatible"\nmodel = "down"\nbase_url = "http://127.0.0.1:9/v1"\n',
    )

    def handler(request: httpx2.Request) -> httpx2.Response:
        if request.url.port == 9:
            raise httpx2.ConnectError("refused")
        content = '{"ok": true}'
        return httpx2.Response(200, json={"choices": [{"message": {"content": content}}]})

    results = check_jobs(instance, env={}, transport=httpx2.MockTransport(handler))

    assert [(r.job, r.ok) for r in results] == [("complete", True), ("hint", False)]
    assert results[0].provider == f"openai-compatible good at {LOCAL}"
    assert "unreachable" in results[1].message

    write_settings(instance, "")
    assert [r.ok for r in check_jobs(instance, env={})] == [False, False]
