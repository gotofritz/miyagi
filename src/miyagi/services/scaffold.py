"""Prompt scaffolding: placeholder prompts, and completing a prompt with an LLM.

The author writes a prompt's reference solution and rough notes; `complete`
asks the `complete` provider, in four small requests, for a brief of the
context, stubs of the reference, tests and a finished PROMPT.md, writes them,
and checks them against the reference. Small requests keep slow local models
inside their timeout.
"""

import json
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from miyagi import MiyagiError
from miyagi.instance import (
    GITKEEP,
    PROMPTS,
    REFERENCE,
    STEP_RE,
    Kata,
    Prompt,
    Step,
    renumber_steps,
    slugify,
)
from miyagi.llm.provider import Message, Provider, UnusableAnswerError
from miyagi.services import Ctx
from miyagi.services.output_check import output_test
from miyagi.services.stubs import python_stub, structure_test
from miyagi.services.verify import reference_output, run_prompt

# Extension and line-comment marker per language; anything else is `.txt`.
LANGUAGES = {
    "python": (".py", "#"),
    "rust": (".rs", "//"),
    "go": (".go", "//"),
    "javascript": (".js", "//"),
    "typescript": (".ts", "//"),
    "java": (".java", "//"),
    "kotlin": (".kt", "//"),
    "c": (".c", "//"),
    "cpp": (".cpp", "//"),
    "ruby": (".rb", "#"),
    "bash": (".sh", "#"),
    "sh": (".sh", "#"),
}
PLAIN = (".txt", "#")
NOTES = "NOTES.md"
BRIEF = "BRIEF.md"
STRUCTURE = "test_structure.py"
OUTPUT = "test_output.py"
PARTS = ("brief", "implementation", "tests", "prompt")  # in the order they are asked for
PEP_723 = "# /// script\n# dependencies = []\n# ///\n\n"
PROMPT_VERSION = "v1"
PROMPTS_DIR = Path(__file__).parent.parent / "prompts"
FILES_SCHEMA = {
    "type": "array",
    "items": {
        "type": "object",
        "properties": {"path": {"type": "string"}, "contents": {"type": "string"}},
        "required": ["path", "contents"],
        "additionalProperties": False,
    },
}


def _schema(key: str, value: Mapping[str, object]) -> Mapping[str, object]:
    return {
        "type": "object",
        "properties": {key: value},
        "required": [key],
        "additionalProperties": False,
    }


# The four requests, in order, by the one key each answer holds.
SCHEMAS = {
    "brief": _schema("brief", {"type": "string"}),
    "implementation": _schema("implementation", FILES_SCHEMA),
    "tests": _schema("tests", FILES_SCHEMA),
    "prompt": _schema("prompt", {"type": "string"}),
}


@dataclass(frozen=True)
class Completed:
    """What `complete` wrote and how the tests did."""

    prompt: Prompt
    written: list[str]
    passed: bool | None
    """The tests pass with the reference; None when this run did not check them."""
    vacuous: bool
    """The tests pass with the stubs too, so they do not need the solution."""
    output: str


def placeholder_prompt(slug: str) -> str:
    """The PROMPT.md that `add` writes, for the author to replace with notes."""
    title = slug.replace("-", " ").capitalize()
    return (
        f"# {title}\n\n"
        "<!-- Replace with bullet points: what to build, for `miyagi prompt complete`. -->\n\n"
        "- \n"
    )


def placeholder_code(language: str) -> str:
    """The implementation file that `add` writes."""
    _, marker = LANGUAGES.get(language.lower(), PLAIN)
    return f"{marker} write your solution here\n"


def placeholder_reference(language: str) -> str:
    """The reference file that `add` writes; in Python, runnable with `uv run`."""
    if language.lower() == "python":
        return PEP_723 + placeholder_code(language)
    return placeholder_code(language)


def code_file(slug: str, language: str) -> str:
    """`thread_local.py` for `thread-local` in Python."""
    extension, _ = LANGUAGES.get(language.lower(), PLAIN)
    return slug.replace("-", "_") + extension


def add_prompt(
    ctx: Ctx, address: str, step_index: int, slug: str, *, position: int | None = None
) -> Prompt:
    """Add a prompt with its own placeholders, at the end of the step or at `position`."""
    slug = slugify(slug)
    kata = ctx.kata(address)
    if not 1 <= step_index <= len(kata.steps):
        raise MiyagiError(f"{kata.address} has no step {step_index}")
    step = kata.steps[step_index - 1]
    prompts_dir = step.path / PROMPTS
    prompts_dir.mkdir(exist_ok=True)
    (prompts_dir / GITKEEP).unlink(missing_ok=True)
    existing = sorted(p for p in prompts_dir.iterdir() if p.is_dir() and STEP_RE.fullmatch(p.name))
    if any(p.name.split("-", 1)[1] == slug for p in existing):
        raise MiyagiError(f"step {step_index} of {kata.address} already has a prompt {slug!r}")
    position = position or len(existing) + 1
    if not 1 <= position <= len(existing) + 1:
        raise MiyagiError(f"position {position} is out of range 1-{len(existing) + 1}")
    created = prompts_dir / f"00-{slug}"
    (created / REFERENCE).mkdir(parents=True)
    (created / "PROMPT.md").write_text(placeholder_prompt(slug))
    name = code_file(slug, kata.language)
    (created / name).write_text(placeholder_code(kata.language))
    (created / REFERENCE / name).write_text(placeholder_reference(kata.language))
    existing.insert(position - 1, created)
    renumber_steps(prompts_dir, existing)
    return ctx.kata(address).steps[step_index - 1].prompts[position - 1]


def find_step(ctx: Ctx, cwd: Path) -> tuple[str, int]:
    """The kata address and step number of the step folder `cwd` is in."""
    katas = ctx.instance.katas_dir.resolve()
    for folder in [cwd.resolve(), *cwd.resolve().parents]:
        if folder.parent.name == "steps" and folder.parent.parent.parent.parent == katas:
            kata_dir = folder.parent.parent
            match = STEP_RE.fullmatch(folder.name)
            address = f"{kata_dir.parent.name}/{kata_dir.name}"
            if match:
                steps = [s.path.resolve() for s in ctx.kata(address).steps]
                if folder in steps:
                    return address, steps.index(folder) + 1
    raise MiyagiError("not inside a step folder: give <kata> <step> as well")


def complete_prompt(
    ctx: Ctx,
    address: str,
    step_index: int,
    prompt_index: int,
    *,
    provider: Provider,
    timeout_s: float,
    parts: set[str] | None = None,
    output: bool = False,
) -> Completed:
    """Ask for the brief, stubs, tests and PROMPT.md (or only `parts`), saving each as it comes.

    A part not asked for is read from what an earlier run saved. Tests are checked
    when this run wrote tests or stubs.
    """
    kata = ctx.kata(address)
    step, prompt = _locate(kata, step_index, prompt_index)
    kept = prompt.path / REFERENCE / NOTES
    notes = kept.read_text() if kept.exists() else prompt.text
    references = [
        (name, text) for name, text in prompt.reference_files() if name not in (NOTES, BRIEF)
    ]
    if notes == placeholder_prompt(prompt.slug):
        raise MiyagiError(f"{prompt.path / 'PROMPT.md'}: PROMPT.md is still the placeholder")
    if all(text == placeholder_reference(kata.language) for _, text in references):
        raise MiyagiError(f"{prompt.path / REFERENCE}: the reference is still the placeholder")
    if not kept.exists():
        kept.write_text(notes)
    names = {name for name, _ in references}
    python_stubs = _python_stubs(kata, references)
    structural = python_stubs is not None and kata.test_command.split()[:1] == ["pytest"]
    if parts is None:  # with structural tests, the model's tests are asked for only on request
        parts = set(PARTS) - ({"tests"} if structural else set())
    solution = "".join(f"Reference solution `{n}`:\n\n{_fence(t)}\n" for n, t in references)
    written: list[str] = []

    brief_file = prompt.path / REFERENCE / BRIEF
    if "brief" in parts:
        context = _context(kata, step, prompt, notes, references)
        brief_file.write_text(str(_ask(provider, "brief", [_user(context)], names)["brief"]))
        written.append(f"{REFERENCE}/{BRIEF}")
    elif not brief_file.exists() and (
        {"tests", "prompt"} & parts or ("implementation" in parts and python_stubs is None)
    ):
        raise MiyagiError("no brief yet: run with --brief first")
    head = f"## Brief\n\n{brief_file.read_text()}\n\n" if brief_file.exists() else ""

    if "implementation" in parts:
        stubs = python_stubs or _ask(provider, "implementation", [_user(head + solution)], names)
        written += _write(prompt.path, stubs)
        if structural:
            previous = step.prompts[prompt.index - 2].reference_files() if prompt.index > 1 else []
            (prompt.path / STRUCTURE).write_text(
                structure_test(
                    references, previous=[(n, t) for n, t in previous if n.endswith(".py")]
                )
            )
            written.append(STRUCTURE)
    if output:
        script = _script(kata, references)
        printed = reference_output(kata, step, prompt, script, timeout_s=timeout_s)
        (prompt.path / OUTPUT).write_text(output_test(script, printed))
        written.append(OUTPUT)
    elif {"tests", "prompt"} & parts and not all((prompt.path / n).exists() for n in names):
        raise MiyagiError("no stubs yet: run with --stubs first")
    stub_text = _saved(prompt.path, sorted(n for n in names if (prompt.path / n).exists()), "Stub")

    if "tests" in parts:
        command = f"Test command, run in the prompt folder: `{kata.test_command}`\n\n"
        tests = _ask(provider, "tests", [_user(head + command + solution + stub_text)], names)
        written += _write(prompt.path, tests)
    test_names = [
        n
        for n in _reload(ctx, address, step_index, prompt_index).files()
        if n != "PROMPT.md" and n not in names
    ]
    if "prompt" in parts:
        if not test_names:
            raise MiyagiError("no tests yet: run with --tests first")
        request = f"{head}The author's notes:\n\n{_fence(notes)}\n{stub_text}" + _saved(
            prompt.path, test_names, "Test"
        )
        written += _write(prompt.path, _ask(provider, "prompt", [_user(request)], names))

    current = _reload(ctx, address, step_index, prompt_index)
    if not ({"implementation", "tests"} & parts or output) or not test_names:
        return Completed(prompt=current, written=written, passed=None, vacuous=False, output="")
    result = run_prompt(kata, step, current, timeout_s=timeout_s)
    with_stubs = run_prompt(kata, step, current, timeout_s=timeout_s, with_reference=False)
    return Completed(
        prompt=current,
        written=written,
        passed=result.passed,
        vacuous=result.passed and with_stubs.passed,
        output=result.output,
    )


def _saved(folder: Path, names: list[str], label: str) -> str:
    """Files already in the prompt folder as `label` blocks, for the next request."""
    return "".join(
        f"{label} `{name}`:\n\n{_fence((folder / name).read_text(errors='replace'))}\n"
        for name in names
    )


def _python_stubs(kata: Kata, references: list[tuple[str, str]]) -> dict[str, object] | None:
    """Stubs built with `ast` when every reference file is Python that parses; else None."""
    if kata.language.lower() != "python":
        return None
    files = [{"path": name, "contents": python_stub(text)} for name, text in references]
    if not all(name.endswith(".py") for name, _ in references) or any(
        f["contents"] is None for f in files
    ):
        return None
    return {"implementation": files}


def _ask(
    provider: Provider, key: str, messages: list[Message], references: set[str]
) -> dict[str, object]:
    """One request for `key`; an answer that cannot be used stops everything, unretried."""
    system = (PROMPTS_DIR / f"complete-{key}-{PROMPT_VERSION}.md").read_text()
    try:
        answer = provider.complete(system=system, messages=messages, schema=SCHEMAS[key])
        if key == "brief":
            answer = _brief_as_text(answer)
        problems = _problems(answer, key, references)
    except UnusableAnswerError as error:
        problems = [str(error)]
    if not problems:
        return {key: answer[key]}  # anything else the model added is dropped
    more = f" (and {len(problems) - 1} more)" if len(problems) > 1 else ""
    raise MiyagiError(f"the {provider.label} {key} answer could not be used: {problems[0]}{more}")


def _script(kata: Kata, references: list[tuple[str, str]]) -> str:
    """The reference file to run for --output: the one with a `__main__` block, or the only one."""
    scripts = [n for n, t in references if n.endswith(".py") and "__main__" in t]
    python = [n for n, _ in references if n.endswith(".py")]
    found = scripts if len(scripts) == 1 else python if len(python) == 1 else []
    if kata.language.lower() != "python" or not found:
        raise MiyagiError(
            "--output needs a Python reference to run: one file, or one with "
            '`if __name__ == "__main__":`'
        )
    return found[0]


def _brief_as_text(answer: dict[str, object]) -> dict[str, object]:
    """The brief is notes for the next requests: an object instead of text will do, as JSON.

    Local models often answer with the brief's contents, wrapped in `brief` or not.
    """
    brief = answer.get("brief", answer)
    if not isinstance(brief, dict | list) or not brief:
        return answer
    return {"brief": json.dumps(brief, indent=2, ensure_ascii=False)}


def _locate(kata: Kata, step_index: int, prompt_index: int) -> tuple[Step, Prompt]:
    if not 1 <= step_index <= len(kata.steps):
        raise MiyagiError(f"{kata.address} has no step {step_index}")
    step = kata.steps[step_index - 1]
    if not 1 <= prompt_index <= len(step.prompts):
        raise MiyagiError(f"step {step_index} of {kata.address} has no prompt {prompt_index}")
    return step, step.prompts[prompt_index - 1]


def _reload(ctx: Ctx, address: str, step_index: int, prompt_index: int) -> Prompt:
    return ctx.kata(address).steps[step_index - 1].prompts[prompt_index - 1]


def _user(content: str) -> Message:
    return {"role": "user", "content": content}


def _context(
    kata: Kata, step: Step, prompt: Prompt, notes: str, references: list[tuple[str, str]]
) -> str:
    """Everything the brief is made from: the kata, earlier prompts, this prompt's notes and solution."""
    parts = [
        (
            f"# Kata: {kata.title}\n\nLanguage: {kata.language or 'unknown'}\n"
            f"Test command, run in the prompt folder: `{kata.test_command}`\n"
        ),
    ]
    starters = step.starter_files()
    if starters:
        parts.append("## Starter files for the whole step\n\n" + _files(step.path, starters))
    for earlier_step in kata.steps[: step.index]:
        for earlier in earlier_step.prompts:
            if earlier.path == prompt.path:
                break
            names = [n for n in earlier.files() if n != "PROMPT.md"]
            parts.append(
                f"## Earlier prompt: step {earlier_step.index} {earlier.slug}\n\n"
                f"PROMPT.md:\n\n{_fence(earlier.text)}\n"
                + _files(earlier.path, names)
                + "".join(
                    f"Reference `{name}`:\n\n{_fence(text)}\n"
                    for name, text in earlier.reference_files()
                    if name != NOTES
                )
            )
    parts.append(f"## This prompt: {prompt.slug}\n\nThe author's notes:\n\n{_fence(notes)}\n")
    parts.extend(f"Reference solution `{name}`:\n\n{_fence(text)}\n" for name, text in references)
    return "\n".join(parts)


def _files(folder: Path, names: list[str]) -> str:
    return "".join(
        f"`{name}`:\n\n{_fence((folder / name).read_text(errors='replace'))}\n" for name in names
    )


def _fence(text: str) -> str:
    return f"~~~~\n{text.rstrip()}\n~~~~\n"


def _problems(answer: object, key: str, references: set[str]) -> list[str]:
    """What is wrong with an answer for `key`, before anything is written."""
    if not isinstance(answer, dict):
        return ["the answer is not a JSON object"]
    if key in ("brief", "prompt"):
        return [] if isinstance(answer.get(key), str) else [f"{key} must be a string"]
    files = answer.get(key)
    if not isinstance(files, list) or not all(
        isinstance(f, dict)
        and isinstance(f.get("path"), str)
        and isinstance(f.get("contents"), str)
        for f in files
    ):
        return [f"{key} must be a list of {{path, contents}}"]
    problems = []
    for f in files:
        path = PurePosixPath(f["path"])
        if path.is_absolute() or ".." in path.parts or not path.parts:
            problems.append(f"{f['path']}: paths must stay inside the prompt folder")
        elif path.parts[0] == REFERENCE:
            problems.append(f"{f['path']}: nothing may be written under .reference/")
        elif str(path) == "PROMPT.md":
            problems.append("PROMPT.md goes in `prompt`, not in a file list")
        elif key == "implementation" and str(path) not in references:
            problems.append(f"{f['path']}: no reference file has this path")
        elif key == "tests" and str(path) in references:
            problems.append(f"{f['path']}: a test may not take a reference file's name")
    return problems


def _write(folder: Path, answer: dict[str, object]) -> list[str]:
    """Write whichever of PROMPT.md, tests and stubs `answer` holds; the names written."""
    written = []
    if "prompt" in answer:
        (folder / "PROMPT.md").write_text(str(answer["prompt"]))
        written.append("PROMPT.md")
    for key in ("tests", "implementation"):
        if key not in answer:
            continue
        files = answer[key]
        assert isinstance(files, list)  # checked by _problems
        for f in files:
            target = folder / f["path"]
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(f["contents"])
            written.append(f["path"])
    return written
