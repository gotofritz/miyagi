"""The checks inside a generated `test_structure.py`: signatures and imported names used."""

from pathlib import Path

import pytest

from miyagi.services.structure_check import missing_uses, shape_problems, signatures, uses

REFERENCE = """\
import threading
from concurrent import futures
from concurrent.futures import ThreadPoolExecutor as Pool

import httpx

state = threading.local()


def get_client() -> httpx.Client:
    if not hasattr(state, "client"):
        state.client = httpx.Client()
    return state.client


async def download_all(sites: list[str], *, workers: int = 5) -> None:
    with Pool(max_workers=workers) as executor:
        executor.map(print, sites)
    futures.wait([])


class Downloader:
    def run(self, url: str) -> bytes:
        return threading.local()
"""


def test_signatures_cover_functions_classes_and_methods() -> None:
    """Every top-level def and class, and every method, with its parameters and return."""
    assert signatures(REFERENCE) == {
        "get_client": "() -> httpx.Client",
        "download_all": "(sites: list[str], *, workers: int=5) -> None",
        "Downloader": "class",
        "Downloader.run": "(self, url: str) -> bytes",
    }


def test_uses_are_imported_names_in_function_bodies_resolved() -> None:
    """Only uses inside bodies count, each resolved to its full import path."""
    found = uses(REFERENCE)

    assert {
        "httpx.Client",
        "concurrent.futures.ThreadPoolExecutor",
        "concurrent.futures.wait",
        "threading.local",
    } <= found
    assert "print" not in found
    assert not any(name.startswith("executor") for name in found)


def test_uses_of_module_level_code_do_not_count() -> None:
    """`state = threading.local()` at module level, as a stub keeps it, uses nothing."""
    assert uses("import threading\nstate = threading.local()\n\ndef f():\n    pass\n") == set()


@pytest.mark.parametrize(
    ("code", "problem"),
    [
        ("def other():\n    pass\n", "work.py: `f` is missing"),
        ("def f(site):\n    pass\n", "work.py: `f` should be `f(url: str) -> None`, not `f(site)`"),
        ("def f(url: str) -> None:\n    pass\n", None),
        ("def f(:\n", "work.py does not parse"),
    ],
)
def test_shape_problems(tmp_path: Path, code: str, problem: str | None) -> None:
    """Each missing or different definition is one line naming it."""
    (tmp_path / "work.py").write_text(code)

    found = shape_problems({"work.py": {"f": "(url: str) -> None"}}, tmp_path)

    assert found == ([problem] if problem else [])


def test_shape_problems_for_a_missing_file(tmp_path: Path) -> None:
    """A file the reference has and the practiser does not is reported."""
    assert shape_problems({"work.py": {}}, tmp_path) == ["work.py is missing"]


def test_missing_uses_accepts_any_spelling_of_the_import(tmp_path: Path) -> None:
    """`from concurrent import futures; futures.ThreadPoolExecutor` counts."""
    (tmp_path / "a.py").write_text(
        "from concurrent import futures\n\ndef f():\n    futures.ThreadPoolExecutor()\n"
    )
    required = ["concurrent.futures.ThreadPoolExecutor", "threading.local"]

    assert missing_uses(required, ["a.py", "absent.py"], tmp_path) == ["threading.local"]
