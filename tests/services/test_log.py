"""The practice log: adding, correcting, deleting, history and summaries."""

from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import pytest

from miyagi import MiyagiError
from miyagi.clock import FixedClock
from miyagi.services import Ctx, catalogue, log, sessions

MakeKata = Callable[..., Path]


@pytest.fixture
def fizzbuzz(make_kata: MakeKata) -> Path:
    """Fizzbuzz."""
    return make_kata("python/fizzbuzz", kata_id="k1", steps=("01-a", "02-b"))


def _run_through(ctx: Ctx, clock: FixedClock, *outcomes: str) -> None:
    for outcome in outcomes:
        sessions.start(ctx, "python/fizzbuzz")
        clock.advance(minutes=10)
        sessions.done(ctx, outcome, note=f"note {outcome}")


# @openspec practice-log#run-logged
# @openspec practice-log#wrong-counts
def test_completed_run_is_logged(ctx: Ctx, fizzbuzz: Path, clock: FixedClock) -> None:
    """Completed run is logged."""
    _run_through(ctx, clock, "wrong", "easy")

    [run] = log.history(ctx)

    assert (run.address, run.title, run.deleted, run.manual) == (
        "python/fizzbuzz",
        "A kata",
        False,
        False,
    )
    assert run.outcome == "wrong"
    assert run.duration_s == 1200
    assert run.started_at == datetime(2026, 12, 1, 12, 0, tzinfo=UTC)
    assert run.finished_at == datetime(2026, 12, 1, 12, 20, tzinfo=UTC)
    first = run.steps[0]
    assert (first.id, first.step_slug, first.outcome, first.duration_s) == (
        f"{run.id}.1",
        "a",
        "wrong",
        600,
    )
    assert (first.note, first.revealed, first.reported_by) == ("note wrong", False, "user")


# @openspec practice-log#forgot-the-timer
def test_add_after_the_fact(ctx: Ctx, fizzbuzz: Path, clock: FixedClock) -> None:
    """Add after the fact."""
    run = log.add(ctx, "python/fizzbuzz", "easy", duration_s=25 * 60, note="no timer")

    assert run.manual
    assert run.finished_at == clock.now()
    assert run.duration_s == 1500
    assert run.outcome == "easy"
    assert run.steps[0].note == "no timer"


def test_add_at_a_time(ctx: Ctx, fizzbuzz: Path) -> None:
    """Add at a time."""
    at = datetime(2026, 11, 30, 8, 0, tzinfo=UTC)

    assert log.add(ctx, "python/fizzbuzz", "hard", duration_s=60, at=at).finished_at == at


def test_add_refuses_a_bad_outcome_or_duration(ctx: Ctx, fizzbuzz: Path) -> None:
    """Add refuses a bad outcome or duration."""
    with pytest.raises(MiyagiError, match="easy, normal"):
        log.add(ctx, "python/fizzbuzz", "meh", duration_s=60)
    with pytest.raises(MiyagiError, match="duration"):
        log.add(ctx, "python/fizzbuzz", "easy", duration_s=0)
    assert log.history(ctx) == []


# @openspec practice-log#fix-a-step-outcome
def test_fix_a_step_outcome(ctx: Ctx, fizzbuzz: Path, clock: FixedClock) -> None:
    """Fix a step outcome."""
    _run_through(ctx, clock, "easy", "hard")
    [run] = log.history(ctx)

    fixed = log.edit(ctx, f"{run.id}.2", outcome="easy", duration_s=60, note="better")

    assert fixed.outcome == "easy"
    assert fixed.duration_s == 660
    assert fixed.steps[1].note == "better"


def test_edit_a_run_by_its_id_when_it_has_one_result(ctx: Ctx, fizzbuzz: Path) -> None:
    """Edit a run by its id when it has one result."""
    run = log.add(ctx, "python/fizzbuzz", "easy", duration_s=60)

    assert log.edit(ctx, str(run.id), outcome="wrong").outcome == "wrong"


def test_edit_refuses_what_it_cannot_find(ctx: Ctx, fizzbuzz: Path, clock: FixedClock) -> None:
    """Edit refuses what it cannot find."""
    _run_through(ctx, clock, "easy", "hard")
    [run] = log.history(ctx)

    with pytest.raises(MiyagiError, match="pick a step"):
        log.edit(ctx, str(run.id), outcome="easy")
    for bad in ("99", "x", f"{run.id}.9"):
        with pytest.raises(MiyagiError, match="no result"):
            log.edit(ctx, bad, note="")
    with pytest.raises(MiyagiError, match="easy, normal"):
        log.edit(ctx, f"{run.id}.1", outcome="meh")


# @openspec practice-log#delete-a-run
def test_delete_a_run(ctx: Ctx, fizzbuzz: Path) -> None:
    """Delete a run."""
    run = log.add(ctx, "python/fizzbuzz", "easy", duration_s=60)

    log.delete(ctx, run.id)

    assert log.history(ctx) == []
    assert catalogue.kata_view(ctx, "python/fizzbuzz").summary.runs == 0
    with pytest.raises(MiyagiError, match="no run"):
        log.delete(ctx, run.id)


def test_delete_refuses_a_run_in_progress(ctx: Ctx, fizzbuzz: Path) -> None:
    """Delete refuses a run in progress."""
    sessions.start(ctx, "python/fizzbuzz")
    run_id = ctx.conn.execute("SELECT id FROM run").fetchone()[0]

    with pytest.raises(MiyagiError, match="abandon"):
        log.delete(ctx, run_id)


# @openspec practice-log#kata-history
def test_history_newest_first_selected_and_limited(
    ctx: Ctx, make_kata: MakeKata, clock: FixedClock
) -> None:
    """History newest first selected and limited."""
    make_kata("python/a", kata_id="k1")
    make_kata("rust/b", kata_id="k2")
    for _ in range(3):
        log.add(ctx, "python/a", "easy", duration_s=60)
        clock.advance(hours=1)
        log.add(ctx, "rust/b", "hard", duration_s=60)
        clock.advance(hours=1)

    everything = log.history(ctx)

    assert len(everything) == 6
    assert everything[0].finished_at > everything[-1].finished_at
    assert {r.address for r in log.history(ctx, "python")} == {"python/a"}
    assert {r.address for r in log.history(ctx, "rust/b")} == {"rust/b"}
    assert len(log.history(ctx, limit=2)) == 2
    assert log.history(ctx, "go") == []


# @openspec practice-log#kata-summary
def test_kata_summary(ctx: Ctx, fizzbuzz: Path, clock: FixedClock) -> None:
    """Kata summary."""
    for minutes, outcome in ((20, "hard"), (40, "normal"), (30, "easy")):
        log.add(ctx, "python/fizzbuzz", outcome, duration_s=minutes * 60)
        clock.advance(days=1)

    summary = log.summarise(log.history(ctx))

    assert summary.runs == 3
    assert summary.last_outcome == "easy"
    assert summary.last_practised == datetime(2026, 12, 3, 12, 0, tzinfo=UTC)
    assert summary.counts == {"easy": 1, "normal": 1, "hard": 1, "wrong": 0}
    assert summary.median_s == 30 * 60
    assert log.summarise([]).runs == 0


def test_stats(ctx: Ctx, make_kata: MakeKata, clock: FixedClock) -> None:
    """Stats."""
    make_kata("python/a", kata_id="k1", steps=("01-x", "02-y"))
    make_kata("python/b", kata_id="k2")
    make_kata("rust/c", kata_id="k3")
    log.add(ctx, "python/a", "easy", duration_s=60)
    log.add(ctx, "rust/c", "hard", duration_s=120)
    sessions.start(ctx, "python/a")
    sessions.done(ctx, "easy")

    stats = log.stats(ctx)
    python = log.stats(ctx, "python")

    assert stats.total.runs == 2
    assert stats.never == ["python/b"]
    assert [row.address for row in stats.rows] == ["python/a", "python/b", "rust/c"]
    assert stats.rows[0].next_step == 2
    assert python.total.runs == 1


def test_deleted_kata_history_is_marked(ctx: Ctx, fizzbuzz: Path) -> None:
    """Deleted kata history is marked."""
    log.add(ctx, "python/fizzbuzz", "easy", duration_s=60)
    catalogue.remove_kata(ctx, "python/fizzbuzz")

    [run] = log.history(ctx, "python/fizzbuzz")

    assert run.deleted


# @openspec practice-log#stopped-early
def test_step_stopped_early_shows_prompts_reached(
    ctx: Ctx, make_kata: MakeKata, make_prompts: Callable[..., list[Path]], clock: FixedClock
) -> None:
    """Stopped early: a step finished at prompt 2 of 3 reads `2/3 prompts`."""
    path = make_kata("python/concurrency", kata_id="k2", steps=("01-threads",))
    make_prompts(path / "steps/01-threads", "pool", "local", "workers")
    sessions.start(ctx, "python/concurrency")
    sessions.advance(ctx)
    clock.advance(minutes=10)
    sessions.done(ctx, "hard")

    [run] = log.history(ctx)

    [step] = run.steps
    assert (step.prompt_index, step.prompt_count, step.prompts) == (2, 3, "2/3 prompts")


def test_steps_that_reached_their_last_prompt_show_no_prompts(
    ctx: Ctx, fizzbuzz: Path, clock: FixedClock
) -> None:
    """A step that reached its only (or last) prompt has nothing to add."""
    _run_through(ctx, clock, "easy", "easy")
    log.add(ctx, "python/fizzbuzz", "easy", duration_s=300)

    assert {s.prompts for run in log.history(ctx) for s in run.steps} == {None}
