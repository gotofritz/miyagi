"""Python stubs built from a reference with `ast`, no LLM."""

import subprocess
import sys
from pathlib import Path

import pytest

from miyagi.services.stubs import python_stub, script_dependencies, structure_test

REFERENCE = '''\
# /// script
# dependencies = ["httpx"]
# ///
"""Fetch pages."""

import threading
from collections.abc import Iterable

import httpx

Urls = Iterable[str]
TIMEOUT = 5
_local = threading.local()


def session() -> httpx.Client:
    """One client per thread."""
    if not hasattr(_local, "client"):
        _local.client = httpx.Client(timeout=TIMEOUT)
    return _local.client


@staticmethod
async def fetch_all(urls: Urls, *, limit: int = 3) -> list[bytes]:
    return [session().get(u).content for u in urls]


class Pool:
    """A fixed set of workers."""

    size: int = 4

    def __init__(self, size: int) -> None:
        self.size = size

    @property
    def busy(self) -> bool:
        """Whether every worker is taken."""
        return False


if __name__ == "__main__":
    print(fetch_all(["a"]))
'''

EXPECTED = '''\
# /// script
# dependencies = ["httpx"]
# ///
"""Fetch pages."""
import threading
from collections.abc import Iterable
import httpx
Urls = Iterable[str]
TIMEOUT = 5
_local = threading.local()

def session() -> httpx.Client:
    """One client per thread."""
    pass

@staticmethod
async def fetch_all(urls: Urls, *, limit: int=3) -> list[bytes]:
    pass

class Pool:
    """A fixed set of workers."""
    size: int = 4

    def __init__(self, size: int) -> None:
        pass

    @property
    def busy(self) -> bool:
        """Whether every worker is taken."""
        pass
'''


@pytest.mark.scenario("prompt-scaffolding", "Stubs from the reference")
def test_signatures_and_docstrings_stay_bodies_go() -> None:
    """Every def keeps its signature and docstring; variables stay; bodies and main go."""
    assert python_stub(REFERENCE) == EXPECTED


def test_module_level_variables_are_kept() -> None:
    """Every module-level assignment stays, used in a signature or not; other code goes."""
    stub = python_stub(
        "A = int\nB: int = 2\nC, D = 1, 2\nprint(B)\n\ndef f(x: A) -> None:\n    return B\n"
    )

    assert stub is not None
    assert "A = int" in stub
    assert "B: int = 2" in stub
    assert "C, D = (1, 2)" in stub
    assert "print" not in stub


def test_not_python_gives_none() -> None:
    """Source that does not parse gives no stub, so the LLM can try."""
    assert python_stub("def broken(:\n") is None


def test_script_dependencies_come_from_the_pep_723_block() -> None:
    """The `dependencies` of a leading `# /// script` block; none without one."""
    assert script_dependencies(REFERENCE) == ["httpx"]
    assert script_dependencies("import os\n") == []
    assert script_dependencies("# /// script\n# dependencies = [\n#   'a>=1',\n# ]\n# ///\n") == [
        "a>=1"
    ]


THREADS = """\
import threading
from concurrent.futures import ThreadPoolExecutor

import httpx

state = threading.local()


def download_site(url: str) -> None:
    with httpx.Client() as client:
        print(len(client.get(url).content))


def download_all_sites(sites: list[str]) -> None:
    with ThreadPoolExecutor(max_workers=5) as executor:
        executor.map(download_site, sites)
"""

SEQUENTIAL = """\
import httpx


def download_site(url: str) -> None:
    with httpx.Client() as client:
        print(len(client.get(url).content))
"""


def _pytest(folder: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", str(folder)],
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.mark.scenario("prompt-scaffolding", "Missing function")
@pytest.mark.scenario("prompt-scaffolding", "Different parameters")
@pytest.mark.scenario("prompt-scaffolding", "Technique used")
@pytest.mark.scenario("prompt-scaffolding", "Stubs alone")
def test_structure_test_passes_the_reference_and_fails_the_stub(tmp_path: Path) -> None:
    """Only what this prompt adds is required; the stub fails it, other spellings pass."""
    source = structure_test([("threads.py", THREADS)], previous=[("seq.py", SEQUENTIAL)])
    assert "concurrent.futures.ThreadPoolExecutor" in source
    assert "'httpx.Client'" not in source  # the previous prompt already used it
    (tmp_path / "test_structure.py").write_text(source)

    (tmp_path / "threads.py").write_text(THREADS)
    assert _pytest(tmp_path).returncode == 0

    (tmp_path / "threads.py").write_text(python_stub(THREADS) or "")
    stub = _pytest(tmp_path)
    assert stub.returncode == 1
    assert "not used in any function: concurrent.futures.ThreadPoolExecutor" in stub.stdout

    other = THREADS.replace(
        "from concurrent.futures import ThreadPoolExecutor", "import concurrent.futures"
    ).replace("with ThreadPoolExecutor(", "with concurrent.futures.ThreadPoolExecutor(")
    (tmp_path / "threads.py").write_text(
        other.replace("def download_site(url: str)", "def download_site(site)")
    )
    changed = _pytest(tmp_path)
    assert "`download_site` should be `download_site(url: str) -> None`" in changed.stdout
    assert "not used in any function" not in changed.stdout
    (tmp_path / "threads.py").write_text("")
    assert "`download_all_sites` is missing" in _pytest(tmp_path).stdout


def test_structure_test_without_a_previous_prompt_needs_every_use() -> None:
    """Prompt 1 of a step requires every imported name its functions use."""
    source = structure_test([("seq.py", SEQUENTIAL)], previous=[])

    assert "USES = ['httpx.Client']" in source
