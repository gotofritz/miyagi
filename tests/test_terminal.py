"""The terminal integration: detection, cmux's commands, and failing quietly."""

import subprocess
from pathlib import Path

import pytest

from miyagi.terminal import Cmux, Plain, detect


class FakeRun:
    """Records each command; answers with a set exit status or raises."""

    def __init__(self, *, returncode: int = 0, error: Exception | None = None) -> None:
        self.calls: list[list[str]] = []
        self.returncode = returncode
        self.error = error

    def __call__(self, args: list[str]) -> subprocess.CompletedProcess[str]:
        """Record `args`, then fail or answer."""
        self.calls.append(args)
        if self.error:
            raise self.error
        return subprocess.CompletedProcess(args, self.returncode, "", "socket refused")


# @openspec terminal-integration#inside-cmux
# @openspec terminal-integration#elsewhere
# @openspec terminal-integration#turned-off
@pytest.mark.parametrize(
    ("env", "kind"),
    [
        ({"CMUX_WORKSPACE_ID": "ws1"}, Cmux),
        ({}, Plain),
        ({"CMUX_WORKSPACE_ID": "ws1", "MIYAGI_TERMINAL": "none"}, Plain),
    ],
)
def test_detect_picks_cmux_from_its_workspace_variable(env: dict[str, str], kind: type) -> None:
    """`CMUX_WORKSPACE_ID` means cmux; `MIYAGI_TERMINAL=none` turns it off."""
    assert isinstance(detect(env), kind)


# @openspec terminal-integration#elsewhere
def test_plain_does_nothing_and_succeeds() -> None:
    """Outside a known terminal every action is a no-op."""
    plain = Plain()

    assert plain.name is None
    assert plain.open_pane(Path("/w")) is None
    assert plain.send("x") is None
    assert plain.notify(title="t", body="b") is None
    assert plain.set_status("s") is None
    assert plain.clear_status() is None


# @openspec terminal-integration#open-a-pane
# @openspec terminal-integration#status
def test_cmux_commands() -> None:
    """Each action is one `cmux` argument list, the folder shell-quoted in `cd`."""
    run = FakeRun()
    cmux = Cmux(run=run)

    cmux.open_pane(Path("/home/u/my katas/work/python/fizzbuzz"))
    cmux.send("pytest")
    cmux.notify(title="Timebox up", body="fizzbuzz")
    cmux.set_status("fizzbuzz 1/3")
    cmux.clear_status()

    assert run.calls == [
        [
            "cmux",
            "new-pane",
            "--direction",
            "down",
            "--command",
            "cd '/home/u/my katas/work/python/fizzbuzz'",
        ],
        ["cmux", "send", "pytest"],
        ["cmux", "notify", "--title", "Timebox up", "--body", "fizzbuzz"],
        ["cmux", "set-status", "miyagi", "fizzbuzz 1/3"],
        ["cmux", "clear-status", "miyagi"],
    ]


# @openspec terminal-integration#cmux-missing
@pytest.mark.parametrize(
    ("run", "reason"),
    [
        (FakeRun(error=FileNotFoundError()), "`cmux` was not found"),
        (FakeRun(error=subprocess.TimeoutExpired("cmux", 5)), "`cmux` took more than 5 s"),
        (FakeRun(returncode=1), "`cmux new-pane` failed: socket refused"),
    ],
)
def test_cmux_failures_become_a_reason(run: FakeRun, reason: str) -> None:
    """A failing command never raises; it returns one line saying why."""
    assert Cmux(run=run).open_pane(Path("/w")) == reason
