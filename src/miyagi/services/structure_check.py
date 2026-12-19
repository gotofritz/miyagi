"""The checks of a generated `test_structure.py`, which is this file plus its data.

`miyagi prompt complete` copies this source into each Python prompt's
`test_structure.py` and appends `SIGNATURES` and `USES` taken from the
reference. So it uses only the standard library, and it reads the
practiser's files without importing or running them.
"""

import ast
from pathlib import Path

# Filled in by miyagi for each prompt: {file: {name: signature}} and full import names.
SIGNATURES: dict[str, dict[str, str]] = {}
USES: list[str] = []

FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)


def signatures(source: str) -> dict[str, str]:
    """Every top-level function and class, and each method, as `(params) -> return`."""
    found: dict[str, str] = {}
    for node in ast.parse(source).body:
        if isinstance(node, FUNCTIONS):
            found[node.name] = _signature(node)
        elif isinstance(node, ast.ClassDef):
            found[node.name] = "class"
            for item in node.body:
                if isinstance(item, FUNCTIONS):
                    found[f"{node.name}.{item.name}"] = _signature(item)
    return found


def _signature(node: ast.FunctionDef | ast.AsyncFunctionDef) -> str:
    returns = f" -> {ast.unparse(node.returns)}" if node.returns else ""
    return f"({ast.unparse(node.args)}){returns}"


def uses(source: str) -> set[str]:
    """Imported names used inside function bodies, by full import path.

    `from concurrent.futures import ThreadPoolExecutor as Pool` and then
    `Pool()` in a body give `concurrent.futures.ThreadPoolExecutor`.
    """
    tree = ast.parse(source)
    bound: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.asname:
                    bound[alias.asname] = alias.name
                else:
                    root = alias.name.split(".")[0]
                    bound[root] = root
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            for alias in node.names:
                bound[alias.asname or alias.name] = f"{node.module}.{alias.name}"
    found: set[str] = set()
    for function in ast.walk(tree):
        if not isinstance(function, FUNCTIONS):
            continue
        for statement in function.body:
            for node in ast.walk(statement):
                dotted = _dotted(node)
                if dotted and dotted[0] in bound:
                    found.add(".".join([bound[dotted[0]], *dotted[1:]]))
    return found


def _dotted(node: ast.AST) -> list[str] | None:
    """`a.b.c` as `["a", "b", "c"]`; None for anything that is not a plain name chain."""
    if isinstance(node, ast.Name):
        return [node.id]
    if isinstance(node, ast.Attribute):
        inner = _dotted(node.value)
        return [*inner, node.attr] if inner else None
    return None


def shape_problems(expected: dict[str, dict[str, str]], folder: Path) -> list[str]:
    """One line for each file, definition or signature that differs from `expected`."""
    problems: list[str] = []
    for name, wanted in expected.items():
        path = folder / name
        if not path.exists():
            problems.append(f"{name} is missing")
            continue
        try:
            have = signatures(path.read_text())
        except SyntaxError:
            problems.append(f"{name} does not parse")
            continue
        for definition, signature in wanted.items():
            short = definition.split(".")[-1]
            if definition not in have:
                problems.append(f"{name}: `{definition}` is missing")
            elif have[definition] != signature:
                problems.append(
                    f"{name}: `{definition}` should be `{short}{signature}`, "
                    f"not `{short}{have[definition]}`"
                )
    return problems


def missing_uses(required: list[str], files: list[str], folder: Path) -> list[str]:
    """The required names that no function body of `files` uses."""
    used: set[str] = set()
    for name in files:
        path = folder / name
        try:
            used |= uses(path.read_text()) if path.exists() else set()
        except SyntaxError:
            continue
    return [name for name in required if name not in used]


def test_shape() -> None:
    """The practiser's files define what the reference does, with the same signatures."""
    problems = shape_problems(SIGNATURES, Path(__file__).parent)
    assert not problems, "\n".join(problems)


def test_uses() -> None:
    """The practiser's functions use what this prompt is about."""
    missing = missing_uses(USES, list(SIGNATURES), Path(__file__).parent)
    assert not missing, "not used in any function: " + ", ".join(missing)
