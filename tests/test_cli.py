"""The command line: parse, call a service, print."""

import json
import os
import shutil
import subprocess
import sys
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import httpx2
import pytest
from fakes import FakeTests

from miyagi import cli
from miyagi.clock import FixedClock
from miyagi.instance import Instance
from miyagi.terminal import Plain, Terminal

MakeKata = Callable[..., Path]
SCRIPT = Path(sys.executable).parent / "miyagi"


@dataclass
class Result:
    code: int
    out: str
    err: str


@pytest.fixture
def run(
    instance: Instance,
    clock: FixedClock,
    capsys: pytest.CaptureFixture[str],
    fake_tests: FakeTests,
) -> Callable[..., Result]:
    """Run `miyagi --root <instance> ...` in this process."""

    def _run(
        *args: str,
        transport: httpx2.BaseTransport | None = None,
        terminal: Terminal | None = None,
    ) -> Result:
        code = cli.main(
            ["--root", str(instance.root), *args],
            clock=clock,
            transport=transport,
            terminal=terminal or Plain(),
            run_tests=fake_tests,
        )
        captured = capsys.readouterr()
        return Result(code, captured.out, captured.err)

    return _run


Run = Callable[..., Result]


def test_help_through_the_console_script() -> None:
    """`miyagi --help` exits 0."""
    done = subprocess.run([SCRIPT, "--help"], capture_output=True, text=True, check=False)

    assert done.returncode == 0
    assert "miyagi" in done.stdout


def test_no_command_prints_help(run: Run) -> None:
    """A bare `miyagi` shows usage."""
    assert run().code == 2


def test_init(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Init makes an instance in the given folder, once."""
    assert cli.main(["init", str(tmp_path / "k")]) == 0
    assert (tmp_path / "k/.miyagi/miyagi.db").is_file()
    assert cli.main(["init", str(tmp_path / "k")]) == 1
    assert "already" in capsys.readouterr().err


def test_init_here(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Init with no folder uses the current one."""
    monkeypatch.chdir(tmp_path)

    assert cli.main(["init"]) == 0
    assert (tmp_path / "katas").is_dir()


@pytest.mark.scenario("kata-catalogue", "No instance")
def test_no_instance(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Outside an instance, commands fail and suggest init."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("MIYAGI_ROOT", raising=False)

    assert cli.main(["list"]) == 1
    assert "miyagi init" in capsys.readouterr().err


def test_instance_from_the_environment(
    instance: Instance,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """`MIYAGI_ROOT` names the instance."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("MIYAGI_ROOT", str(instance.root))

    assert cli.main(["list"]) == 0


@pytest.mark.scenario("kata-catalogue", "Show")
def test_catalogue_commands(run: Run, instance: Instance) -> None:
    """New, step, list, show, check, mv and rm."""
    created = run(
        "new",
        "python/fizzbuzz",
        "--title",
        "Fizz Buzz",
        "--language",
        "python",
        "--test-command",
        "pytest",
        "--description",
        "Classic warm-up",
    )
    assert created.code == 0
    assert "python/fizzbuzz" in created.out
    assert run("new", "python/!!!").code == 1
    assert run("step", "add", "python/fizzbuzz", "evaluate").code == 0
    assert run("step", "add", "python/fizzbuzz", "parse", "--at", "1").code == 0
    assert run("step", "mv", "python/fizzbuzz", "3", "2").code == 0
    assert run("step", "rm", "python/fizzbuzz", "1").code == 0
    steps = sorted(p.name for p in (instance.katas_dir / "python/fizzbuzz/steps").iterdir())
    assert steps == ["01-evaluate", "02-start"]

    listed = run("list")
    assert "python" in listed.out
    assert "fizzbuzz" in listed.out
    assert "Fizz Buzz" in listed.out
    assert "2 steps" in listed.out
    assert "never practised" in listed.out
    assert (
        run("list", "rust").out.strip() == "No katas yet: `miyagi new <skillset>/<kata>` makes one."
    )

    shown = run("show", "python/fizzbuzz")
    assert "Classic warm-up" in shown.out
    assert "pytest" in shown.out
    assert shown.out.index("1. evaluate") < shown.out.index("2. start")
    assert "due now" in shown.out

    assert run("source-check").code == 0
    assert run("mv", "python/fizzbuzz", "rust/fizzbuzz").code == 0
    assert run("rm", "rust/fizzbuzz", "--yes").code == 0
    assert "fizzbuzz" not in run("list").out


@pytest.mark.scenario("kata-catalogue", "Declined")
def test_rm_asks_first(run: Run, make_kata: MakeKata, monkeypatch: pytest.MonkeyPatch) -> None:
    """Rm deletes only on yes."""
    make_kata("python/a", kata_id="k1")
    monkeypatch.setattr("builtins.input", lambda _: "n")
    assert "Nothing deleted" in run("rm", "python/a").out
    assert "python/a" in run("list").out or "a " in run("list").out

    monkeypatch.setattr("builtins.input", lambda _: "y")
    assert run("rm", "python/a").code == 0
    assert "No katas" in run("list").out


def test_rm_with_no_terminal_declines(
    run: Run, make_kata: MakeKata, monkeypatch: pytest.MonkeyPatch
) -> None:
    """No answer means no."""

    def eof(_: str) -> str:
        raise EOFError

    make_kata("python/a", kata_id="k1")
    monkeypatch.setattr("builtins.input", eof)

    assert "Nothing deleted" in run("rm", "python/a").out


@pytest.mark.scenario("kata-catalogue", "Invalid kata")
@pytest.mark.scenario("kata-catalogue", "Both forms")
def test_check_reports_problems(run: Run, make_kata: MakeKata, instance: Instance) -> None:
    """Check names the folder at fault and exits non-zero; others warn and go on."""
    make_kata("python/a", kata_id="k1", steps=("01-x", "02-evaluate"))
    (instance.katas_dir / "python/a/steps/02-evaluate/PROMPT.md").write_text("")

    checked = run("source-check")
    listed = run("list")

    assert checked.code == 1
    assert "katas/python/a/steps/02-evaluate: PROMPT.md belongs in prompts/" in checked.out
    assert listed.code == 0
    assert "skipping" in listed.err


@pytest.mark.scenario("practice-sessions", "Timebox spent")
@pytest.mark.scenario("practice-sessions", "Status with nothing active")
def test_session_commands(run: Run, make_kata: MakeKata, clock: FixedClock) -> None:
    """Start, pause, resume, park, status, reveal, done and abandon."""
    path = make_kata("python/fizzbuzz", kata_id="k1", steps=("01-parse", "02-evaluate"))
    (path / "steps/01-parse/prompts/01-parse/.reference").mkdir()
    (path / "steps/01-parse/prompts/01-parse/.reference/answer.py").write_text("print(42)")

    started = run("start", "python/fizzbuzz", "--timebox", "25m")
    assert started.code == 0
    assert "python/fizzbuzz step 1/2" in started.out
    assert "# 01-parse" in started.out
    assert "work/python/fizzbuzz" in started.out
    assert "Tests: pytest" in started.out
    clock.advance(minutes=30)
    status = run("status")
    assert "running" in status.out
    assert "30m" in status.out
    assert "overrun by 5m" in status.out
    assert "paused" in run("pause").out
    assert run("pause").code == 1
    assert "running" in run("resume").out
    assert "print(42)" in run("reveal").out
    assert run("done", "meh").code == 1
    assert "easy, normal, hard, wrong" in run("done", "meh").err
    assert "step 2/2 next" in run("done", "hard", "--note", "tricky").out
    run("start", "python/fizzbuzz", "--timebox", "10m")
    clock.advance(minutes=4)
    assert "6m left" in run("status").out
    assert "parked" in run("park").out
    assert "Parked: python/fizzbuzz step 2/2" in run("status").out
    assert "Abandoned" in run("abandon", "python/fizzbuzz").out
    run("start", "python/fizzbuzz")
    finished = run("done", "normal")
    assert "run complete: hard" in finished.out
    assert "No attempt is active or parked." in run("status").out
    run("start", "python/fizzbuzz")
    assert "Abandoned the run" in run("abandon", "--run").out
    assert run("abandon").code == 1


@pytest.mark.scenario("practice-sessions", "Terminal closed")
def test_attempt_survives_a_new_process(instance: Instance, make_kata: MakeKata) -> None:
    """An attempt started in one process is still running in the next."""
    make_kata("python/fizzbuzz", kata_id="k1")
    env = {k: v for k, v in os.environ.items() if k != "MIYAGI_ROOT"}

    def miyagi(*args: str) -> str:
        done = subprocess.run(
            [SCRIPT, "--root", str(instance.root), *args],
            capture_output=True,
            text=True,
            check=True,
            env=env,
        )
        return done.stdout

    miyagi("start", "python/fizzbuzz")

    assert "Active: python/fizzbuzz step 1/1" in miyagi("status")


@pytest.mark.scenario("practice-log", "Missing duration")
@pytest.mark.scenario("practice-log", "Empty")
def test_log_commands(run: Run, make_kata: MakeKata, clock: FixedClock) -> None:
    """Log add, history, edit, rm and stats."""
    make_kata("python/fizzbuzz", kata_id="k1")
    make_kata("python/never", kata_id="k2")
    assert "Nothing logged yet." in run("log").out
    with pytest.raises(SystemExit):
        run("log", "add", "python/fizzbuzz", "easy")
    assert run("log", "add", "python/fizzbuzz", "easy", "--duration", "nope").code == 1
    added = run("log", "add", "python/fizzbuzz", "hard", "--duration", "25m", "--note", "no timer")
    assert added.code == 0
    run("log", "add", "python/fizzbuzz", "easy", "--duration", "5", "--at", "2026-11-30T09:00")

    history = run("log", "python/fizzbuzz")
    assert history.out.index("hard") < history.out.index("easy")
    assert "25m" in history.out
    assert "no timer" in history.out
    assert len(run("log", "--limit", "1").out.strip().splitlines()) == 2

    assert (
        run("log", "edit", "1", "--outcome", "normal", "--duration", "20m", "--note", "x").code == 0
    )
    assert "normal" in run("log", "python").out
    assert run("log", "edit", "1").code == 1

    stats = run("stats")
    assert "2 runs" in stats.out
    assert "Never practised: python/never" in stats.out

    assert run("log", "rm", "1", "--yes").code == 0
    assert run("log", "rm", "1", "--yes").code == 1


@pytest.mark.scenario("kata-catalogue", "Delete")
def test_log_shows_deleted_katas(run: Run, make_kata: MakeKata) -> None:
    """History of a deleted kata is marked."""
    make_kata("python/fizzbuzz", kata_id="k1")
    run("log", "add", "python/fizzbuzz", "easy", "--duration", "5m")
    run("rm", "python/fizzbuzz", "--yes")

    assert "python/fizzbuzz (deleted)" in run("log", "--all").out


def test_log_rm_asks_first(run: Run, make_kata: MakeKata, monkeypatch: pytest.MonkeyPatch) -> None:
    """Log rm deletes only on yes."""
    make_kata("python/fizzbuzz", kata_id="k1")
    run("log", "add", "python/fizzbuzz", "easy", "--duration", "5m")
    monkeypatch.setattr("builtins.input", lambda _: "")

    assert "Nothing deleted" in run("log", "rm", "1").out
    assert "easy" in run("log").out


@pytest.mark.scenario("practice-schedule", "Nothing due")
def test_next(run: Run, make_kata: MakeKata, clock: FixedClock) -> None:
    """Next lists what to do, or says when the next kata is due."""
    make_kata("python/a", kata_id="k1", steps=("01-x", "02-y"))
    make_kata("rust/b", kata_id="k2")
    assert "never practised" in run("next").out
    run("start", "python/a")
    run("done", "easy")
    listed = run("next", "-n", "1")
    assert "python/a: step 2/2" in listed.out
    assert "rust/b" not in listed.out
    run("start", "python/a")
    run("done", "easy")
    run("log", "add", "rust/b", "normal", "--duration", "5m")

    nothing = run("next")

    assert "Nothing to practise" in nothing.out
    assert "rust/b is due on" in nothing.out
    clock.advance(days=1)
    assert "due since" in run("next", "rust").out


@pytest.mark.scenario("practice-schedule", "Show")
def test_show_with_history(run: Run, make_kata: MakeKata, clock: FixedClock) -> None:
    """Show includes the schedule and a run in progress."""
    make_kata("python/a", kata_id="k1", steps=("01-x", "02-y"))
    run("log", "add", "python/a", "easy", "--duration", "5m")
    run("start", "python/a")
    run("park")

    shown = run("show", "python/a")
    listed = run("list")

    assert "box 2" in shown.out
    assert "due on" in shown.out
    assert "in progress: step 1/2 (parked)" in shown.out
    assert "1 run" in listed.out


@pytest.mark.scenario("kata-catalogue", "Step without prompts")
def test_show_a_step_without_prompts(run: Run, make_kata: MakeKata, instance: Instance) -> None:
    """A step with no prompts yet says so."""
    make_kata("python/a", kata_id="k1", steps=("01-x", "02-y"))
    shutil.rmtree(instance.katas_dir / "python/a/steps/02-y/prompts")

    assert "  2. y  (no prompts yet)" in run("show", "python/a").out


def test_local_time_in_history(run: Run, make_kata: MakeKata) -> None:
    """Times are shown in the machine's zone."""
    make_kata("python/a", kata_id="k1")
    at = datetime(2026, 12, 1, 17, 0, tzinfo=UTC)
    run("log", "add", "python/a", "easy", "--duration", "5m", "--at", at.isoformat())

    assert at.astimezone().strftime("%Y-%m-%d %H:%M") in run("log").out


LOCAL = "http://127.0.0.1:8080/v1"
COMPLETE_SETTINGS = (
    f'[complete]\nkind = "openai-compatible"\nmodel = "local"\nbase_url = "{LOCAL}"\n'
)


def completions(
    answer: Mapping[str, object], seen: list[str] | None = None
) -> httpx2.MockTransport:
    """A local OpenAI-compatible server answering every request with `answer`."""

    def handler(request: httpx2.Request) -> httpx2.Response:
        if seen is not None:
            seen.append(request.content.decode())
        content = json.dumps(answer)
        return httpx2.Response(200, json={"choices": [{"message": {"content": content}}]})

    return httpx2.MockTransport(handler)


@pytest.fixture
def configured(instance: Instance) -> Instance:
    """An instance whose `complete` job goes to a local server."""
    (instance.root / ".miyagi" / "settings.toml").write_text(COMPLETE_SETTINGS)
    return instance


@pytest.mark.scenario("prompt-scaffolding", "All pass")
@pytest.mark.scenario("prompt-scaffolding", "A prompt fails")
def test_verify_reports_each_step(run: Run, make_kata: MakeKata) -> None:
    """Verify prints pass or fail per step, with failing output, and exits non-zero on a fail."""
    path = make_kata("sh/count", kata_id="k1", steps=("01-counter", "02-late"))
    toml = path / "kata.toml"
    toml.write_text(toml.read_text().replace('"pytest"', '"sh test.sh"'))
    for step, word in (("01-counter", "count"), ("02-late", "late")):
        prompt = path / "steps" / step / "prompts" / f"01-{step[3:]}"
        (prompt / "test.sh").write_text(f"grep {word} counter.sh\n")
        (prompt / ".reference").mkdir()
        (prompt / ".reference" / "counter.sh").write_text(f"{word}=1\n")

    passing = run("source-verify", "sh/count")
    (path / "steps/02-late/prompts/01-late/.reference/counter.sh").write_text("early=1\n")
    failing = run("source-verify", "sh/count", "--timeout", "30")

    assert passing.code == 0
    assert passing.out == "step 1 counter/counter: pass\nstep 2 late/late: pass\n"
    assert failing.code == 1
    assert "step 2 late/late: FAIL" in failing.out


@pytest.mark.scenario("llm-providers", "Check")
def test_llm_check(run: Run, instance: Instance) -> None:
    """A working complete and an unreachable hint: shown as such, exit non-zero."""
    (instance.root / ".miyagi" / "settings.toml").write_text(
        COMPLETE_SETTINGS
        + '[hint]\nkind = "openai-compatible"\nmodel = "small"\nbase_url = "http://127.0.0.1:9/v1"\n'
    )

    def handler(request: httpx2.Request) -> httpx2.Response:
        if request.url.port == 9:
            raise httpx2.ConnectError("refused")
        return httpx2.Response(200, json={"choices": [{"message": {"content": '{"ok": true}'}}]})

    result = run("llm", "check", transport=httpx2.MockTransport(handler))

    assert result.code == 1
    lines = result.out.splitlines()
    assert lines[0] == f"complete: openai-compatible local at {LOCAL}: working"
    assert lines[1].startswith("hint: openai-compatible small at http://127.0.0.1:9/v1: ")
    assert "unreachable" in lines[1]


@pytest.mark.scenario("kata-catalogue", "Show")
@pytest.mark.scenario("kata-catalogue", "Show prompts")
@pytest.mark.scenario("practice-log", "Stopped early")
@pytest.mark.scenario("practice-sessions", "Prompt shown")
def test_steps_made_of_prompts(
    run: Run, make_kata: MakeKata, make_prompts: Callable[..., list[Path]], clock: FixedClock
) -> None:
    """Show lists prompts; advance moves on; the log shows a step stopped early."""
    path = make_kata("python/concurrency", kata_id="k1", steps=("01-threads",))
    make_prompts(path / "steps/01-threads", "pool", "local", "workers")

    shown = run("show", "python/concurrency").out
    assert shown.index("1. pool") < shown.index("2. local") < shown.index("3. workers")
    assert "test_1.py" in shown
    assert "solution.py" not in shown

    assert run("advance").code == 1
    assert "prompt 1/3" in run("start", "python/concurrency").out
    clock.advance(minutes=5)
    advanced = run("advance")
    assert "python/concurrency step 1/1, prompt 2/3" in advanced.out
    assert "# local" in advanced.out
    assert "5m" in run("status").out
    run("done", "hard")
    assert "2/3 prompts" in run("log").out


@pytest.mark.scenario("prompt-scaffolding", "From inside the step")
@pytest.mark.scenario("prompt-scaffolding", "Complete")
@pytest.mark.scenario("prompt-scaffolding", "Tests that fail")
def test_prompt_add_and_complete(
    run: Run, configured: Instance, make_kata: MakeKata, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Add placeholders, refuse them, complete the written prompt, and report the check."""
    path = make_kata("sh/pool", kata_id="k1", steps=("01-pool",))
    toml = path / "kata.toml"
    toml.write_text(
        toml.read_text().replace('"python"', '"bash"').replace('"pytest"', '"sh test.sh"')
    )
    step = path / "steps/01-pool"

    added = run("prompt", "add", "sh/pool", "1", "workers")
    assert added.code == 0, added.err
    assert "prompts/02-workers" in added.out
    monkeypatch.chdir(step)
    assert run("prompt", "add", "reset").code == 0
    assert (step / "prompts/03-reset/reset.sh").exists()
    refused = run("prompt", "complete", "2")
    assert refused.code == 1
    assert "still the placeholder" in refused.err
    assert "<kata> <step> <slug>" in run("prompt", "add", "sh/pool", "x").err

    workers = step / "prompts/02-workers"
    (workers / "PROMPT.md").write_text("- print done\n")
    (workers / ".reference/workers.sh").write_text("echo done\n")
    answer = {  # every request gets all four parts; each takes the one it asked for
        "brief": "workers.sh prints done",
        "prompt": "# Workers\n\nPrint `done`.\n",
        "tests": [{"path": "test.sh", "contents": "sh workers.sh | grep -qx done\n"}],
        "implementation": [{"path": "workers.sh", "contents": "# print done\n"}],
    }
    seen: list[str] = []
    completed = run("prompt", "complete", "2", transport=completions(answer, seen))
    assert completed.code == 0, completed.err
    assert "Wrote .reference/BRIEF.md, workers.sh, test.sh, PROMPT.md" in completed.out
    assert "tests pass with the reference and fail with the stubs" in completed.out
    assert "print done" in seen[0]
    assert "-> openai-compatible" not in completed.err

    only = run("prompt", "complete", "2", "--brief", "--prompt", transport=completions(answer))
    assert only.code == 0, only.err
    assert "Wrote .reference/BRIEF.md, PROMPT.md" in only.out
    assert "not checked" in only.out

    verbose = run("prompt", "complete", "2", "--verbose", transport=completions(answer))
    assert verbose.code == 0, verbose.err
    assert "asking for ['brief']" in verbose.err
    assert "<- 200 after" in verbose.err
    assert "workers.sh prints done" in verbose.err  # the server's reply, as sent

    lazy = {**answer, "implementation": [{"path": "workers.sh", "contents": "echo done\n"}]}
    warned = run("prompt", "complete", "sh/pool", "1", "2", transport=completions(lazy))
    assert warned.code == 0
    assert "do not need the solution" in warned.err

    broken = {**answer, "tests": [{"path": "test.sh", "contents": "echo boom; exit 1\n"}]}
    failed = run("prompt", "complete", "2", transport=completions(broken))
    assert failed.code == 1
    assert "boom" in failed.out


class FakeTerminal(Plain):
    """A terminal that records the panes asked for, and can fail."""

    name: str | None = "fake"

    def __init__(self, failure: str | None = None) -> None:
        self.panes: list[Path] = []
        self.failure = failure

    def open_pane(self, folder: Path, *, direction: str = "down") -> str | None:
        """Record the folder; answer with the set failure."""
        del direction
        self.panes.append(folder)
        return self.failure


@pytest.mark.scenario("terminal-pane", "Start opens a pane")
@pytest.mark.scenario("terminal-pane", "No pane")
def test_start_opens_a_pane_in_the_workspace(
    run: Run, make_kata: MakeKata, instance: Instance
) -> None:
    """`start` opens a pane in the workspace; `--no-pane` and `advance` do not."""
    make_kata("python/fizzbuzz", kata_id="k1")
    terminal = FakeTerminal()

    assert run("start", "python/fizzbuzz", terminal=terminal).code == 0
    run("park")
    run("start", "python/fizzbuzz", "--no-pane", terminal=terminal)

    assert terminal.panes == [instance.work_dir / "python/fizzbuzz"]


@pytest.mark.scenario("terminal-pane", "cmux fails")
def test_a_pane_that_fails_does_not_fail_start(run: Run, make_kata: MakeKata) -> None:
    """The terminal's reason is one line on stderr; `start` still succeeds."""
    make_kata("python/fizzbuzz", kata_id="k1")

    started = run("start", "python/fizzbuzz", terminal=FakeTerminal("`cmux` was not found"))

    assert started.code == 0
    assert "Could not open a pane: `cmux` was not found" in started.err
    assert "running" in run("status").out


@pytest.mark.scenario("terminal-pane", "Active attempt")
@pytest.mark.scenario("terminal-pane", "No terminal")
def test_pane_on_demand(run: Run, make_kata: MakeKata, instance: Instance) -> None:
    """`pane` opens one for the active attempt or a named kata; it says why it cannot."""
    make_kata("python/fizzbuzz", kata_id="k1")
    make_kata("python/roman", kata_id="k2")
    terminal = FakeTerminal()

    assert run("pane", terminal=terminal).code == 1
    run("start", "python/fizzbuzz", "--no-pane")
    assert run("pane", terminal=terminal).code == 0
    assert run("pane", "python/roman", terminal=terminal).code == 0
    plain = run("pane")

    assert terminal.panes == [
        instance.work_dir / "python/fizzbuzz",
        instance.work_dir / "python/roman",
    ]
    assert plain.code == 1
    assert "no way to open a pane" in plain.err


@pytest.mark.scenario("practice-sessions", "Abandon and restart the step")
@pytest.mark.scenario("practice-sessions", "Abandon and restart the run")
def test_abandon_and_restart(run: Run, make_kata: MakeKata, instance: Instance) -> None:
    """`--restart` starts the kata again: the same step, or with `--run` a new run."""
    make_kata("python/fizzbuzz", kata_id="k1", steps=("01-parse", "02-evaluate"))
    run("start", "python/fizzbuzz")
    run("done", "easy")
    run("start", "python/fizzbuzz")
    terminal = FakeTerminal()

    again = run("abandon", "--restart", "--timebox", "10m", terminal=terminal)
    assert "Abandoned python/fizzbuzz step 2/2" in again.out
    assert "Started python/fizzbuzz step 2/2" in again.out
    assert terminal.panes == [instance.work_dir / "python/fizzbuzz"]
    (instance.work_dir / "python/fizzbuzz/mine.py").write_text("x")

    fresh = run("abandon", "python/fizzbuzz", "--run", "--restart", "--no-pane", terminal=terminal)
    assert "Started python/fizzbuzz step 1/2" in fresh.out
    assert not (instance.work_dir / "python/fizzbuzz/mine.py").exists()
    assert len(terminal.panes) == 1


@pytest.mark.scenario("practice-sessions", "Passing")
@pytest.mark.scenario("practice-sessions", "Test with nothing active")
def test_test_runs_the_prompts_tests(
    run: Run, make_kata: MakeKata, instance: Instance, fake_tests: FakeTests
) -> None:
    """`test` runs the Tests command in the workspace; `advance` and `done` need it green."""
    make_kata("python/fizzbuzz", kata_id="k1")
    assert run("test").code == 1
    run("start", "python/fizzbuzz")

    assert run("test").code == 0
    assert fake_tests.runs == [("pytest", instance.work_dir / "python/fizzbuzz")]
    fake_tests.code = 1
    failing = run("test")
    assert failing.code == 1
    assert "The tests fail" in failing.out
    refused = run("done", "easy")
    assert refused.code == 1
    assert "--force" in refused.err
    assert run("done", "easy", "--force").code == 0


def test_prompt_complete_output_goes_with_the_other_parts(
    run: Run, make_kata: MakeKata, configured: Instance
) -> None:
    """`--output` alone is a full run plus the output test; with `--stubs`, no LLM at all."""
    path = make_kata("python/count", kata_id="k1")
    toml = path / "kata.toml"
    toml.write_text(toml.read_text().replace('"pytest"', '"pytest -q -p no:cacheprovider"'))
    prompt = path / "steps/01-start/prompts/01-start"
    (prompt / "PROMPT.md").write_text("- notes\n")
    (prompt / ".reference").mkdir(exist_ok=True)
    (prompt / ".reference/count.py").write_text("def f() -> None:\n    pass\n\nprint('got 3')\n")
    seen: list[str] = []

    quiet = run(
        "prompt",
        "complete",
        "python/count",
        "1",
        "1",
        "--stubs",
        "--output",
        transport=completions({}, seen),
    )
    assert quiet.code == 0, quiet.err
    assert "Wrote count.py, test_structure.py, test_output.py" in quiet.out
    assert seen == []
    assert "EXPECTED = ['got #']" in (prompt / "test_output.py").read_text()

    full = run(
        "prompt",
        "complete",
        "python/count",
        "1",
        "1",
        "--output",
        transport=completions({"brief": "b", "prompt": "# Do it"}, seen),
    )
    assert full.code == 0, full.err
    assert (
        "Wrote .reference/BRIEF.md, count.py, test_structure.py, test_output.py, PROMPT.md"
        in full.out
    )
