"""Attempt controls behave like the CLI, and the timebox notice."""

from collections.abc import Callable
from pathlib import Path

import pytest
from fakes import FakeTests
from starlette.testclient import TestClient

from miyagi import cli
from miyagi.clock import FixedClock
from miyagi.instance import Instance
from miyagi.services import Ctx, log, sessions

MakeKata = Callable[..., Path]


@pytest.fixture
def fizzbuzz(make_kata: MakeKata) -> Path:
    """A two-step kata with a reference on step 1."""
    path = make_kata("python/fizzbuzz", kata_id="k1", steps=("01-parse", "02-evaluate"))
    (path / "steps/01-parse/prompts/01-parse/.reference").mkdir()
    (path / "steps/01-parse/prompts/01-parse/.reference/answer.py").write_text("print(42)")
    return path


# @openspec web-ui#start-in-cli-finish-in-browser
def test_start_in_cli_finish_in_browser(
    client: TestClient,
    fizzbuzz: Path,
    instance: Instance,
    clock: FixedClock,
    ctx: Ctx,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A step started on the command line and finished in the web UI is logged."""
    cli.main(["--root", str(instance.root), "start", "python/fizzbuzz"], clock=clock)
    clock.advance(minutes=5)

    response = client.post("/done", data={"outcome": "hard", "note": "web"})
    client.post("/start", data={"kata": "python/fizzbuzz"})
    client.post("/done", data={"outcome": "easy"})

    assert response.status_code == 200
    [run] = log.history(ctx)
    assert [s.outcome for s in run.steps] == ["hard", "easy"]
    assert run.steps[0].note == "web"


# @openspec web-ui#refusal
def test_refusal_is_the_same_as_the_cli(
    client: TestClient, fizzbuzz: Path, make_kata: MakeKata, ctx: Ctx
) -> None:
    """Starting a second kata shows the CLI's refusal and changes nothing."""
    make_kata("python/other", kata_id="k2")
    sessions.start(ctx, "python/fizzbuzz")

    response = client.post("/start", data={"kata": "python/other"})

    assert response.status_code == 400
    assert "python/fizzbuzz step 1/2 is active; finish, park or abandon it first" in response.text
    assert sessions.in_progress(ctx).keys() == {"k1"}


def test_controls(client: TestClient, fizzbuzz: Path, ctx: Ctx, clock: FixedClock) -> None:
    """Start with a timebox, pause, resume, reveal, park, continue and abandon."""
    page = client.post("/start", data={"kata": "python/fizzbuzz", "timebox": "25m"}).text
    assert "python/fizzbuzz step 1/2" in page
    assert "paused" in client.post("/pause").text
    assert "Resume" in client.get("/attempt").text
    client.post("/resume")
    revealed = client.post("/reveal").text
    assert "print(42)" in revealed
    assert "answer.py" in revealed
    client.post("/park")
    assert sessions.status(ctx).active is None
    client.post("/start", data={"kata": "python/fizzbuzz"})
    client.post("/abandon", data={})
    assert sessions.status(ctx).active is None
    client.post("/start", data={"kata": "python/fizzbuzz"})
    client.post("/abandon", data={"kata": "python/fizzbuzz", "run": "yes"})
    assert sessions.in_progress(ctx) == {}


def test_bad_input_is_refused(client: TestClient, fizzbuzz: Path) -> None:
    """A bad timebox or outcome shows the CLI's message."""
    assert (
        "invalid duration"
        in client.post("/start", data={"kata": "python/fizzbuzz", "timebox": "x"}).text
    )
    client.post("/start", data={"kata": "python/fizzbuzz"})
    response = client.post("/done", data={"outcome": "meh"})
    assert response.status_code == 400
    assert "easy, normal, hard, wrong" in response.text


# @openspec web-ui#timebox-spent-with-the-page-open
def test_timebox_notice(client: TestClient, fizzbuzz: Path, ctx: Ctx, clock: FixedClock) -> None:
    """The polled status shows the spent timebox and offers to park or finish."""
    sessions.start(ctx, "python/fizzbuzz", timebox_s=1500)
    assert "Timebox spent" not in client.get("/status").text
    page = client.get("/").text
    assert 'hx-get="/status"' in page
    assert "hx-trigger" in page
    clock.advance(minutes=30)

    status = client.get("/status").text

    assert "Timebox spent" in status
    assert "overrun by 5m" in status
    assert 'action="/park"' in status
    assert 'action="/done"' in status


# @openspec web-ui#failing-tests-in-the-browser
def test_failing_tests_stop_advance_and_finish(
    client: TestClient,
    make_kata: MakeKata,
    make_prompts: Callable[..., list[Path]],
    ctx: Ctx,
    fake_tests: FakeTests,
) -> None:
    """Advance and finish refuse on failing tests, as the CLI does without --force."""
    path = make_kata("python/concurrency", kata_id="k1", steps=("01-threads",))
    make_prompts(path / "steps/01-threads", "pool", "local")
    sessions.start(ctx, "python/concurrency")
    fake_tests.code = 1

    advanced = client.post("/advance")
    finished = client.post("/done", data={"outcome": "easy"})

    assert advanced.status_code == finished.status_code == 400
    assert "the tests fail" in advanced.text
    active = sessions.status(ctx).active
    assert active is not None
    assert active.prompt_index == 1
