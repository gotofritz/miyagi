"""The instance folder and the kata files in it."""

import shutil
import tomllib
from collections.abc import Callable
from pathlib import Path

import pytest

from miyagi import MiyagiError
from miyagi.instance import (
    NAME_RULE,
    Instance,
    find_instance,
    init_instance,
    load_katas,
    parse_address,
    renumber_steps,
    slugify,
    validate_name,
    write_kata_toml,
)

MakeKata = Callable[..., Path]
MakePrompts = Callable[..., list[Path]]


@pytest.mark.scenario("kata-catalogue", "Init")
@pytest.mark.scenario("llm-providers", "Placeholder settings")
def test_init_makes_the_instance(tmp_path: Path) -> None:
    """Init makes the instance."""
    instance = init_instance(tmp_path / "my-katas")

    assert (tmp_path / "my-katas" / "katas").is_dir()
    assert (tmp_path / "my-katas" / "work").is_dir()
    assert (tmp_path / "my-katas" / ".miyagi" / "miyagi.db").is_file()
    assert "work/" in (tmp_path / "my-katas" / ".gitignore").read_text().splitlines()
    settings = tmp_path / "my-katas" / ".miyagi" / "settings.toml"
    assert tomllib.loads(settings.read_text()) == {}
    assert "# [complete]" in settings.read_text()
    assert instance.root == tmp_path / "my-katas"


@pytest.mark.scenario("kata-catalogue", "Already an instance")
def test_init_refuses_an_instance(instance: Instance) -> None:
    """Init refuses an instance."""
    before = sorted(instance.root.rglob("*"))

    with pytest.raises(MiyagiError, match="already"):
        init_instance(instance.root)
    assert sorted(instance.root.rglob("*")) == before


def test_find_prefers_root_then_env_then_cwd(tmp_path: Path) -> None:
    """Find prefers root then env then cwd."""
    a = init_instance(tmp_path / "a").root
    b = init_instance(tmp_path / "b").root

    assert find_instance(root=a, env={"MIYAGI_ROOT": str(b)}, cwd=b).root == a
    assert find_instance(root=None, env={"MIYAGI_ROOT": str(b)}, cwd=a).root == b
    assert find_instance(root=None, env={}, cwd=a).root == a


@pytest.mark.scenario("kata-catalogue", "From a subfolder")
def test_find_from_a_subfolder(instance: Instance) -> None:
    """Find from a subfolder."""
    sub = instance.work_dir / "python" / "fizzbuzz"
    sub.mkdir(parents=True)

    assert find_instance(root=None, env={}, cwd=sub).root == instance.root


def test_find_with_no_instance_suggests_init(tmp_path: Path) -> None:
    """Find with no instance suggests init."""
    with pytest.raises(MiyagiError, match="miyagi init"):
        find_instance(root=None, env={}, cwd=tmp_path)


def test_find_refuses_a_root_that_is_not_an_instance(tmp_path: Path) -> None:
    """Find refuses a root that is not an instance."""
    with pytest.raises(MiyagiError, match="miyagi init"):
        find_instance(root=tmp_path, env={}, cwd=tmp_path)


@pytest.mark.parametrize("name", ["fizzbuzz", "fizz-buzz", "a1", "2d-arrays"])
def test_valid_names(name: str) -> None:
    """Valid names."""
    validate_name(name)


@pytest.mark.parametrize("name", ["Fizz Buzz", "fizz_buzz", "-a", "a-", "a--b", ""])
def test_invalid_names_explain_the_rule(name: str) -> None:
    """Invalid names explain the rule."""
    with pytest.raises(MiyagiError, match="kebab-case"):
        validate_name(name)


@pytest.mark.parametrize(
    ("text", "slug"),
    [
        ("fizz-buzz", "fizz-buzz"),
        ("Non-concurrent", "non-concurrent"),
        ("Fizz Buzz", "fizz-buzz"),
        ("  thread_local!! ", "thread-local"),
        ("Café --  Crème", "cafe-creme"),
        ("2D arrays", "2d-arrays"),
    ],
)
def test_slugify_makes_a_valid_name(text: str, slug: str) -> None:
    """Slugify turns loose text into a kebab-case name."""
    assert slugify(text) == slug


@pytest.mark.parametrize("text", ["", "  ", "!!!", "日本"])
def test_slugify_refuses_text_with_nothing_to_keep(text: str) -> None:
    """Text without a letter or digit to keep gives no name."""
    with pytest.raises(MiyagiError, match="kebab-case"):
        slugify(text)


def test_parse_address() -> None:
    """Parse address."""
    assert parse_address("python/fizzbuzz") == ("python", "fizzbuzz")
    with pytest.raises(MiyagiError, match="kebab-case"):
        parse_address("python/Fizz Buzz")
    with pytest.raises(MiyagiError, match="<skillset>/<kata>"):
        parse_address("fizzbuzz")


@pytest.mark.scenario("kata-catalogue", "Step order")
@pytest.mark.scenario("kata-catalogue", "Minimal step")
def test_load_a_kata_with_steps_in_order(instance: Instance, make_kata: MakeKata) -> None:
    """Load a kata with steps in order."""
    path = make_kata("python/calc", kata_id="k1", steps=("02-evaluate", "01-parse"))
    parse = path / "steps" / "01-parse" / "prompts" / "01-parse"
    (parse / "test_calc.py").write_text("")
    (parse / ".reference").mkdir()
    (parse / ".reference" / "calc.py").write_text("secret")

    katas, problems = load_katas(instance)

    assert problems == []
    [kata] = katas
    assert kata.address == "python/calc"
    assert (kata.id, kata.title, kata.language, kata.test_command) == (
        "k1",
        "A kata",
        "python",
        "pytest",
    )
    assert kata.description == "About it"
    assert [s.slug for s in kata.steps] == ["parse", "evaluate"]
    assert [s.index for s in kata.steps] == [1, 2]
    [prompt] = kata.steps[0].prompts
    assert (prompt.index, prompt.slug, prompt.path) == (1, "parse", parse)
    assert prompt.text == "# 01-parse\n"
    assert prompt.files() == ["PROMPT.md", "test_calc.py"]
    (parse / ".reference" / "__pycache__").mkdir()
    (parse / ".reference" / "__pycache__" / "calc.cpython-314.pyc").write_bytes(b"\x00")
    (parse / ".DS_Store").write_bytes(b"\x00")
    assert prompt.files() == ["PROMPT.md", "test_calc.py"]
    assert prompt.reference_files() == [("calc.py", "secret")]
    assert kata.steps[0].starter_files() == []
    assert len(kata.steps[1].prompts) == 1
    assert kata.steps[1].prompts[0].reference_files() == []


@pytest.mark.scenario("kata-catalogue", "Hand edit")
def test_hand_edit_is_read(instance: Instance, make_kata: MakeKata) -> None:
    """Hand edit is read."""
    path = make_kata("python/calc", kata_id="k1")
    toml = path / "kata.toml"
    toml.write_text(toml.read_text().replace("A kata", "Calculator"))

    assert load_katas(instance)[0][0].title == "Calculator"


def _problems(instance: Instance) -> list[str]:
    return [
        f"{p.path.relative_to(instance.katas_dir)}: {p.message}" for p in load_katas(instance)[1]
    ]


def test_problems_are_found_and_the_kata_skipped(instance: Instance, make_kata: MakeKata) -> None:
    """Problems are found and the kata skipped."""
    make_kata("python/ok", kata_id="ok")
    make_kata("python/no-steps", kata_id="k3", steps=())
    make_kata("python/Bad", kata_id="k4")
    make_kata("python/bad-step", kata_id="k5", steps=("1-x", "02-Y"))
    make_kata("python/broken", kata_id="k6")
    (instance.katas_dir / "python/broken/kata.toml").write_text("id = ")
    make_kata("python/incomplete", kata_id="k7")
    (instance.katas_dir / "python/incomplete/kata.toml").write_text('id = "k7"\n')
    make_kata("rust/dup-a", kata_id="dup")
    make_kata("rust/dup-b", kata_id="dup")
    (instance.katas_dir / "python/no-toml/steps").mkdir(parents=True)
    (instance.katas_dir / "Odd").mkdir()
    (instance.katas_dir / "README.md").write_text("not a skillset")

    katas, _ = load_katas(instance)
    problems = _problems(instance)

    assert [k.address for k in katas] == ["python/ok"]
    assert "python/no-steps/steps: no steps" in problems
    assert any(p.startswith("python/Bad: ") and "kebab-case" in p for p in problems)
    assert any(p.startswith("python/bad-step/steps/1-x: ") for p in problems)
    assert any(p.startswith("python/bad-step/steps/02-Y: ") for p in problems)
    assert any(p.startswith("python/broken/kata.toml: unreadable") for p in problems)
    assert any(p.startswith("python/incomplete/kata.toml: missing") for p in problems)
    assert any(p.startswith("python/no-toml/kata.toml: missing") for p in problems)
    assert "rust/dup-a/kata.toml: duplicate id dup" in problems
    assert "rust/dup-b/kata.toml: duplicate id dup" in problems
    assert any(p.startswith("Odd: ") for p in problems)


def test_write_kata_toml_round_trips_awkward_text(instance: Instance, make_kata: MakeKata) -> None:
    """Write kata toml round trips awkward text."""
    path = make_kata("python/calc", kata_id="k1")
    write_kata_toml(
        path,
        kata_id="k1",
        title='Say "hi"\\ there',
        description="line one\nline two é",
        language="python",
        test_command="pytest -q",
    )

    kata = load_katas(instance)[0][0]
    assert kata.title == 'Say "hi"\\ there'
    assert kata.description == "line one\nline two é"


def test_renumber_steps_keeps_the_given_order(instance: Instance, make_kata: MakeKata) -> None:
    """Renumber steps keeps the given order."""
    path = make_kata("python/calc", kata_id="k1", steps=("01-a", "02-b", "03-c"))
    steps = path / "steps"

    renumber_steps(steps, [steps / "03-c", steps / "01-a", steps / "02-b"])

    assert sorted(p.name for p in steps.iterdir()) == ["01-c", "02-a", "03-b"]
    assert (steps / "01-c" / "prompts" / "01-c" / "PROMPT.md").read_text() == "# 03-c\n"


@pytest.mark.scenario("kata-catalogue", "Step with prompts")
def test_a_step_made_of_prompts(
    instance: Instance, make_kata: MakeKata, make_prompts: MakePrompts
) -> None:
    """Prompt folders are read in order; other files in the step are its starters."""
    path = make_kata("python/concurrency", kata_id="k1", steps=("01-threads",))
    step = path / "steps" / "01-threads"
    make_prompts(step, "pool", "thread-local")
    (step / "fakenet.py").write_text("")

    [kata], problems = load_katas(instance)

    assert problems == []
    [loaded] = kata.steps
    assert [(p.index, p.slug) for p in loaded.prompts] == [(1, "pool"), (2, "thread-local")]
    assert loaded.prompts[1].text == "# thread-local\n"
    assert loaded.prompts[1].files() == ["PROMPT.md", "test_2.py"]
    assert loaded.prompts[1].reference_files() == [("solution.py", "# after thread-local\n")]
    assert loaded.starter_files() == ["fakenet.py"]


@pytest.mark.scenario("kata-catalogue", "Step without prompts")
def test_a_step_without_prompts_is_valid(instance: Instance, make_kata: MakeKata) -> None:
    """An empty step folder, or an empty prompts/, is a step with no prompts yet."""
    path = make_kata("python/calc", kata_id="k1", steps=("01-a", "02-b"))
    shutil.rmtree(path / "steps/01-a/prompts")
    shutil.rmtree(path / "steps/02-b/prompts/01-b")

    katas, problems = load_katas(instance)

    assert problems == []
    assert [s.prompts for s in katas[0].steps] == [(), ()]
    assert katas[0].steps[0].starter_files() == []


@pytest.mark.scenario("kata-catalogue", "Both forms")
@pytest.mark.scenario("kata-catalogue", "Invalid prompt folder")
@pytest.mark.scenario("kata-catalogue", "Prompt without PROMPT.md")
def test_prompt_problems(
    instance: Instance, make_kata: MakeKata, make_prompts: MakePrompts
) -> None:
    """A PROMPT.md outside prompts/, a prompt without PROMPT.md and bad names are problems."""
    loose = make_kata("python/loose", kata_id="k1") / "steps" / "01-start"
    (loose / "PROMPT.md").write_text("")
    missing = make_kata("python/missing", kata_id="k3") / "steps" / "01-start"
    make_prompts(missing, "a", "b")
    (missing / "prompts" / "02-b" / "PROMPT.md").unlink()
    bad = make_kata("python/bad", kata_id="k4") / "steps" / "01-start"
    make_prompts(bad, "a")
    (bad / "prompts" / "Pool").mkdir()

    assert sorted(_problems(instance)) == [
        "python/bad/steps/01-start/prompts/Pool: prompt folders are NN-<slug>; " + NAME_RULE,
        "python/loose/steps/01-start: PROMPT.md belongs in prompts/NN-<slug>/",
        "python/missing/steps/01-start/prompts/02-b: no PROMPT.md",
    ]
