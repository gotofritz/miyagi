"""The check of a generated `test_output.py`, which is this file plus its data.

`miyagi prompt complete --output` records what the reference script prints
and writes this source with `SCRIPT` and `EXPECTED` filled in. Lines are
compared stripped, sorted and with every number masked, so the order of
concurrent work and timings do not matter. Standard library only.
"""

import re
import subprocess
import sys
from pathlib import Path

HEADER = (
    "# Written by `miyagi prompt complete --output` from the reference; rewritten on every run.\n"
)
NUMBER = re.compile(r"\d+(?:\.\d+)?")
TIMEOUT_S = 120

# Filled in by miyagi for each prompt.
SCRIPT = ""
EXPECTED: list[str] = []


def normalise(output: str) -> list[str]:
    """The non-blank lines, stripped, numbers as `#`, sorted."""
    return sorted(NUMBER.sub("#", line.strip()) for line in output.splitlines() if line.strip())


def output_test(script: str, reference_output: str) -> str:
    """The source of `test_output.py` for `script`, expecting what the reference printed."""
    data = f"\n\nSCRIPT = {script!r}\nEXPECTED = {normalise(reference_output)!r}\n"
    return HEADER + Path(__file__).read_text() + data


def test_output() -> None:
    """The practiser's script prints what the reference did, in any order, any numbers."""
    folder = Path(__file__).parent
    done = subprocess.run(
        [sys.executable, SCRIPT],
        cwd=folder,
        capture_output=True,
        text=True,
        timeout=TIMEOUT_S,
        check=False,
    )
    assert normalise(done.stdout) == EXPECTED, done.stderr
