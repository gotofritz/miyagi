"""The pages: tree, kata, next, log and the active attempt."""

import shutil
from collections.abc import Callable
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from miyagi.clock import FixedClock
from miyagi.services import Ctx, log, sessions

MakeKata = Callable[..., Path]
SECRET = "SECRET-REFERENCE-CONTENTS"


@pytest.fixture
def fizzbuzz(make_kata: MakeKata) -> Path:
    """A kata with a reference, a test file and a Markdown prompt."""
    path = make_kata("python/fizzbuzz", kata_id="k1", steps=("01-parse", "02-evaluate"))
    step = path / "steps/01-parse/prompts/01-parse"
    (step / "PROMPT.md").write_text("# Parse\n\nRead `input`.\n\n```python\nprint(1)\n```\n")
    (step / "test_parse.py").write_text("")
    (step / ".reference").mkdir()
    (step / ".reference/solution.py").write_text(SECRET)
    return path


def _pages(client: TestClient) -> list[str]:
    paths = ["/", "/next", "/log", "/attempt", "/kata/python/fizzbuzz", "/new", "/status"]
    responses = [client.get(path) for path in paths]
    assert [r.status_code for r in responses] == [200] * len(paths)
    return [r.text for r in responses]


def test_pages_render_without_practice(client: TestClient, fizzbuzz: Path) -> None:
    """Every page renders with a kata never practised."""
    tree, upcoming, history, attempt, kata, new, status = _pages(client)

    assert "fizzbuzz" in tree
    assert "never practised" in tree
    assert "python/fizzbuzz" in upcoming
    assert "Nothing logged yet" in history
    assert "No attempt is active" in attempt
    assert "test_parse.py" in kata
    assert "<h1>Parse</h1>" in kata
    assert "<form" in new
    assert status.strip() != ""


# @openspec web-ui#kata-page
def test_no_page_shows_the_reference(client: TestClient, fizzbuzz: Path, ctx: Ctx) -> None:
    """References never leave the definition, apart from reveal."""
    sessions.start(ctx, "python/fizzbuzz")

    for text in _pages(client):
        assert SECRET not in text
        assert "solution.py" not in text


# @openspec web-ui#prompt-rendered
# @openspec web-ui#active-attempt-always-visible
def test_prompt_rendered_and_attempt_always_visible(
    client: TestClient, fizzbuzz: Path, ctx: Ctx, clock: FixedClock
) -> None:
    """The active attempt's prompt is rendered, and every page shows the attempt."""
    sessions.start(ctx, "python/fizzbuzz", timebox_s=1500)
    clock.advance(minutes=10)

    attempt = client.get("/attempt").text

    assert "<h1>Parse</h1>" in attempt
    assert '<code class="language-python">print(1)' in attempt
    for text in _pages(client):
        assert "python/fizzbuzz step 1/2" in text
        assert "running" in text
        assert "10m" in text
        assert "15m left" in text


def test_paused_is_shown(client: TestClient, fizzbuzz: Path, ctx: Ctx) -> None:
    """A paused attempt says so."""
    sessions.start(ctx, "python/fizzbuzz")
    sessions.pause(ctx)

    assert "paused" in client.get("/").text


def test_tree_and_kata_show_schedule_and_history(
    client: TestClient, fizzbuzz: Path, make_kata: MakeKata, ctx: Ctx
) -> None:
    """Summaries, schedule, progress and history appear."""
    make_kata("rust/other", kata_id="k2")
    log.add(ctx, "python/fizzbuzz", "easy", duration_s=600, note="quick one")
    sessions.start(ctx, "python/fizzbuzz")
    sessions.park(ctx)

    tree = client.get("/").text
    kata = client.get("/kata/python/fizzbuzz").text
    history = client.get("/log", params={"selector": "python"}).text

    assert "rust" in tree
    assert "box 2" in tree
    assert "step 1/2 (parked)" in tree
    assert "box 2" in kata
    assert "quick one" in kata
    assert "quick one" in history
    assert "Parked" in client.get("/attempt").text


def test_deleted_kata_in_history(client: TestClient, fizzbuzz: Path, ctx: Ctx) -> None:
    """The log page marks runs of deleted katas."""
    log.add(ctx, "python/fizzbuzz", "easy", duration_s=600)
    client.post("/kata/python/fizzbuzz/rm", data={"confirm": "yes"})

    assert "(deleted)" in client.get("/log").text


def test_next_page_when_nothing_is_due(client: TestClient, fizzbuzz: Path, ctx: Ctx) -> None:
    """The next page names the kata due soonest."""
    log.add(ctx, "python/fizzbuzz", "easy", duration_s=600)

    text = client.get("/next").text

    assert "Nothing to practise now" in text
    assert "2026-12-04" in text


# @openspec kata-catalogue#step-without-prompts
def test_kata_page_with_a_step_without_prompts(client: TestClient, make_kata: MakeKata) -> None:
    """A step with no prompts yet says so."""
    path = make_kata("python/a", kata_id="k1")
    shutil.rmtree(path / "steps/01-start/prompts")

    assert "No prompts yet" in client.get("/kata/python/a").text


def test_unknown_kata_page(client: TestClient) -> None:
    """A missing kata is an error page."""
    response = client.get("/kata/python/nope")

    assert response.status_code == 400
    assert "no kata python/nope" in response.text


def test_titles_are_escaped(client: TestClient, make_kata: MakeKata) -> None:
    """Text from files is escaped."""
    make_kata("python/x", kata_id="k1", title="<script>alert(1)</script>")

    assert "<script>alert(1)</script>" not in client.get("/").text


def test_htmx_is_vendored(client: TestClient) -> None:
    """Htmx is served locally, so the UI works offline."""
    response = client.get("/static/htmx.min.js")

    assert response.status_code == 200
    assert "htmx" in response.text


# @openspec web-ui#prompt-rendered
# @openspec web-ui#advance
# @openspec web-ui#kata-page
def test_steps_made_of_prompts(
    client: TestClient,
    make_kata: MakeKata,
    make_prompts: Callable[..., list[Path]],
    ctx: Ctx,
    clock: FixedClock,
) -> None:
    """The kata page lists prompts; the attempt shows `prompt i/m`; Advance moves on."""
    path = make_kata("python/concurrency", kata_id="k1", steps=("01-threads",))
    make_prompts(path / "steps/01-threads", "pool", "local", "workers")

    kata = client.get("/kata/python/concurrency").text
    assert kata.index("<h1>pool</h1>") < kata.index("<h1>local</h1>")
    assert "test_3.py" in kata
    assert "after pool" not in kata

    sessions.start(ctx, "python/concurrency")
    clock.advance(minutes=7)
    attempt = client.get("/attempt").text
    assert "<h1>pool</h1>" in attempt
    assert "prompt 1/3" in attempt
    assert 'action="/advance"' in attempt
    assert "prompt 1/3" in client.get("/status").text

    advanced = client.post("/advance")
    assert advanced.status_code == 200
    assert "<h1>local</h1>" in advanced.text
    assert "prompt 2/3" in advanced.text
    assert "7m" in advanced.text
    client.post("/advance")
    assert 'action="/advance"' not in client.get("/attempt").text
