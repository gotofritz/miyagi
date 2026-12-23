"""Leitner boxes from the log, due dates, and what to practise next."""

from collections.abc import Callable
from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from miyagi.clock import FixedClock
from miyagi.services import Ctx, catalogue, log, schedule, sessions

MakeKata = Callable[..., Path]


# @openspec practice-schedule#normal-from-new
# @openspec practice-schedule#easy-twice
# @openspec practice-schedule#wrong-resets
@pytest.mark.parametrize(
    ("outcomes", "box"),
    [
        ((), None),
        (("normal",), 1),
        (("hard",), 1),
        (("wrong",), 1),
        (("easy",), 2),
        (("easy", "easy"), 4),
        (("easy", "easy", "easy"), 5),
        (("easy", "easy", "normal"), 5),
        (("easy", "easy", "hard"), 4),
        (("easy", "easy", "wrong"), 1),
        (("normal", "normal", "normal"), 3),
    ],
)
def test_box_fold(outcomes: tuple[str, ...], box: int | None) -> None:
    """Box fold."""
    assert schedule.box_of(list(outcomes)) == box


# @openspec practice-schedule#due-after-interval
@pytest.mark.parametrize(
    ("box", "due"), [(1, date(2026, 12, 2)), (3, date(2026, 12, 8)), (5, date(2026, 12, 31))]
)
def test_due_after_interval(box: int, due: date) -> None:
    """Due after interval."""
    assert schedule.due_on(date(2026, 12, 1), box) == due


# @openspec practice-schedule#new-kata
def test_new_kata_has_no_box_and_is_due_now(ctx: Ctx, make_kata: MakeKata) -> None:
    """New kata has no box and is due now."""
    make_kata("python/a", kata_id="k1")

    view = catalogue.kata_view(ctx, "python/a")

    assert (view.schedule.box, view.schedule.due) == (None, None)


# @openspec practice-schedule#correction
def test_correction_changes_the_schedule(ctx: Ctx, make_kata: MakeKata, clock: FixedClock) -> None:
    """Correction changes the schedule."""
    make_kata("python/a", kata_id="k1")
    log.add(ctx, "python/a", "easy", duration_s=60)
    clock.advance(days=1)
    run = log.add(ctx, "python/a", "normal", duration_s=60)
    assert catalogue.kata_view(ctx, "python/a").schedule == schedule.Schedule(3, date(2026, 12, 9))

    log.edit(ctx, str(run.id), outcome="wrong")

    assert catalogue.kata_view(ctx, "python/a").schedule == schedule.Schedule(1, date(2026, 12, 3))


# @openspec practice-schedule#run-in-progress
def test_run_in_progress_does_not_move_the_box(ctx: Ctx, make_kata: MakeKata) -> None:
    """Run in progress does not move the box."""
    make_kata("python/a", kata_id="k1", steps=("01-x", "02-y"))
    log.add(ctx, "python/a", "easy", duration_s=60)
    sessions.start(ctx, "python/a")
    sessions.done(ctx, "wrong")

    assert catalogue.kata_view(ctx, "python/a").schedule.box == 2


# @openspec practice-schedule#big-kata-comes-back-in-order
def test_big_kata_comes_back_in_order(ctx: Ctx, make_kata: MakeKata, clock: FixedClock) -> None:
    """Big kata comes back in order."""
    make_kata("python/big", kata_id="k1", steps=("01-a", "02-b", "03-c", "04-d"))
    make_kata("python/new", kata_id="k2")
    log.add(ctx, "python/big", "wrong", duration_s=60)
    clock.advance(days=1)
    for _ in range(2):
        sessions.start(ctx, "python/big")
        sessions.done(ctx, "easy")
    clock.advance(days=1)

    items = schedule.what_next(ctx).items

    assert [(i.kata.address, i.kind) for i in items] == [
        ("python/big", "in-progress"),
        ("python/new", "new"),
    ]
    assert items[0].progress is not None
    assert items[0].progress.next_step == 3


def test_next_order(ctx: Ctx, make_kata: MakeKata, clock: FixedClock) -> None:
    """Next order."""
    clock_start = clock.now()
    for name, kata_id in (
        ("parked", "k1"),
        ("between", "k2"),
        ("due-long", "k3"),
        ("due-short", "k4"),
        ("later", "k5"),
        ("new-old", "k6"),
    ):
        make_kata(f"python/{name}", kata_id=kata_id, steps=("01-a", "02-b"))
    catalogue.overview(ctx)
    clock.advance(hours=1)
    make_kata("python/new-young", kata_id="k7")
    make_kata("rust/other", kata_id="k8")
    log.add(ctx, "python/due-long", "wrong", duration_s=60, at=clock_start)
    log.add(ctx, "python/due-short", "wrong", duration_s=60, at=clock_start.replace(day=2))
    log.add(ctx, "python/later", "easy", duration_s=60)
    log.add(ctx, "python/later", "easy", duration_s=60)
    sessions.start(ctx, "python/between")
    sessions.done(ctx, "easy")
    sessions.start(ctx, "python/parked")
    sessions.park(ctx)
    clock.advance(days=3)

    result = schedule.what_next(ctx, limit=10, skillset="python")

    assert [i.kata.name for i in result.items] == [
        "parked",
        "between",
        "due-long",
        "due-short",
        "new-old",
        "new-young",
    ]
    assert result.items[2].schedule.due == date(2026, 12, 2)
    assert len(schedule.what_next(ctx).items) == 5


# @openspec practice-schedule#nothing-due
def test_nothing_due_names_the_soonest(ctx: Ctx, make_kata: MakeKata) -> None:
    """Nothing due names the soonest."""
    make_kata("python/a", kata_id="k1")
    make_kata("python/b", kata_id="k2")
    log.add(ctx, "python/a", "easy", duration_s=60)
    log.add(ctx, "python/b", "normal", duration_s=60)

    result = schedule.what_next(ctx)

    assert result.items == []
    assert result.soonest is not None
    assert (result.soonest.kata.address, result.soonest.schedule.due) == (
        "python/b",
        date(2026, 12, 2),
    )


def test_nothing_at_all(ctx: Ctx) -> None:
    """Nothing at all."""
    assert schedule.what_next(ctx) == schedule.NextList(items=[], soonest=None)


def test_today_is_local(ctx: Ctx) -> None:
    """Today is local."""
    assert schedule.today(ctx) == datetime(2026, 12, 1, 12, tzinfo=UTC).astimezone().date()
