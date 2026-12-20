"""Prompt scaffolding: adding placeholder prompts and completing them."""

import json
from collections.abc import Callable
from pathlib import Path

import pytest

from miyagi import MiyagiError
from miyagi.llm.fake import FakeProvider
from miyagi.llm.provider import ProviderError, UnusableAnswerError
from miyagi.services import Ctx, catalogue
from miyagi.services.scaffold import (
    add_prompt,
    complete_prompt,
    find_step,
    placeholder_code,
    placeholder_prompt,
    placeholder_reference,
)
from miyagi.services.stubs import python_stub

MakeKata = Callable[..., Path]
MakePrompts = Callable[..., list[Path]]


@pytest.fixture
def concurrency(make_kata: MakeKata, make_prompts: MakePrompts) -> Path:
    """A Python kata whose one step has one prompt, `pool`."""
    path = make_kata("python/concurrency", kata_id="k1", steps=("01-threads",))
    make_prompts(path / "steps/01-threads", "pool")
    return path


def _names(folder: Path) -> list[str]:
    return sorted(str(p.relative_to(folder)) for p in folder.rglob("*") if p.is_file())


@pytest.mark.scenario("prompt-scaffolding", "Python")
def test_add_a_prompt_with_its_own_placeholders(ctx: Ctx, concurrency: Path) -> None:
    """Python: PROMPT.md, thread_local.py and .reference/thread_local.py, nothing carried over."""
    prompt = add_prompt(ctx, "python/concurrency", 1, "thread-local")

    folder = concurrency / "steps/01-threads/prompts/02-thread-local"
    assert prompt.path == folder
    assert _names(folder) == [".reference/thread_local.py", "PROMPT.md", "thread_local.py"]
    assert (folder / "PROMPT.md").read_text() == placeholder_prompt("thread-local")
    assert (folder / "thread_local.py").read_text() == placeholder_code("python")
    assert (folder / ".reference/thread_local.py").read_text() == placeholder_reference("python")
    assert placeholder_prompt("thread-local").startswith("# Thread local\n")
    assert placeholder_code("python") == "# write your solution here\n"


@pytest.mark.scenario("prompt-scaffolding", "Run the reference")
def test_a_python_reference_runs_with_uv() -> None:
    """A Python reference starts with inline script metadata, for `uv run`."""
    assert placeholder_reference("python") == (
        "# /// script\n# dependencies = []\n# ///\n\n# write your solution here\n"
    )
    assert placeholder_reference("rust") == placeholder_code("rust")


@pytest.mark.scenario("prompt-scaffolding", "A step with no prompts")
def test_add_to_a_step_without_prompts(ctx: Ctx) -> None:
    """The first prompt of a new kata's empty step goes straight into prompts/."""
    catalogue.new_kata(ctx, "python/calc", language="python")

    prompt = add_prompt(ctx, "python/calc", 1, "parse")

    step = ctx.instance.katas_dir / "python/calc/steps/01-start"
    assert prompt.path == step / "prompts/01-parse"
    assert sorted(p.name for p in (step / "prompts").iterdir()) == ["01-parse"]  # no .gitkeep
    assert [p.slug for p in ctx.kata("python/calc").steps[0].prompts] == ["parse"]


@pytest.mark.scenario("kata-catalogue", "Loose prompt name")
def test_add_slugifies_the_name(ctx: Ctx, concurrency: Path) -> None:
    """A loose name becomes a kebab-case slug."""
    prompt = add_prompt(ctx, "python/concurrency", 1, "Non-concurrent")

    assert prompt.path.name == "02-non-concurrent"
    assert (prompt.path / "non_concurrent.py").is_file()


def test_add_at_a_position_renumbers_the_others(ctx: Ctx, concurrency: Path) -> None:
    """--at 1 puts it first."""
    add_prompt(ctx, "python/concurrency", 1, "setup", position=1)

    step = ctx.kata("python/concurrency").steps[0]
    assert [p.slug for p in step.prompts] == ["setup", "pool"]


@pytest.mark.scenario("prompt-scaffolding", "A language miyagi does not know")
def test_a_language_miyagi_does_not_know(ctx: Ctx, make_kata: MakeKata) -> None:
    """COBOL gets .txt placeholders."""
    path = make_kata("cobol/ledger", kata_id="k1")
    toml = path / "kata.toml"
    toml.write_text(toml.read_text().replace('"python"', '"cobol"'))

    prompt = add_prompt(ctx, "cobol/ledger", 1, "pool")

    assert "pool.txt" in _names(prompt.path)
    assert ".reference/pool.txt" in _names(prompt.path)


def test_add_refuses_a_bad_slug_step_or_position(ctx: Ctx, concurrency: Path) -> None:
    """Names follow the catalogue's rules; steps and positions must exist."""
    with pytest.raises(MiyagiError, match="kebab-case"):
        add_prompt(ctx, "python/concurrency", 1, "!!!")
    with pytest.raises(MiyagiError, match="no step 2"):
        add_prompt(ctx, "python/concurrency", 2, "x")
    with pytest.raises(MiyagiError, match="position"):
        add_prompt(ctx, "python/concurrency", 1, "x", position=5)
    with pytest.raises(MiyagiError, match="already has a prompt 'pool'"):
        add_prompt(ctx, "python/concurrency", 1, "pool")


@pytest.mark.scenario("prompt-scaffolding", "From inside the step")
def test_find_step_from_inside_a_step_folder(ctx: Ctx, concurrency: Path) -> None:
    """Inside a step folder, or a prompt folder in it, the kata and step come from the path."""
    step = concurrency / "steps/01-threads"

    assert find_step(ctx, step) == ("python/concurrency", 1)
    assert find_step(ctx, step / "prompts/01-pool/.reference") == ("python/concurrency", 1)
    with pytest.raises(MiyagiError, match="not inside a step"):
        find_step(ctx, concurrency)


NOTES = "- print done\n- one line, nothing else\n"
STUB: dict[str, object] = {"implementation": [{"path": "pool.sh", "contents": "# print done\n"}]}
TESTS: dict[str, object] = {
    "tests": [{"path": "test.sh", "contents": "sh pool.sh | grep -qx done\n"}]
}
PROMPT: dict[str, object] = {"prompt": "# Pool\n\nWrite `pool.sh`: it prints `done`.\n"}
BROKEN: dict[str, object] = {"tests": [{"path": "test.sh", "contents": "echo boom; exit 1\n"}]}
BRIEF: dict[str, object] = {"brief": "Prompt pool: pool.sh prints done. Tests are sh scripts."}
GOOD: list[dict[str, object] | Exception] = [
    BRIEF,
    STUB,
    TESTS,
    PROMPT,
]  # one answer per call: brief, stubs, tests, PROMPT.md


@pytest.fixture
def shell(make_kata: MakeKata) -> Path:
    """A shell kata whose one prompt has a written reference and rough notes."""
    path = make_kata("sh/pool", kata_id="k1", steps=("01-pool",))
    toml = path / "kata.toml"
    toml.write_text(
        toml.read_text().replace('"python"', '"bash"').replace('"pytest"', '"sh test.sh"')
    )
    prompt = path / "steps/01-pool/prompts/01-pool"
    (prompt / "PROMPT.md").write_text(NOTES)
    (prompt / ".reference").mkdir()
    (prompt / ".reference/pool.sh").write_text("echo done\n")
    return prompt


@pytest.mark.scenario("prompt-scaffolding", "Complete")
@pytest.mark.scenario("prompt-scaffolding", "Order")
@pytest.mark.scenario("prompt-scaffolding", "Tests pass only with the solution")
def test_complete_writes_tests_prompt_and_stub_and_keeps_the_notes(ctx: Ctx, shell: Path) -> None:
    """Four requests: a brief, then stubs, tests and PROMPT.md; the notes are kept."""
    fake = FakeProvider(list(GOOD))

    done = complete_prompt(ctx, "sh/pool", 1, 1, provider=fake, timeout_s=30)

    assert (shell / "PROMPT.md").read_text() == PROMPT["prompt"]
    assert (shell / "test.sh").read_text() == "sh pool.sh | grep -qx done\n"
    assert (shell / "pool.sh").read_text() == "# print done\n"
    assert (shell / ".reference/NOTES.md").read_text() == NOTES
    assert done.written == [".reference/BRIEF.md", "pool.sh", "test.sh", "PROMPT.md"]
    assert (shell / ".reference/BRIEF.md").read_text() == BRIEF["brief"]
    assert (done.passed, done.vacuous) == (True, False)
    brief, stub, tests, prompt = (call.messages[0]["content"] for call in fake.calls)
    assert [call.schema["required"] for call in fake.calls] == [
        ["brief"],
        ["implementation"],
        ["tests"],
        ["prompt"],
    ]
    for part in (NOTES, "echo done", "bash", "sh test.sh"):
        assert part in brief
    for part in ("Tests are sh scripts", "echo done"):
        assert part in stub
    for part in ("Tests are sh scripts", "echo done", "sh test.sh", "# print done"):
        assert part in tests
    for part in ("Tests are sh scripts", NOTES, "grep -qx done", "# print done"):
        assert part in prompt
    assert "echo done" not in prompt  # the solution never reaches the PROMPT.md request


@pytest.mark.scenario("prompt-scaffolding", "Python reference")
def test_python_stubs_come_from_the_reference_not_the_llm(ctx: Ctx, concurrency: Path) -> None:
    """A Python kata asks only for the brief, tests and PROMPT.md; stubs are built with ast."""
    toml = concurrency / "kata.toml"
    toml.write_text(toml.read_text().replace('"pytest"', '"true"'))
    prompt = add_prompt(ctx, "python/concurrency", 1, "thread-local")
    (prompt.path / "PROMPT.md").write_text("- notes\n")
    reference = 'def f(x: int) -> int:\n    """Twice x."""\n    return 2 * x\n'
    (prompt.path / ".reference/thread_local.py").write_text(reference)
    tests: dict[str, object] = {"tests": [{"path": "test_tl.py", "contents": "# test\n"}]}
    fake = FakeProvider([BRIEF, tests, PROMPT])

    complete_prompt(ctx, "python/concurrency", 1, 2, provider=fake, timeout_s=30)

    assert [call.schema["required"] for call in fake.calls] == [["brief"], ["tests"], ["prompt"]]
    assert (prompt.path / "thread_local.py").read_text() == python_stub(reference)
    assert (
        'def f(x: int) -> int:\n    """Twice x."""\n    pass'
        in fake.calls[1].messages[0]["content"]
    )


@pytest.mark.scenario("prompt-scaffolding", "Run again")
def test_run_again_reads_the_kept_notes(ctx: Ctx, shell: Path) -> None:
    """A second run sends the notes, not its own finished PROMPT.md."""
    fake = FakeProvider(GOOD * 2)
    complete_prompt(ctx, "sh/pool", 1, 1, provider=fake, timeout_s=30)

    complete_prompt(ctx, "sh/pool", 1, 1, provider=fake, timeout_s=30)

    request = fake.calls[4].messages[0]["content"]
    assert NOTES in request
    assert "Write `pool.sh`" not in request
    assert (shell / ".reference/NOTES.md").read_text() == NOTES


@pytest.mark.scenario("prompt-scaffolding", "Placeholders left")
def test_placeholders_left_call_no_provider(ctx: Ctx, concurrency: Path) -> None:
    """An untouched prompt or reference is refused before any request."""
    prompt = add_prompt(ctx, "python/concurrency", 1, "thread-local")
    fake = FakeProvider([])

    with pytest.raises(MiyagiError, match=r"PROMPT\.md is still the placeholder"):
        complete_prompt(ctx, "python/concurrency", 1, 2, provider=fake, timeout_s=30)
    (prompt.path / "PROMPT.md").write_text("- notes\n")
    with pytest.raises(MiyagiError, match="reference is still the placeholder"):
        complete_prompt(ctx, "python/concurrency", 1, 2, provider=fake, timeout_s=30)
    assert not (prompt.path / ".reference/NOTES.md").exists()


@pytest.mark.scenario("prompt-scaffolding", "Tests that check nothing")
def test_tests_that_pass_without_the_solution_are_flagged(ctx: Ctx, shell: Path) -> None:
    """A stub that already does the work: the files stay, with a warning."""
    lazy: dict[str, object] = {"implementation": [{"path": "pool.sh", "contents": "echo done\n"}]}

    done = complete_prompt(
        ctx, "sh/pool", 1, 1, provider=FakeProvider([BRIEF, lazy, TESTS, PROMPT]), timeout_s=30
    )

    assert (done.passed, done.vacuous) == (True, True)


@pytest.mark.scenario("prompt-scaffolding", "Tests that fail")
def test_failing_tests_are_kept_and_reported(ctx: Ctx, shell: Path) -> None:
    """Tests that fail with the reference are kept and reported; nothing is asked again."""
    fake = FakeProvider([BRIEF, STUB, BROKEN, PROMPT])

    done = complete_prompt(ctx, "sh/pool", 1, 1, provider=fake, timeout_s=30)

    assert not done.passed
    assert len(fake.calls) == 4
    assert "boom" in done.output
    assert (shell / "test.sh").read_text() == "echo boom; exit 1\n"


@pytest.mark.scenario("prompt-scaffolding", "A part that cannot be used")
@pytest.mark.parametrize(
    ("before", "bad", "problem"),
    [
        ([BRIEF, STUB], {"tests": [{"path": "../escape.sh", "contents": ""}]}, "inside the prompt"),
        (
            [BRIEF, STUB],
            {"tests": [{"path": "/abs.sh", "contents": ""}]},
            "inside the prompt folder",
        ),
        ([BRIEF, STUB], {"tests": [{"path": ".reference/x.sh", "contents": ""}]}, ".reference"),
        ([BRIEF, STUB], {"tests": [{"path": "PROMPT.md", "contents": ""}]}, "PROMPT.md"),
        ([BRIEF, STUB], {"tests": [{"path": "pool.sh", "contents": ""}]}, "reference file's name"),
        ([BRIEF], {"implementation": [{"path": "other.sh", "contents": ""}]}, "no reference file"),
        ([BRIEF], {"implementation": "x"}, "implementation must be a list"),
        ([BRIEF, STUB, TESTS], {"prompt": 3}, "prompt"),
        ([], {"brief": 3}, "brief"),
    ],
)
def test_unusable_answers_change_nothing(
    ctx: Ctx, shell: Path, before: list[dict[str, object]], bad: dict[str, object], problem: str
) -> None:
    """A bad path or shape is a one-line error at once; that part and later ones are not written."""
    fake = FakeProvider([*before, bad])

    with pytest.raises(MiyagiError, match=problem):
        complete_prompt(ctx, "sh/pool", 1, 1, provider=fake, timeout_s=30)

    assert len(fake.calls) == len(before) + 1
    assert (shell / "PROMPT.md").read_text() == NOTES
    assert (shell / ".reference/BRIEF.md").exists() == bool(before)


def test_an_answer_that_is_not_json_is_not_retried(ctx: Ctx, shell: Path) -> None:
    """An unusable answer from the provider stops at once, with the provider's reason."""
    fake = FakeProvider([UnusableAnswerError("the answer is not JSON", raw="nope")])

    with pytest.raises(MiyagiError, match="brief answer could not be used: the answer is not JSON"):
        complete_prompt(ctx, "sh/pool", 1, 1, provider=fake, timeout_s=30)

    assert len(fake.calls) == 1


@pytest.mark.scenario("prompt-scaffolding", "Earlier prompts as context")
def test_earlier_prompts_reach_the_brief_only(ctx: Ctx, concurrency: Path) -> None:
    """Prompt 1's PROMPT.md, tests and reference reach the brief request only."""
    prompt = add_prompt(ctx, "python/concurrency", 1, "thread-local")
    (prompt.path / "PROMPT.md").write_text("- notes for two\n")
    (prompt.path / ".reference/thread_local.py").write_text("LOCAL = 1\n")
    unusable = UnusableAnswerError("x", raw="")
    fake = FakeProvider([BRIEF, unusable])  # Python: no stubs request

    with pytest.raises(MiyagiError):
        complete_prompt(ctx, "python/concurrency", 1, 2, provider=fake, timeout_s=30)

    brief, tests = (call.messages[0]["content"] for call in fake.calls[:2])
    for part in ("# pool", "test_1.py", "# after pool", "- notes for two", "LOCAL = 1"):
        assert part in brief
    assert "LOCAL = 1" in tests
    for part in ("# pool", "test_1.py", "# after pool"):
        assert part not in tests


def test_each_part_is_saved_as_it_arrives(ctx: Ctx, shell: Path) -> None:
    """A request that fails keeps the parts before it, so a later run can pick up."""
    fake = FakeProvider([BRIEF, STUB, ProviderError("timed out after 600 s")])

    with pytest.raises(ProviderError):
        complete_prompt(ctx, "sh/pool", 1, 1, provider=fake, timeout_s=30)

    assert (shell / ".reference/BRIEF.md").read_text() == BRIEF["brief"]
    assert (shell / "pool.sh").read_text() == "# print done\n"
    assert (shell / ".reference/NOTES.md").read_text() == NOTES
    assert not (shell / "test.sh").exists()


@pytest.mark.scenario("prompt-scaffolding", "Only the tests")
def test_only_the_parts_asked_for(ctx: Ctx, shell: Path) -> None:
    """--tests alone asks for the tests, reading the brief and stubs already on disk."""
    complete_prompt(
        ctx,
        "sh/pool",
        1,
        1,
        provider=FakeProvider([BRIEF, STUB, BROKEN]),
        timeout_s=30,
        parts={"brief", "implementation", "tests"},
    )
    assert (shell / "PROMPT.md").read_text() == NOTES  # not asked for
    fake = FakeProvider([TESTS])

    done = complete_prompt(ctx, "sh/pool", 1, 1, provider=fake, timeout_s=30, parts={"tests"})

    [call] = fake.calls
    assert call.schema["required"] == ["tests"]
    assert str(BRIEF["brief"]) in call.messages[0]["content"]
    assert "# print done" in call.messages[0]["content"]
    assert done.written == ["test.sh"]
    assert done.passed


@pytest.mark.scenario("prompt-scaffolding", "Missing earlier part")
def test_a_part_needs_the_parts_before_it(ctx: Ctx, shell: Path) -> None:
    """--prompt without a brief on disk says what to run first; nothing is asked."""
    fake = FakeProvider([])

    with pytest.raises(MiyagiError, match="no brief yet: run with --brief first"):
        complete_prompt(ctx, "sh/pool", 1, 1, provider=fake, timeout_s=30, parts={"prompt"})


def test_the_brief_alone_runs_no_tests(ctx: Ctx, shell: Path) -> None:
    """Without tests or stubs in the run, nothing is checked."""
    done = complete_prompt(
        ctx, "sh/pool", 1, 1, provider=FakeProvider([BRIEF]), timeout_s=30, parts={"brief"}
    )

    assert done.written == [".reference/BRIEF.md"]
    assert done.passed is None


@pytest.mark.scenario("prompt-scaffolding", "Reference that does not parse")
def test_a_python_reference_that_does_not_parse_asks_for_stubs(ctx: Ctx, concurrency: Path) -> None:
    """A Python reference with a syntax error gets its stubs from the provider."""
    toml = concurrency / "kata.toml"
    toml.write_text(toml.read_text().replace('"pytest"', '"true"'))
    prompt = add_prompt(ctx, "python/concurrency", 1, "thread-local")
    (prompt.path / "PROMPT.md").write_text("- notes\n")
    (prompt.path / ".reference/thread_local.py").write_text("def broken(:\n")
    stub: dict[str, object] = {
        "implementation": [{"path": "thread_local.py", "contents": "# stub\n"}]
    }
    tests: dict[str, object] = {"tests": [{"path": "test_tl.py", "contents": "# test\n"}]}
    fake = FakeProvider([BRIEF, stub, tests, PROMPT])

    complete_prompt(ctx, "python/concurrency", 1, 2, provider=fake, timeout_s=30)

    assert [call.schema["required"] for call in fake.calls] == [
        ["brief"],
        ["implementation"],
        ["tests"],
        ["prompt"],
    ]
    assert (prompt.path / "thread_local.py").read_text() == "# stub\n"


@pytest.mark.parametrize(
    "answer",
    [
        {"prompt_description": "Use threads.", "functions": [{"name": "main"}]},
        {"brief": {"prompt_description": "Use threads.", "functions": [{"name": "main"}]}},
    ],
)
def test_a_brief_in_another_shape_is_kept_as_json(
    ctx: Ctx, shell: Path, answer: dict[str, object]
) -> None:
    """A model that answers the brief as an object, wrapped or not, still gives a brief."""
    complete_prompt(
        ctx,
        "sh/pool",
        1,
        1,
        provider=FakeProvider([answer]),
        timeout_s=30,
        parts={"brief"},
    )

    brief = (shell / ".reference/BRIEF.md").read_text()
    assert json.loads(brief) == {
        "prompt_description": "Use threads.",
        "functions": [{"name": "main"}],
    }


@pytest.mark.scenario("prompt-scaffolding", "Python without --tests")
def test_python_gets_structural_tests_and_no_model_tests(ctx: Ctx, concurrency: Path) -> None:
    """No flags: brief and PROMPT.md from the model; stubs and test_structure.py from ast."""
    toml = concurrency / "kata.toml"
    toml.write_text(toml.read_text().replace('"pytest"', '"pytest -q -p no:cacheprovider"'))
    prompt = add_prompt(ctx, "python/concurrency", 1, "thread-local")
    (prompt.path / "PROMPT.md").write_text("- notes\n")
    reference = "import threading\n\n\ndef make() -> object:\n    return threading.local()\n"
    (prompt.path / ".reference/thread_local.py").write_text(reference)
    fake = FakeProvider([BRIEF, PROMPT])

    done = complete_prompt(ctx, "python/concurrency", 1, 2, provider=fake, timeout_s=60)

    assert [call.schema["required"] for call in fake.calls] == [["brief"], ["prompt"]]
    assert done.written == [
        ".reference/BRIEF.md",
        "thread_local.py",
        "test_structure.py",
        "PROMPT.md",
    ]
    assert "test_structure.py" in fake.calls[1].messages[0]["content"]
    assert (done.passed, done.vacuous) == (True, False), done.output


@pytest.mark.scenario("kata-catalogue", "Tool junk")
def test_junk_in_the_reference_is_ignored(ctx: Ctx, concurrency: Path) -> None:
    """A __pycache__ or .DS_Store in .reference is not part of the solution."""
    toml = concurrency / "kata.toml"
    toml.write_text(toml.read_text().replace('"pytest"', '"pytest -q -p no:cacheprovider"'))
    prompt = add_prompt(ctx, "python/concurrency", 1, "thread-local")
    (prompt.path / "PROMPT.md").write_text("- notes\n")
    reference = "import threading\n\n\ndef make() -> object:\n    return threading.local()\n"
    (prompt.path / ".reference/thread_local.py").write_text(reference)
    (prompt.path / ".reference/__pycache__").mkdir()
    (prompt.path / ".reference/__pycache__/thread_local.cpython-314.pyc").write_bytes(b"\x00")
    (prompt.path / ".reference/.DS_Store").write_bytes(b"\x00")

    done = complete_prompt(
        ctx,
        "python/concurrency",
        1,
        2,
        provider=FakeProvider([]),
        timeout_s=60,
        parts={"implementation"},
    )

    assert done.written == ["thread_local.py", "test_structure.py"]


def test_output_still_needs_stubs(ctx: Ctx, concurrency: Path) -> None:
    """--output with --prompt still refuses to run before the stubs exist."""
    prompt = add_prompt(ctx, "python/concurrency", 1, "thread-local")
    (prompt.path / "PROMPT.md").write_text("- notes\n")
    (prompt.path / ".reference/thread_local.py").write_text("print(1)\n")
    (prompt.path / ".reference/BRIEF.md").write_text("brief")
    (prompt.path / "thread_local.py").unlink()

    with pytest.raises(MiyagiError, match="no stubs yet"):
        complete_prompt(
            ctx,
            "python/concurrency",
            1,
            2,
            provider=FakeProvider([]),
            timeout_s=60,
            parts={"prompt"},
            output=True,
        )


@pytest.mark.scenario("prompt-scaffolding", "Concurrent order and timings")
def test_output_records_what_the_reference_prints(ctx: Ctx, concurrency: Path) -> None:
    """--output runs the reference once and writes a test expecting its output."""
    toml = concurrency / "kata.toml"
    toml.write_text(toml.read_text().replace('"pytest"', '"pytest -q -p no:cacheprovider"'))
    prompt = add_prompt(ctx, "python/concurrency", 1, "count")
    (prompt.path / "PROMPT.md").write_text("- notes\n")
    reference = (
        "def main() -> None:\n    for n in (2, 1):\n        print(f'got {n}')\n\n\n"
        "if __name__ == '__main__':\n    main()\n"
    )
    (prompt.path / ".reference/count.py").write_text(reference)
    (prompt.path / ".reference/helper.py").write_text("X = 1\n")
    (prompt.path / ".reference/BRIEF.md").write_text("brief")

    done = complete_prompt(
        ctx,
        "python/concurrency",
        1,
        2,
        provider=FakeProvider([]),
        timeout_s=60,
        parts={"implementation"},
        output=True,
    )

    written = (prompt.path / "test_output.py").read_text()
    assert "SCRIPT = 'count.py'" in written
    assert "EXPECTED = ['got #', 'got #']" in written
    assert "test_output.py" in done.written
    assert (done.passed, done.vacuous) == (True, False), done.output


def test_output_needs_a_script_to_run(ctx: Ctx, concurrency: Path) -> None:
    """With several reference files and no `__main__` block there is nothing to run."""
    prompt = add_prompt(ctx, "python/concurrency", 1, "count")
    (prompt.path / "PROMPT.md").write_text("- notes\n")
    (prompt.path / ".reference/count.py").write_text("X = 1\n")
    (prompt.path / ".reference/other.py").write_text("Y = 1\n")
    (prompt.path / ".reference/BRIEF.md").write_text("brief")

    with pytest.raises(MiyagiError, match="--output needs"):
        complete_prompt(
            ctx,
            "python/concurrency",
            1,
            2,
            provider=FakeProvider([]),
            timeout_s=60,
            parts={"implementation"},
            output=True,
        )
