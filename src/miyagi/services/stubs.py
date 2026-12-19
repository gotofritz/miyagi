"""Stubs of a Python reference, built with `ast`: no LLM, and always the right signatures.

Every function, class and method keeps its decorators, signature and
docstring; each body becomes `pass`. Imports and module-level variables stay;
everything else, including `if __name__ == "__main__":`, goes.
A leading PEP 723 block stays, so the stub runs with `uv run` like the
reference.
"""

import ast
import re
import tomllib
from pathlib import Path
from pprint import pformat

from miyagi.services import structure_check

HEADER = "# Written by `miyagi prompt complete` from the reference; rewritten on every run.\n"
SCRIPT_BLOCK = re.compile(r"\A(# /// script\n(?:#.*\n)*?# ///\n)")
DEFS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
KEPT = (ast.Import, ast.ImportFrom, ast.Assign, ast.AnnAssign, ast.TypeAlias, *DEFS)


def python_stub(source: str) -> str | None:
    """The stub of `source`, or None when it does not parse."""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return None
    body = [node for node in tree.body if isinstance(node, KEPT)]
    docstring = _docstring(tree.body)
    tree.body = [*([docstring] if docstring else []), *(_stub(node) for node in body)]
    block = SCRIPT_BLOCK.match(source)
    return (block[1] if block else "") + ast.unparse(tree) + "\n"


def _stub(node: ast.stmt) -> ast.stmt:
    """A def with its body emptied; a class with its methods stubbed."""
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        node.body = [n for n in (_docstring(node.body), ast.Pass()) if n is not None]
    elif isinstance(node, ast.ClassDef):
        kept = [_stub(n) for n in node.body if isinstance(n, (*DEFS, ast.AnnAssign))]
        node.body = [n for n in (_docstring(node.body), *kept) if n is not None] or [ast.Pass()]
    return node


def _docstring(body: list[ast.stmt]) -> ast.stmt | None:
    first = body[0] if body else None
    if (
        isinstance(first, ast.Expr)
        and isinstance(first.value, ast.Constant)
        and isinstance(first.value.value, str)
    ):
        return first
    return None


def script_dependencies(source: str) -> list[str]:
    """The `dependencies` of `source`'s leading PEP 723 block; none without one."""
    block = SCRIPT_BLOCK.match(source)
    if not block:
        return []
    toml = "".join(line[2:] + "\n" for line in block[1].splitlines()[1:-1])
    try:
        found = tomllib.loads(toml).get("dependencies", [])
    except tomllib.TOMLDecodeError:
        return []
    return [d for d in found if isinstance(d, str)] if isinstance(found, list) else []


def structure_test(references: list[tuple[str, str]], *, previous: list[tuple[str, str]]) -> str:
    """`test_structure.py` for a prompt: the checker plus this prompt's expectations.

    `previous` is the previous prompt's reference in the step (empty for the first):
    only imported names its functions did not use are required.
    """
    expected = {name: structure_check.signatures(text) for name, text in references}
    used = set().union(*(structure_check.uses(text) for _, text in references))
    before = set().union(*(structure_check.uses(text) for _, text in previous))
    new = used - before
    required = sorted(n for n in new if not any(m.startswith(f"{n}.") for m in new))
    checker = Path(structure_check.__file__).read_text()
    data = f"\n\nSIGNATURES = {pformat(expected)}\nUSES = {pformat(required)}\n"
    return HEADER + checker + data
