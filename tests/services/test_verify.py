"""Running each step's tests against its reference, in a scratch folder."""

import json
from collections.abc import Callable
from pathlib import Path

import pytest

from miyagi import MiyagiError
from miyagi.services import Ctx
from miyagi.services.verify import prompt_test_command, run_prompt, verify

MakeKata = Callable[..., Path]
# Passes when answer.txt says "ok"; shows what it found.
TEST = 'cat answer.txt; test "$(cat answer.txt)" = ok'


def tiny(make_kata: MakeKata, *, references: dict[str, str], test_command: str = TEST) -> Path:
    """A kata whose steps start with answer.txt = 'no' and whose references say `references`."""
    path = make_kata("sh/tiny", kata_id="k1", steps=("01-one", "02-two"))
    toml = path / "kata.toml"
    toml.write_text(toml.read_text().replace('"pytest"', json.dumps(test_command)))
    for step in ("01-one", "02-two"):
        prompt = _prompt(path, step)
        (prompt / "answer.txt").write_text("no")
        if step in references:
            (prompt / ".reference").mkdir()
            (prompt / ".reference" / "answer.txt").write_text(references[step])
    return path


def _prompt(path: Path, step: str) -> Path:
    """The one prompt folder of `step`."""
    return path / "steps" / step / "prompts" / f"01-{step[3:]}"


# @openspec prompt-scaffolding#all-pass
def test_all_pass(ctx: Ctx, make_kata: MakeKata) -> None:
    """Every reference passes its step's tests."""
    tiny(make_kata, references={"01-one": "ok", "02-two": "ok"})

    results = verify(ctx, "sh/tiny")

    assert [(r.index, r.slug, r.passed) for r in results] == [
        (1, "one/one", True),
        (2, "two/two", True),
    ]
    assert not (ctx.instance.work_dir / "sh").exists()


def test_a_failing_step_shows_its_output(ctx: Ctx, make_kata: MakeKata) -> None:
    """Step 2's reference fails: it is reported with the test output."""
    tiny(make_kata, references={"01-one": "ok", "02-two": "wrong"})

    results = verify(ctx, "sh/tiny")

    assert [r.passed for r in results] == [True, False]
    assert "wrong" in results[1].output


def test_earlier_references_are_in_place(ctx: Ctx, make_kata: MakeKata) -> None:
    """A later step builds on earlier references, the way a workspace builds on earlier work."""
    path = tiny(make_kata, references={"01-one": "ok", "02-two": "ok"})
    step = _prompt(path, "02-two")
    (step / "answer.txt").unlink()
    (step / ".reference" / "answer.txt").rename(step / ".reference" / "other.txt")

    assert [r.passed for r in verify(ctx, "sh/tiny")] == [True, True]


def test_a_step_without_a_reference_fails(ctx: Ctx, make_kata: MakeKata) -> None:
    """There is nothing to verify, which is a failure."""
    tiny(make_kata, references={"01-one": "ok"})

    results = verify(ctx, "sh/tiny")

    assert [r.passed for r in results] == [True, False]
    assert results[1].output == "no reference implementation"


def test_a_slow_test_times_out(ctx: Ctx, make_kata: MakeKata) -> None:
    """A test command that runs too long fails its step."""
    tiny(make_kata, references={"01-one": "ok", "02-two": "ok"}, test_command="sleep 5")

    results = verify(ctx, "sh/tiny", timeout_s=0.1)

    assert results[0].output == "timed out after 0.1 s"


def test_no_test_command_is_refused(ctx: Ctx, make_kata: MakeKata) -> None:
    """A kata without a test command cannot be verified."""
    tiny(make_kata, references={}, test_command="")

    with pytest.raises(MiyagiError, match="no test command"):
        verify(ctx, "sh/tiny")


# @openspec prompt-scaffolding#a-prompt-fails
def test_each_prompt_is_verified_on_top_of_the_ones_before(
    ctx: Ctx, make_kata: MakeKata, make_prompts: Callable[..., list[Path]]
) -> None:
    """A step made of prompts: each prompt's tests run with its and earlier references."""
    path = make_kata("sh/steps", kata_id="k1", steps=("01-threads",))
    toml = path / "kata.toml"
    toml.write_text(toml.read_text().replace('"pytest"', json.dumps("cat log; test -f fakenet")))
    step = path / "steps" / "01-threads"
    (step / "fakenet").write_text("")
    pool, local = make_prompts(step, "pool", "local")
    (pool / ".reference" / "log").write_text("pool\n")
    (local / ".reference" / "solution.py").unlink()

    results = verify(ctx, "sh/steps")

    assert [(r.index, r.slug, r.passed) for r in results] == [
        (1, "threads/pool", True),
        (1, "threads/local", False),
    ]
    assert results[1].output == "no reference implementation"


def test_run_a_prompt_without_its_reference(ctx: Ctx, make_kata: MakeKata) -> None:
    """With its own files only, step 2 sees step 1's reference but not its own."""
    tiny(make_kata, references={"01-one": "ok", "02-two": "ok"})
    kata = ctx.kata("sh/tiny")
    step = kata.steps[1]

    result = run_prompt(kata, step, step.prompts[0], timeout_s=30, with_reference=False)

    assert not result.passed
    assert result.output.startswith("no")


SCRIPT = '# /// script\n# dependencies = ["httpx", "rich>=13"]\n# ///\n\nimport httpx\n'


# @openspec prompt-scaffolding#a-reference-that-needs-httpx
# @openspec prompt-scaffolding#a-test-command-of-the-author-s-own
@pytest.mark.parametrize(
    ("language", "command", "references", "expected"),
    [
        (
            "python",
            "pytest",
            [SCRIPT],
            "uv run --with pytest --with httpx --with 'rich>=13' pytest",
        ),
        (
            "python",
            "pytest -q",
            [SCRIPT, SCRIPT],
            "uv run --with pytest --with httpx --with 'rich>=13' pytest -q",
        ),
        ("python", "pytest", ["import os\n"], "pytest"),
        ("python", "uv run pytest", [SCRIPT], "uv run pytest"),
        ("rust", "pytest", [SCRIPT], "pytest"),
    ],
)
def test_python_dependencies_reach_the_test_command(
    ctx: Ctx,
    make_kata: MakeKata,
    language: str,
    command: str,
    references: list[str],
    expected: str,
) -> None:
    """Pytest runs through uv with what the references' PEP 723 blocks need, up to this prompt."""
    path = make_kata("python/deps", kata_id="k1", steps=("01-a", "02-b", "03-c"))
    toml = path / "kata.toml"
    toml.write_text(
        toml.read_text()
        .replace('"pytest"', json.dumps(command))
        .replace('"python"', json.dumps(language))
    )
    for step, text in zip(("01-a", "02-b"), references, strict=False):
        reference = _prompt(path, step) / ".reference"
        reference.mkdir()
        (reference / "x.py").write_text(text)
    third = _prompt(path, "03-c") / ".reference"
    third.mkdir()
    (third / "late.py").write_text('# /// script\n# dependencies = ["later"]\n# ///\n')
    kata = ctx.kata("python/deps")

    assert prompt_test_command(kata, kata.steps[1], kata.steps[1].prompts[0]) == expected
