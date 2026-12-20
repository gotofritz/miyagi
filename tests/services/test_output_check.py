"""The output comparison inside a generated `test_output.py`."""

import subprocess
import sys
from pathlib import Path

import pytest

from miyagi.services.output_check import normalise, output_test


def test_normalise_sorts_lines_and_masks_numbers() -> None:
    """Order and numbers do not matter; blank lines and spacing at the ends neither."""
    assert normalise("Took 1.25 s\n  Read 10 from a.com\n\nRead 12 from b.com\n") == [
        "Read # from a.com",
        "Read # from b.com",
        "Took # s",
    ]


@pytest.mark.scenario("prompt-scaffolding", "Concurrent order and timings")
def test_output_test_passes_on_the_same_lines_in_another_order(tmp_path: Path) -> None:
    """The generated test runs the practiser's script and compares normalised output."""
    reference = "Read 10 from a.com\nRead 12 from b.com\nTook 1.2 s\n"
    (tmp_path / "test_output.py").write_text(output_test("threads.py", reference))
    run = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", str(tmp_path)]

    (tmp_path / "threads.py").write_text(
        "print('Read 13 from b.com')\nprint('Read 9 from a.com')\nprint('Took 0.9 s')\n"
    )
    assert subprocess.run(run, capture_output=True, check=False).returncode == 0

    (tmp_path / "threads.py").write_text("print('Read 13 from b.com')\n")
    failing = subprocess.run(run, capture_output=True, text=True, check=False)
    assert failing.returncode == 1
    assert "Read # from a.com" in failing.stdout
