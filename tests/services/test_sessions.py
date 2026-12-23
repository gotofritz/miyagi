"""Runs, attempts, the workspace and the practice timer."""

import shutil
from collections.abc import Callable
from pathlib import Path

import pytest
from fakes import FakeTests

from miyagi import MiyagiError
from miyagi.clock import FixedClock
from miyagi.services import Ctx, log, run_in_folder, sessions

MakeKata = Callable[..., Path]


@pytest.fixture
def fizzbuzz(make_kata: MakeKata) -> Path:
    """Fizzbuzz."""
    path = make_kata("python/fizzbuzz", kata_id="k1", steps=("01-parse", "02-evaluate", "03-print"))
    parse = path / "steps/01-parse/prompts/01-parse"
    (parse / "test_parse.py").write_text("step 1 tests")
    (parse / ".reference").mkdir()
    (parse / ".reference/solution.py").write_text("the answer")
    (path / "steps/02-evaluate/prompts/01-evaluate/test_evaluate.py").write_text("step 2 tests")
    return path


def _active(ctx: Ctx) -> sessions.AttemptView:
    active = sessions.status(ctx).active
    assert active is not None
    return active


@pytest.fixture
def workspace(ctx: Ctx) -> Path:
    """Workspace."""
    return ctx.instance.work_dir / "python/fizzbuzz"


# @openspec practice-sessions#new-run
def test_new_run_starts_step_one(ctx: Ctx, fizzbuzz: Path, workspace: Path) -> None:
    """New run starts step one."""
    started = sessions.start(ctx, "python/fizzbuzz")

    assert started.attempt.step_index == 1
    assert started.attempt.step_count == 3
    assert started.attempt.running
    assert started.prompt == "# 01-parse\n"
    assert started.workspace == workspace
    assert not started.continued
    assert sorted(p.name for p in workspace.iterdir()) == ["PROMPT.md", "test_parse.py"]


# @openspec practice-sessions#step-without-prompts
def test_a_step_without_prompts_cannot_start(ctx: Ctx, fizzbuzz: Path, workspace: Path) -> None:
    """A step with no prompts yet is refused, and nothing is recorded or cleared."""
    workspace.mkdir(parents=True)
    (workspace / "old.py").write_text("old")
    shutil.rmtree(fizzbuzz / "steps/01-parse/prompts/01-parse")

    with pytest.raises(MiyagiError, match="step 1 of python/fizzbuzz has no prompts yet"):
        sessions.start(ctx, "python/fizzbuzz")

    assert ctx.conn.execute("SELECT count(*) FROM run").fetchone()[0] == 0
    assert (workspace / "old.py").is_file()


# @openspec kata-catalogue#ignored
def test_gitkeep_is_not_a_file_of_the_kata(ctx: Ctx, fizzbuzz: Path, workspace: Path) -> None:
    """A step's `.gitkeep` is never listed or copied into the workspace."""
    (fizzbuzz / "steps/01-parse/prompts/.gitkeep").write_text("")
    (fizzbuzz / "steps/01-parse/prompts/01-parse/.gitkeep").write_text("")

    sessions.start(ctx, "python/fizzbuzz")

    assert ".gitkeep" not in ctx.kata("python/fizzbuzz").steps[0].prompts[0].files()
    assert not (workspace / ".gitkeep").exists()


# @openspec practice-sessions#new-run-clears-old-work
def test_new_run_clears_old_work(ctx: Ctx, fizzbuzz: Path, workspace: Path) -> None:
    """New run clears old work."""
    workspace.mkdir(parents=True)
    (workspace / "old_solution.py").write_text("")

    sessions.start(ctx, "python/fizzbuzz")

    assert sorted(p.name for p in workspace.iterdir()) == ["PROMPT.md", "test_parse.py"]


# @openspec practice-sessions#next-step
# @openspec practice-sessions#steps-build-on-each-other
def test_steps_build_on_each_other(ctx: Ctx, fizzbuzz: Path, workspace: Path) -> None:
    """Steps build on each other."""
    sessions.start(ctx, "python/fizzbuzz")
    (workspace / "solution.py").write_text("mine")
    sessions.done(ctx, "hard")

    started = sessions.start(ctx, "python/fizzbuzz")

    assert started.attempt.step_index == 2
    assert (workspace / "solution.py").read_text() == "mine"
    assert (workspace / "PROMPT.md").read_text() == "# 02-evaluate\n"
    assert (workspace / "test_evaluate.py").is_file()


# @openspec practice-sessions#second-active-attempt
def test_second_active_attempt_is_refused(ctx: Ctx, fizzbuzz: Path, make_kata: MakeKata) -> None:
    """Second active attempt is refused."""
    make_kata("python/other", kata_id="k2")
    sessions.start(ctx, "python/fizzbuzz")

    with pytest.raises(MiyagiError, match=r"python/fizzbuzz step 1/3 is active"):
        sessions.start(ctx, "python/other")
    assert _active(ctx).address == "python/fizzbuzz"
    assert not (ctx.instance.work_dir / "python/other").exists()


# @openspec practice-sessions#park
# @openspec practice-sessions#two-sittings
def test_park_and_continue(ctx: Ctx, fizzbuzz: Path, workspace: Path, clock: FixedClock) -> None:
    """Park and continue."""
    sessions.start(ctx, "python/fizzbuzz")
    sessions.done(ctx, "easy")
    sessions.start(ctx, "python/fizzbuzz")
    clock.advance(minutes=20)
    (workspace / "half.py").write_text("half")

    parked = sessions.park(ctx)

    assert parked.state == "parked"
    assert parked.duration_s == 1200
    assert sessions.status(ctx).active is None
    assert sessions.in_progress(ctx)["k1"].parked
    clock.advance(hours=14)
    (workspace / "test_evaluate.py").write_text("my edit")

    again = sessions.start(ctx, "python/fizzbuzz", timebox_s=900)

    assert again.continued
    assert again.attempt.id == parked.id
    assert (workspace / "test_evaluate.py").read_text() == "my edit"
    clock.advance(minutes=15)
    assert sessions.done(ctx, "normal").attempt.duration_s == 35 * 60


# @openspec practice-sessions#pause
def test_pause_and_resume(ctx: Ctx, fizzbuzz: Path, clock: FixedClock) -> None:
    """Pause and resume."""
    sessions.start(ctx, "python/fizzbuzz")
    clock.advance(minutes=10)

    assert not sessions.pause(ctx).running
    clock.advance(minutes=30)
    assert _active(ctx).duration_s == 600
    assert sessions.resume(ctx).running
    clock.advance(minutes=5)
    assert _active(ctx).duration_s == 900


# @openspec practice-sessions#nothing-to-pause
def test_nothing_to_pause_or_resume(ctx: Ctx, fizzbuzz: Path) -> None:
    """Nothing to pause or resume."""
    with pytest.raises(MiyagiError, match="no attempt is running"):
        sessions.pause(ctx)
    with pytest.raises(MiyagiError, match="no attempt is paused"):
        sessions.resume(ctx)
    sessions.start(ctx, "python/fizzbuzz")
    with pytest.raises(MiyagiError, match="no attempt is paused"):
        sessions.resume(ctx)
    sessions.pause(ctx)
    with pytest.raises(MiyagiError, match="no attempt is running"):
        sessions.pause(ctx)


def test_nothing_active(ctx: Ctx) -> None:
    """Nothing active."""
    for action in (sessions.park, sessions.reveal, lambda c: sessions.done(c, "easy")):
        with pytest.raises(MiyagiError, match="no attempt is active"):
            action(ctx)


# @openspec practice-sessions#timebox-spent
def test_timebox_overrun(ctx: Ctx, fizzbuzz: Path, clock: FixedClock) -> None:
    """Timebox overrun."""
    sessions.start(ctx, "python/fizzbuzz", timebox_s=25 * 60)
    clock.advance(minutes=10)
    assert _active(ctx).timebox_left_s == 15 * 60
    clock.advance(minutes=20)

    active = sessions.status(ctx).active

    assert active is not None
    assert active.timebox_left_s == -5 * 60
    assert active.running


def test_timebox_counts_this_sitting_only(ctx: Ctx, fizzbuzz: Path, clock: FixedClock) -> None:
    """Timebox counts this sitting only."""
    sessions.start(ctx, "python/fizzbuzz")
    clock.advance(minutes=40)
    sessions.park(ctx)
    sessions.start(ctx, "python/fizzbuzz", timebox_s=600)
    clock.advance(minutes=4)

    assert _active(ctx).timebox_left_s == 360


# @openspec practice-sessions#terminal-closed
def test_running_attempt_keeps_counting(ctx: Ctx, fizzbuzz: Path, clock: FixedClock) -> None:
    """Running attempt keeps counting."""
    sessions.start(ctx, "python/fizzbuzz")
    clock.advance(hours=1)

    assert _active(ctx).duration_s == 3600


# @openspec practice-sessions#middle-step
def test_finish_a_middle_step(ctx: Ctx, fizzbuzz: Path) -> None:
    """Finish a middle step."""
    finished = sessions.done(_started(ctx), "hard", note="tricky")

    assert not finished.run_complete
    assert ctx.conn.execute("SELECT outcome FROM attempt").fetchone()[0] == "hard"
    assert sessions.in_progress(ctx)["k1"].next_step == 2
    assert log.history(ctx) == []


def _started(ctx: Ctx) -> Ctx:
    sessions.start(ctx, "python/fizzbuzz")
    return ctx


# @openspec practice-sessions#last-step
def test_finish_the_last_step(ctx: Ctx, fizzbuzz: Path, clock: FixedClock) -> None:
    """Finish the last step."""
    for outcome in ("easy", "hard", "normal"):
        sessions.start(ctx, "python/fizzbuzz")
        clock.advance(minutes=5)
        finished = sessions.done(ctx, outcome)

    assert finished.run_complete
    assert finished.run_outcome == "hard"
    assert "k1" not in sessions.in_progress(ctx)
    [run] = log.history(ctx)
    assert [s.outcome for s in run.steps] == ["easy", "hard", "normal"]
    assert run.duration_s == 900


def test_finishing_a_paused_attempt_ends_it_when_paused(
    ctx: Ctx, fizzbuzz: Path, clock: FixedClock
) -> None:
    """Finishing a paused attempt ends it when paused."""
    sessions.start(ctx, "python/fizzbuzz")
    clock.advance(minutes=10)
    sessions.pause(ctx)
    clock.advance(hours=2)

    assert sessions.done(ctx, "easy").attempt.duration_s == 600


# @openspec practice-sessions#invalid-outcome
def test_invalid_outcome_leaves_the_attempt_active(ctx: Ctx, fizzbuzz: Path) -> None:
    """Invalid outcome leaves the attempt active."""
    sessions.start(ctx, "python/fizzbuzz")

    with pytest.raises(MiyagiError, match="easy, normal, hard, wrong"):
        sessions.done(ctx, "meh")
    assert sessions.status(ctx).active is not None


# @openspec practice-sessions#abandon-attempt
def test_abandon_an_attempt(ctx: Ctx, fizzbuzz: Path) -> None:
    """Abandon an attempt."""
    sessions.start(ctx, "python/fizzbuzz")
    sessions.done(ctx, "easy")
    sessions.start(ctx, "python/fizzbuzz")

    sessions.abandon(ctx)

    assert sessions.status(ctx).active is None
    assert ctx.conn.execute("SELECT count(*) FROM attempt").fetchone()[0] == 1
    assert sessions.start(ctx, "python/fizzbuzz").attempt.step_index == 2


def test_abandon_a_named_parked_attempt(ctx: Ctx, fizzbuzz: Path) -> None:
    """Abandon a named parked attempt."""
    sessions.start(ctx, "python/fizzbuzz")
    sessions.park(ctx)

    sessions.abandon(ctx, "python/fizzbuzz")

    assert sessions.status(ctx).parked == []


# @openspec practice-sessions#abandon-run
def test_abandon_a_run(ctx: Ctx, fizzbuzz: Path) -> None:
    """Abandon a run."""
    sessions.start(ctx, "python/fizzbuzz")
    sessions.done(ctx, "easy")
    sessions.start(ctx, "python/fizzbuzz")

    sessions.abandon(ctx, "python/fizzbuzz", whole_run=True)

    assert sessions.in_progress(ctx) == {}
    assert ctx.conn.execute("SELECT count(*) FROM run").fetchone()[0] == 0


def test_abandon_the_active_run(ctx: Ctx, fizzbuzz: Path) -> None:
    """Abandon the active run."""
    sessions.start(ctx, "python/fizzbuzz")

    sessions.abandon(ctx, whole_run=True)

    assert sessions.in_progress(ctx) == {}


def test_nothing_to_abandon(ctx: Ctx, fizzbuzz: Path) -> None:
    """Nothing to abandon."""
    with pytest.raises(MiyagiError, match="nothing to abandon"):
        sessions.abandon(ctx)
    with pytest.raises(MiyagiError, match="nothing to abandon"):
        sessions.abandon(ctx, "python/fizzbuzz", whole_run=True)
    sessions.start(ctx, "python/fizzbuzz")
    sessions.done(ctx, "easy")
    with pytest.raises(MiyagiError, match="nothing to abandon"):
        sessions.abandon(ctx, "python/fizzbuzz")


def test_status(ctx: Ctx, fizzbuzz: Path, make_kata: MakeKata) -> None:
    """Status."""
    make_kata("python/other", kata_id="k2")
    assert sessions.status(ctx).active is None
    sessions.start(ctx, "python/other")
    sessions.park(ctx)
    sessions.start(ctx, "python/fizzbuzz")

    status = sessions.status(ctx)

    assert status.active is not None
    assert (status.active.address, status.active.step_index) == ("python/fizzbuzz", 1)
    assert [a.address for a in status.parked] == ["python/other"]


# @openspec kata-catalogue#reveal
def test_reveal(ctx: Ctx, fizzbuzz: Path) -> None:
    """Reveal."""
    sessions.start(ctx, "python/fizzbuzz")

    assert sessions.reveal(ctx) == [("solution.py", "the answer")]
    assert not (ctx.instance.work_dir / "python/fizzbuzz/.reference").exists()
    finished = sessions.done(ctx, "easy")
    assert finished.attempt.revealed


# @openspec kata-catalogue#nothing-to-reveal
def test_nothing_to_reveal(ctx: Ctx, fizzbuzz: Path) -> None:
    """Nothing to reveal."""
    sessions.start(ctx, "python/fizzbuzz")
    sessions.done(ctx, "easy")
    sessions.start(ctx, "python/fizzbuzz")

    with pytest.raises(MiyagiError, match="no reference"):
        sessions.reveal(ctx)
    assert not sessions.done(ctx, "easy").attempt.revealed


def test_run_keeps_its_step_count(ctx: Ctx, fizzbuzz: Path) -> None:
    """Run keeps its step count."""
    sessions.start(ctx, "python/fizzbuzz")
    sessions.done(ctx, "easy")
    for step in ("02-evaluate", "03-print"):
        shutil.rmtree(fizzbuzz / "steps" / step)

    with pytest.raises(MiyagiError, match="step 2 no longer exists"):
        sessions.start(ctx, "python/fizzbuzz")


MakePrompts = Callable[..., list[Path]]


@pytest.fixture
def concurrency(make_kata: MakeKata, make_prompts: MakePrompts) -> Path:
    """A one-step kata of three prompts, with a starter for the whole step."""
    path = make_kata("python/concurrency", kata_id="k2", steps=("01-threads",))
    step = path / "steps" / "01-threads"
    make_prompts(step, "pool", "thread-local", "workers")
    (step / "fakenet.py").write_text("net")
    return path


def _files(folder: Path) -> list[str]:
    return sorted(p.name for p in folder.iterdir())


def test_start_shows_the_first_prompt(ctx: Ctx, concurrency: Path) -> None:
    """The step's starters and its first prompt's files are copied; the first prompt is shown."""
    started = sessions.start(ctx, "python/concurrency")

    assert started.prompt == "# pool\n"
    assert (started.attempt.prompt_index, started.attempt.prompt_count) == (1, 3)
    assert _files(started.workspace) == ["PROMPT.md", "fakenet.py", "test_1.py"]
    assert sessions.describe(started.attempt) == "python/concurrency step 1/1, prompt 1/3"


# @openspec practice-sessions#next-prompt
def test_advance_keeps_the_clock_and_the_work(
    ctx: Ctx, concurrency: Path, clock: FixedClock
) -> None:
    """Advancing copies the next prompt over the user's work; the clock carries on."""
    started = sessions.start(ctx, "python/concurrency")
    (started.workspace / "mine.py").write_text("my work")
    clock.advance(minutes=10)

    advanced = sessions.advance(ctx)

    assert advanced.prompt == "# thread-local\n"
    assert advanced.attempt.prompt_index == 2
    assert advanced.attempt.running
    assert advanced.attempt.duration_s == 600
    assert (started.workspace / "PROMPT.md").read_text() == "# thread-local\n"
    assert _files(started.workspace) == [
        "PROMPT.md",
        "fakenet.py",
        "mine.py",
        "test_1.py",
        "test_2.py",
    ]


# @openspec practice-sessions#last-prompt
def test_advance_refuses_after_the_last_prompt(ctx: Ctx, concurrency: Path) -> None:
    """On the last prompt, advance suggests done."""
    sessions.start(ctx, "python/concurrency")
    sessions.advance(ctx)
    sessions.advance(ctx)

    with pytest.raises(MiyagiError, match=r"last prompt.*miyagi done"):
        sessions.advance(ctx)
    assert _active(ctx).prompt_index == 3


# @openspec practice-sessions#advance-with-nothing-active
def test_advance_with_nothing_active(ctx: Ctx) -> None:
    """No attempt, nothing to advance."""
    with pytest.raises(MiyagiError, match="no attempt is active"):
        sessions.advance(ctx)


# @openspec practice-sessions#continue-parked
# @openspec practice-sessions#park
def test_park_and_resume_at_the_same_prompt(ctx: Ctx, concurrency: Path) -> None:
    """A parked attempt resumes at its prompt with the workspace untouched."""
    started = sessions.start(ctx, "python/concurrency")
    sessions.advance(ctx)
    (started.workspace / "mine.py").write_text("my work")
    sessions.park(ctx)

    again = sessions.start(ctx, "python/concurrency")

    assert again.continued
    assert again.prompt == "# thread-local\n"
    assert again.attempt.prompt_index == 2
    assert (started.workspace / "mine.py").read_text() == "my work"


# @openspec kata-catalogue#reveal
def test_reveal_shows_the_current_prompt(ctx: Ctx, concurrency: Path) -> None:
    """Reveal is the reference as it stands after the current prompt."""
    sessions.start(ctx, "python/concurrency")
    sessions.advance(ctx)

    assert sessions.reveal(ctx) == [("solution.py", "# after thread-local\n")]


# @openspec practice-sessions#finished-before-the-last-prompt
def test_done_before_the_last_prompt(ctx: Ctx, concurrency: Path) -> None:
    """Finishing early records the prompt reached."""
    sessions.start(ctx, "python/concurrency")
    sessions.advance(ctx)

    finished = sessions.done(ctx, "hard")

    assert finished.run_complete
    assert (finished.attempt.prompt_index, finished.attempt.prompt_count) == (2, 3)


def test_a_prompt_removed_while_parked(ctx: Ctx, concurrency: Path) -> None:
    """A prompt deleted by hand under a parked attempt is refused, not crashed on."""
    sessions.start(ctx, "python/concurrency")
    sessions.advance(ctx)
    sessions.advance(ctx)
    sessions.park(ctx)
    shutil.rmtree(concurrency / "steps" / "01-threads" / "prompts" / "03-workers")

    with pytest.raises(MiyagiError, match="prompt 3 no longer exists"):
        sessions.start(ctx, "python/concurrency")


def test_current_prompt(ctx: Ctx, concurrency: Path) -> None:
    """The prompt an attempt is at, for the pages to render."""
    sessions.start(ctx, "python/concurrency")
    sessions.advance(ctx)
    attempt = sessions.status(ctx).active
    assert attempt is not None

    prompt = sessions.current_prompt(ctx.kata("python/concurrency"), attempt)

    assert (prompt.index, prompt.slug) == (2, "thread-local")


def test_tests_run_in_the_workspace(ctx: Ctx, concurrency: Path, fake_tests: FakeTests) -> None:
    """The active prompt's test command runs in the workspace; its status is the result."""
    started = sessions.start(ctx, "python/concurrency")

    assert sessions.run_tests(ctx) is True
    fake_tests.code = 1
    assert sessions.run_tests(ctx) is False
    assert fake_tests.runs[0] == (started.test_command, started.workspace)


# @openspec practice-sessions#advance-on-failing-tests
# @openspec practice-sessions#done-on-failing-tests
# @openspec practice-sessions#forced
# @openspec practice-sessions#wrong-needs-no-green
def test_advance_and_done_refuse_on_failing_tests(
    ctx: Ctx, concurrency: Path, fake_tests: FakeTests
) -> None:
    """Failing tests stop advance and done, unless forced or the outcome is `wrong`."""
    sessions.start(ctx, "python/concurrency")
    fake_tests.code = 1

    with pytest.raises(MiyagiError, match=r"tests fail.*--force"):
        sessions.advance(ctx)
    assert _active(ctx).prompt_index == 1
    sessions.advance(ctx, force=True)
    with pytest.raises(MiyagiError, match=r"tests fail.*--force"):
        sessions.done(ctx, "easy")
    runs = len(fake_tests.runs)
    sessions.done(ctx, "wrong")

    assert len(fake_tests.runs) == runs


def test_no_test_command_means_nothing_to_run(
    ctx: Ctx, make_kata: MakeKata, fake_tests: FakeTests
) -> None:
    """A kata without a test command runs nothing and never blocks."""
    path = make_kata("sh/count", kata_id="k9")
    toml = path / "kata.toml"
    toml.write_text(toml.read_text().replace('test_command = "pytest"', 'test_command = ""'))
    sessions.start(ctx, "sh/count")

    assert sessions.run_tests(ctx) is None
    sessions.done(ctx, "easy")
    assert fake_tests.runs == []


def test_the_real_runner_reports_the_exit_status(tmp_path: Path) -> None:
    """The test command runs through the shell in the given folder."""
    (tmp_path / "ok").write_text("")

    assert run_in_folder("test -f ok", tmp_path) == 0
    assert run_in_folder("test -f missing", tmp_path) == 1
