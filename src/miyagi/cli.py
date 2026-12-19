"""The `miyagi` command: parse the arguments, call a service, print the result."""

import argparse
import os
import sys
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING

from miyagi import MiyagiError, __version__
from miyagi.clock import Clock, SystemClock, local
from miyagi.durations import format_duration, parse_duration
from miyagi.instance import find_instance, init_instance
from miyagi.services import (
    OUTCOMES,
    Ctx,
    TestRunner,
    catalogue,
    log,
    open_ctx,
    schedule,
    sessions,
)
from miyagi.services.verify import verify
from miyagi.terminal import Terminal, detect

if TYPE_CHECKING:
    import httpx2
from miyagi.services.catalogue import KataView
from miyagi.services.scaffold import add_prompt, complete_prompt, find_step
from miyagi.services.sessions import AttemptView

LOG_ACTIONS = ("add", "edit", "rm")


def main(
    argv: list[str] | None = None,
    *,
    clock: Clock | None = None,
    transport: httpx2.BaseTransport | None = None,
    terminal: Terminal | None = None,
    run_tests: TestRunner | None = None,
) -> int:
    """Run one command; the exit status. The keyword arguments stand in for tests."""
    args = _parser().parse_args(_split_log_actions(sys.argv[1:] if argv is None else argv))
    args.transport = transport
    args.terminal = terminal or detect(os.environ)
    if args.command is None:
        _parser().print_help(sys.stderr)
        return 2
    try:
        if args.command == "init":
            instance = init_instance(Path(args.path or Path.cwd()).resolve())
            print(f"Made an instance in {instance.root}")
            return 0
        instance = find_instance(root=args.root, env=os.environ, cwd=Path.cwd())
        if args.command == "serve":
            # Imported here so the other commands start without loading the web stack.
            from miyagi.web.serve import serve

            serve(instance, port=args.port)
            return 0
        ctx = open_ctx(instance, clock or SystemClock(), run_tests=run_tests)
        try:
            code = COMMANDS[args.command](ctx, args)
        finally:
            ctx.conn.close()
        for warning in ctx.warnings:
            print(f"miyagi: {warning}", file=sys.stderr)
    except MiyagiError as error:
        print(f"miyagi: {error}", file=sys.stderr)
        return 1
    return code


def run() -> None:
    """The console script."""
    sys.exit(main())


def _split_log_actions(argv: list[str]) -> list[str]:
    """`log add …` becomes `log-add …`, so `log <selector>` can stay positional."""
    for i, token in enumerate(argv[:-1]):
        if token == "log" and argv[i + 1] in LOG_ACTIONS and (i == 0 or argv[i - 1] != "--root"):
            return [*argv[:i], f"log-{argv[i + 1]}", *argv[i + 2 :]]
    return argv


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="miyagi", description="Prepare, time, record and schedule programming katas."
    )
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument(
        "--root", type=Path, help="the instance folder (else MIYAGI_ROOT, else the nearest)"
    )
    sub = parser.add_subparsers(dest="command", metavar="<command>")

    def command(name: str, help_text: str) -> argparse.ArgumentParser:
        return sub.add_parser(name, help=help_text, description=help_text)

    p = command("init", "make an instance here or in PATH")
    p.add_argument("path", nargs="?")

    p = command("new", "create a kata")
    p.add_argument("kata", help="<skillset>/<kata>")
    p.add_argument("--title")
    p.add_argument("--description", default="")
    p.add_argument("--language", default="")
    p.add_argument("--test-command", default="")

    p = command("step", "add, move or remove a kata's steps")
    steps = p.add_subparsers(dest="action", metavar="<action>", required=True)
    s = steps.add_parser("add", help="add a step, at the end or --at a position")
    s.add_argument("kata")
    s.add_argument("slug")
    s.add_argument("--at", type=int)
    s = steps.add_parser("mv", help="move a step to another position")
    s.add_argument("kata")
    s.add_argument("from_position", type=int)
    s.add_argument("to_position", type=int)
    s = steps.add_parser("rm", help="remove a step")
    s.add_argument("kata")
    s.add_argument("position", type=int)

    command("source-check", "report invalid kata definitions")
    p = command("list", "list katas with their practice and schedule")
    p.add_argument("skillset", nargs="?")
    p = command("show", "show a kata")
    p.add_argument("kata")
    p = command("mv", "move or rename a kata")
    p.add_argument("source")
    p.add_argument("target")
    p = command("rm", "delete a kata, keeping its history")
    p.add_argument("kata")
    p.add_argument("--yes", action="store_true", help="do not ask")

    p = command("start", "start or continue a kata")
    p.add_argument("kata")
    _start_options(p)
    p = command("advance", "move to the active step's next prompt once its tests pass")
    p.add_argument("--force", action="store_true", help="even if the tests fail")
    command("test", "run the active prompt's tests in the workspace")
    command("pause", "pause the running attempt")
    command("resume", "resume the paused attempt")
    command("park", "stop for now; continue another day")
    p = command("done", "finish the active step")
    p.add_argument("outcome", help=" | ".join(OUTCOMES))
    p.add_argument("--note", default="")
    p.add_argument("--force", action="store_true", help="even if the tests fail")
    p = command("abandon", "discard the current attempt, or --run the whole run")
    p.add_argument("kata", nargs="?", help="default: the active one")
    p.add_argument("--run", action="store_true", dest="whole_run")
    p.add_argument("--restart", action="store_true", help="then start the kata again")
    _start_options(p)
    p = command("pane", "open a terminal pane in the active or named kata's workspace")
    p.add_argument("kata", nargs="?", help="default: the active one")
    command("status", "show the active and parked attempts")
    command("reveal", "show the active step's reference implementation")

    p = command("log", "show runs; also `log add|edit|rm`")
    p.add_argument("selector", nargs="?", help="<skillset> or <skillset>/<kata>")
    p.add_argument("--limit", type=int, default=20)
    p.add_argument("--all", action="store_const", const=None, dest="limit")
    p = command("log-add", "log a run done without the timer")
    p.add_argument("kata")
    p.add_argument("outcome", help=" | ".join(OUTCOMES))
    p.add_argument("--duration", required=True)
    p.add_argument("--at", type=datetime.fromisoformat, help="when it ended, default now")
    p.add_argument("--note", default="")
    p = command("log-edit", "correct a result: <run> or <run>.<step>")
    p.add_argument("id")
    p.add_argument("--outcome")
    p.add_argument("--duration")
    p.add_argument("--note")
    p = command("log-rm", "delete a run")
    p.add_argument("run", type=int)
    p.add_argument("--yes", action="store_true", help="do not ask")

    p = command("stats", "practice summary")
    p.add_argument("skillset", nargs="?")
    p = command("next", "what to practise next")
    p.add_argument("skillset", nargs="?")
    p.add_argument("-n", type=int, default=5, dest="count")

    p = command("prompt", "add a prompt with placeholders, or complete one with an LLM")
    prompts = p.add_subparsers(dest="action", metavar="<action>", required=True)
    s = prompts.add_parser("add", help="add a prompt: [<kata> <step>] <slug>")
    s.add_argument("where", nargs="+", metavar="[<kata> <step>] <slug>")
    s.add_argument("--at", type=int, help="position in the step, default the end")
    s = prompts.add_parser("complete", help="write tests, PROMPT.md and stubs: [<kata> <step>] <n>")
    s.add_argument("where", nargs="+", metavar="[<kata> <step>] <n>")
    s.add_argument("--timeout", type=float, default=120, help="seconds per test run, default 120")
    s.add_argument(
        "--verbose", action="store_true", help="print each request and the raw reply to stderr"
    )
    for flag, part in (
        ("--brief", "the brief, saved as .reference/BRIEF.md"),
        ("--stubs", "the stubs the practiser starts from"),
        ("--tests", "the tests"),
        ("--prompt", "the finished PROMPT.md"),
    ):
        s.add_argument(flag, action="store_true", help=f"only {part} (combine freely; none: all)")
    s.add_argument(
        "--output",
        action="store_true",
        help="also write test_output.py from what the Python reference prints",
    )
    p = command(
        "source-verify", "run each prompt's tests against its reference, in a scratch folder"
    )
    p.add_argument("kata")
    p.add_argument("--timeout", type=float, default=120, help="seconds per prompt, default 120")
    p = command("llm", "check the LLM providers")
    p.add_argument("action", choices=("check",))

    p = command("serve", "serve the web UI on 127.0.0.1")
    p.add_argument("--port", type=int, default=7531)
    return parser


def _start_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--timebox", type=_duration, help="how long this sitting is meant to be")
    parser.add_argument(
        "--no-pane", action="store_false", dest="pane", help="do not open a terminal pane"
    )


def _duration(text: str) -> int:
    try:
        return parse_duration(text)
    except MiyagiError as error:
        raise argparse.ArgumentTypeError(str(error)) from None


def _confirm(question: str) -> bool:
    try:
        return input(f"{question} [y/N] ").strip().lower() in ("y", "yes")
    except EOFError:
        return False


def _when(moment: datetime) -> str:
    return local(moment).strftime("%Y-%m-%d %H:%M")


def _attempt_line(attempt: AttemptView) -> str:
    state = "running" if attempt.running else "paused" if attempt.state == "active" else "parked"
    line = (
        f"{sessions.describe(attempt)} ({attempt.step_slug}), {state}, "
        f"{format_duration(attempt.duration_s)} so far"
    )
    if attempt.timebox_left_s is not None:
        left = attempt.timebox_left_s
        line += (
            f", timebox {format_duration(left)} left"
            if left >= 0
            else f", timebox overrun by {format_duration(-left)}"
        )
    return line


def _schedule_text(view: KataView) -> str:
    if view.schedule.box is None:
        return "never practised, due now"
    return f"box {view.schedule.box}, due on {view.schedule.due}"


def _summary_text(summary: log.Summary) -> str:
    if summary.runs == 0:
        return "no runs"
    runs = "1 run" if summary.runs == 1 else f"{summary.runs} runs"
    assert summary.last_practised is not None  # there is a run
    return f"{runs}, last {summary.last_outcome} on {local(summary.last_practised).date()}"


def _progress_text(progress: sessions.Progress | None) -> str:
    if progress is None:
        return ""
    parked = " (parked)" if progress.parked else ""
    return f", in progress: step {progress.next_step}/{progress.step_count}{parked}"


def _new(ctx: Ctx, args: argparse.Namespace) -> int:
    kata = catalogue.new_kata(
        ctx,
        args.kata,
        title=args.title,
        description=args.description,
        language=args.language,
        test_command=args.test_command,
    )
    print(f"Created {kata.address} in {kata.path}")
    return 0


def _step(ctx: Ctx, args: argparse.Namespace) -> int:
    if args.action == "add":
        step = catalogue.add_step(ctx, args.kata, args.slug, position=args.at)
        print(f"Added {step.path}")
    elif args.action == "mv":
        catalogue.move_step(
            ctx, args.kata, from_position=args.from_position, to_position=args.to_position
        )
        print(f"Moved step {args.from_position} to {args.to_position}")
    else:
        catalogue.remove_step(ctx, args.kata, args.position)
        print(f"Removed step {args.position}")
    return 0


def _check(ctx: Ctx, _: argparse.Namespace) -> int:
    problems = catalogue.check(ctx)
    for problem in problems:
        print(f"{problem.path.relative_to(ctx.instance.root)}: {problem.message}")
    if not problems:
        print("All katas are valid.")
    return 1 if problems else 0


def _list(ctx: Ctx, args: argparse.Namespace) -> int:
    views = catalogue.overview(ctx, args.skillset)
    if not views:
        print("No katas yet: `miyagi new <skillset>/<kata>` makes one.")
    skillset = None
    for view in views:
        if view.kata.skillset != skillset:
            skillset = view.kata.skillset
            print(skillset)
        steps = len(view.kata.steps)
        print(
            f"  {view.kata.name}  {view.kata.title}  {steps} step{'s' * (steps != 1)}  "
            f"{_summary_text(view.summary)}  {_schedule_text(view)}{_progress_text(view.progress)}"
        )
    return 0


def _show(ctx: Ctx, args: argparse.Namespace) -> int:
    view = catalogue.kata_view(ctx, args.kata)
    kata = view.kata
    print(f"{kata.address}: {kata.title}")
    if kata.description:
        print(kata.description)
    print(f"language: {kata.language or '-'}   tests: {kata.test_command or '-'}")
    print(f"practice: {_summary_text(view.summary)}")
    print(f"schedule: {_schedule_text(view)}{_progress_text(view.progress)}")
    print("steps:")
    for step in kata.steps:
        if not step.prompts:
            print(f"  {step.index}. {step.slug}  (no prompts yet)")
            continue
        starters = step.starter_files()
        print(f"  {step.index}. {step.slug}" + (f"  ({', '.join(starters)})" if starters else ""))
        for prompt in step.prompts:
            print(f"     {prompt.index}. {prompt.slug}  ({', '.join(prompt.files())})")
    return 0


def _mv(ctx: Ctx, args: argparse.Namespace) -> int:
    kata = catalogue.move_kata(ctx, args.source, args.target)
    print(f"Moved to {kata.address}")
    return 0


def _rm(ctx: Ctx, args: argparse.Namespace) -> int:
    kata = ctx.kata(args.kata)
    if not (args.yes or _confirm(f"Delete {kata.address}? Its history is kept.")):
        print("Nothing deleted.")
        return 0
    catalogue.remove_kata(ctx, kata.address)
    print(f"Deleted {kata.address}")
    return 0


def _start(ctx: Ctx, args: argparse.Namespace) -> int:
    started = sessions.start(ctx, args.kata, timebox_s=args.timebox)
    verb = "Continuing" if started.continued else "Started"
    print(f"{verb} {_attempt_line(started.attempt)}")
    print(f"Workspace: {started.workspace}")
    print(f"Tests: {started.test_command or '-'}\n")
    print(started.prompt)
    if args.pane and (failure := args.terminal.open_pane(started.workspace)):
        print(f"miyagi: Could not open a pane: {failure}", file=sys.stderr)
    return 0


def _pane(ctx: Ctx, args: argparse.Namespace) -> int:
    terminal: Terminal = args.terminal
    if terminal.name is None:
        raise MiyagiError("no way to open a pane in this terminal (miyagi knows cmux)")
    address = args.kata or _active_address(ctx)
    if address is None:
        raise MiyagiError("no attempt is active; name a kata")
    if failure := terminal.open_pane(sessions.workspace(ctx, ctx.kata(address))):
        raise MiyagiError(f"could not open a pane: {failure}")
    return 0


def _active_address(ctx: Ctx) -> str | None:
    active = sessions.status(ctx).active
    return active.address if active else None


def _advance(ctx: Ctx, args: argparse.Namespace) -> int:
    advanced = sessions.advance(ctx, force=args.force)
    print(f"Advanced {_attempt_line(advanced.attempt)}")
    print(f"Workspace: {advanced.workspace}")
    print(f"Tests: {advanced.test_command or '-'}\n")
    print(advanced.prompt)
    return 0


def _test(ctx: Ctx, _: argparse.Namespace) -> int:
    passed = sessions.run_tests(ctx)
    if passed is None:
        print("This kata has no test command.")
        return 0
    print("The tests pass." if passed else "The tests fail.")
    return 0 if passed else 1


def _pause(ctx: Ctx, _: argparse.Namespace) -> int:
    print(_attempt_line(sessions.pause(ctx)))
    return 0


def _resume(ctx: Ctx, _: argparse.Namespace) -> int:
    print(_attempt_line(sessions.resume(ctx)))
    return 0


def _park(ctx: Ctx, _: argparse.Namespace) -> int:
    print(_attempt_line(sessions.park(ctx)))
    return 0


def _done(ctx: Ctx, args: argparse.Namespace) -> int:
    finished = sessions.done(ctx, args.outcome, note=args.note, force=args.force)
    attempt = finished.attempt
    line = f"{sessions.describe(attempt)}: {args.outcome} in {format_duration(attempt.duration_s)}"
    if finished.run_complete:
        line += f"; run complete: {finished.run_outcome}"
    else:
        line += f"; step {attempt.step_index + 1}/{attempt.step_count} next"
    print(line)
    return 0


def _abandon(ctx: Ctx, args: argparse.Namespace) -> int:
    address = args.kata or _active_address(ctx)
    print(sessions.abandon(ctx, args.kata, whole_run=args.whole_run))
    if args.restart and address is not None:
        args.kata = address
        return _start(ctx, args)
    return 0


def _status(ctx: Ctx, _: argparse.Namespace) -> int:
    status = sessions.status(ctx)
    if status.active is None and not status.parked:
        print("No attempt is active or parked.")
    if status.active is not None:
        print(f"Active: {_attempt_line(status.active)}")
    for attempt in status.parked:
        print(f"Parked: {_attempt_line(attempt)}")
    return 0


def _reveal(ctx: Ctx, _: argparse.Namespace) -> int:
    for name, contents in sessions.reveal(ctx):
        print(f"==> {name} <==\n{contents}")
    return 0


def _log(ctx: Ctx, args: argparse.Namespace) -> int:
    records = log.history(ctx, args.selector, limit=args.limit)
    if not records:
        print("Nothing logged yet.")
    for record in records:
        deleted = " (deleted)" if record.deleted else ""
        print(
            f"#{record.id}  {_when(record.finished_at)}  {record.address}{deleted}  "
            f"{format_duration(record.duration_s)}  {record.outcome}"
        )
        for step in record.steps:
            extra = "  revealed" if step.revealed else ""
            extra += f"  {step.prompts}" if step.prompts else ""
            extra += f"  {step.note}" if step.note else ""
            print(
                f"  {step.id}  {step.step_slug}  {step.outcome}  "
                f"{format_duration(step.duration_s)}{extra}"
            )
    return 0


def _log_add(ctx: Ctx, args: argparse.Namespace) -> int:
    at = args.at.astimezone() if args.at else None
    record = log.add(
        ctx,
        args.kata,
        args.outcome,
        duration_s=parse_duration(args.duration),
        at=at,
        note=args.note,
    )
    print(f"Logged run #{record.id}: {record.address} {record.outcome}")
    return 0


def _log_edit(ctx: Ctx, args: argparse.Namespace) -> int:
    if args.outcome is None and args.duration is None and args.note is None:
        raise MiyagiError("nothing to change: give --outcome, --duration or --note")
    duration = parse_duration(args.duration) if args.duration else None
    record = log.edit(ctx, args.id, outcome=args.outcome, duration_s=duration, note=args.note)
    print(f"Run #{record.id} is now {record.outcome}, {format_duration(record.duration_s)}")
    return 0


def _log_rm(ctx: Ctx, args: argparse.Namespace) -> int:
    if not (args.yes or _confirm(f"Delete run #{args.run}?")):
        print("Nothing deleted.")
        return 0
    log.delete(ctx, args.run)
    print(f"Deleted run #{args.run}")
    return 0


def _stats(ctx: Ctx, args: argparse.Namespace) -> int:
    stats = log.stats(ctx, args.skillset)
    for row in stats.rows:
        if row.summary.runs:
            median = format_duration(row.summary.median_s or 0)
            counts = ", ".join(f"{n} {o}" for o, n in row.summary.counts.items() if n)
            progress = f", at step {row.next_step}/{row.step_count}" if row.next_step else ""
            print(
                f"{row.address}: {_summary_text(row.summary)} ({counts}), median {median}{progress}"
            )
    print(f"Total: {_summary_text(stats.total)}")
    if stats.never:
        print(f"Never practised: {', '.join(stats.never)}")
    return 0


def _next(ctx: Ctx, args: argparse.Namespace) -> int:
    found = schedule.what_next(ctx, limit=args.count, skillset=args.skillset)
    for item in found.items:
        if item.progress is not None:
            parked = " (parked)" if item.progress.parked else ""
            print(
                f"{item.kata.address}: step {item.progress.next_step}/{item.progress.step_count}"
                f"{parked}"
            )
        elif item.kind == "due":
            print(f"{item.kata.address}: due since {item.schedule.due}")
        else:
            print(f"{item.kata.address}: never practised")
    if not found.items:
        print("Nothing to practise now.")
        if found.soonest is not None:
            print(f"{found.soonest.kata.address} is due on {found.soonest.schedule.due}.")
    return 0


def _prompt(ctx: Ctx, args: argparse.Namespace) -> int:
    usage = "<kata> <step> <slug>" if args.action == "add" else "<kata> <step> <n>"
    if len(args.where) == 3:
        address, step_text, last = args.where
        step_index = _number(step_text, "step")
    elif len(args.where) == 1:
        (last,) = args.where
        address, step_index = find_step(ctx, Path.cwd())
    else:
        raise MiyagiError(f"give {usage}, or the last one alone inside a step folder")
    if args.action == "add":
        prompt = add_prompt(ctx, address, step_index, last, position=args.at)
        print(f"Added {prompt.path}")
        print("Write the reference solution and rough notes, then `miyagi prompt complete`.")
        return 0
    # Imported here, like the web stack, so practice commands start without the LLM clients.
    from miyagi.llm.settings import make_provider, settings_for

    provider = make_provider(
        settings_for(ctx.instance, "complete"),
        env=os.environ,
        transport=args.transport,
        log=(lambda line: print(line, file=sys.stderr, flush=True)) if args.verbose else None,
    )
    flags = {"brief": args.brief, "implementation": args.stubs, "tests": args.tests}
    parts = {part for part, on in {**flags, "prompt": args.prompt}.items() if on}
    chosen = parts or (set() if args.output else None)  # --output alone writes only that
    if chosen != set():
        print(f"Asking {provider.label}; this can take a minute.", file=sys.stderr)
    done = complete_prompt(
        ctx,
        address,
        step_index,
        _number(last, "prompt"),
        provider=provider,
        timeout_s=args.timeout,
        parts=chosen,
        output=args.output,
    )
    print(f"Wrote {', '.join(done.written)} in {done.prompt.path}")
    if done.passed is None:
        print("Tests not checked: this run wrote no tests or stubs.")
        return 0
    if not done.passed:
        print("The tests fail with the reference solution:")
        print("".join(f"    {line}\n" for line in done.output.rstrip().splitlines()), end="")
        return 1
    if done.vacuous:
        print(
            "miyagi: warning: the tests pass with the stubs too, so they do not need the solution",
            file=sys.stderr,
        )
    else:
        print("The tests pass with the reference and fail with the stubs.")
    return 0


def _number(text: str, what: str) -> int:
    if not text.isdigit():
        raise MiyagiError(f"{what} must be a number, not {text!r}")
    return int(text)


def _verify(ctx: Ctx, args: argparse.Namespace) -> int:
    results = verify(ctx, args.kata, timeout_s=args.timeout)
    for result in results:
        print(f"step {result.index} {result.slug}: {'pass' if result.passed else 'FAIL'}")
        if not result.passed:
            print("".join(f"    {line}\n" for line in result.output.rstrip().splitlines()), end="")
    return 0 if all(r.passed for r in results) else 1


def _llm(ctx: Ctx, args: argparse.Namespace) -> int:
    # Imported here, like the web stack, so practice commands start without the LLM clients.
    from miyagi.llm.settings import check_jobs

    results = check_jobs(ctx.instance, env=os.environ, transport=args.transport)
    for result in results:
        print(f"{result.job}: {result.provider or 'no provider'}: {result.message}")
    return 0 if all(r.ok for r in results) else 1


COMMANDS: dict[str, Callable[[Ctx, argparse.Namespace], int]] = {
    "new": _new,
    "step": _step,
    "source-check": _check,
    "list": _list,
    "show": _show,
    "mv": _mv,
    "rm": _rm,
    "start": _start,
    "advance": _advance,
    "pause": _pause,
    "resume": _resume,
    "park": _park,
    "done": _done,
    "abandon": _abandon,
    "pane": _pane,
    "test": _test,
    "status": _status,
    "reveal": _reveal,
    "log": _log,
    "log-add": _log_add,
    "log-edit": _log_edit,
    "log-rm": _log_rm,
    "stats": _stats,
    "next": _next,
    "prompt": _prompt,
    "source-verify": _verify,
    "llm": _llm,
}
