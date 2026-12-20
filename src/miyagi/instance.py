"""The instance: finding it, and reading and writing the kata files in it.

```
<instance>/
  katas/<skillset>/<kata>/kata.toml
  katas/<skillset>/<kata>/steps/NN-<slug>/ (+ starter files)
  katas/<skillset>/<kata>/steps/NN-<slug>/prompts/NN-<slug>/PROMPT.md (+ files, .reference/)
  work/<skillset>/<kata>/
  .miyagi/miyagi.db
  .miyagi/settings.toml
```
"""

import json
import re
import tomllib
import unicodedata
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from miyagi import MiyagiError, store

NAME_RE = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
STEP_RE = re.compile(r"(\d{2,})-(.*)")
NAME_RULE = (
    "names are lower-case kebab-case: letters a-z, digits and single hyphens, like fizz-buzz"
)
REFERENCE = ".reference"
PROMPTS = "prompts"
GITKEEP = ".gitkeep"
JUNK = ("__pycache__", ".pytest_cache", ".DS_Store")  # left by tools, never a kata's own file
NOT_COPIED = (
    REFERENCE,
    PROMPTS,
    GITKEEP,
    *JUNK,
    "*.pyc",
)  # never part of the files a practiser gets
GITIGNORE = "work/\n.miyagi/*.db-wal\n.miyagi/*.db-shm\n"
SETTINGS = """\
# Which LLM provider does which job. Keys never go here: they are read from the
# environment variable named by key_env. `miyagi llm check` tries each job.

# [complete]
# kind = "anthropic"
# model = "claude-opus-5-5"
# key_env = "ANTHROPIC_API_KEY"
# timeout = 120

# [hint]
# kind = "openai-compatible"
# model = "mlx-community/Qwen3-8B-4bit"
# base_url = "http://127.0.0.1:8080/v1"
# timeout = 20
"""
REQUIRED = ("id", "title", "language", "test_command")


@dataclass(frozen=True)
class Instance:
    """An instance folder."""

    root: Path

    @property
    def katas_dir(self) -> Path:
        """Kata definitions."""
        return self.root / "katas"

    @property
    def work_dir(self) -> Path:
        """Practice workspaces."""
        return self.root / "work"

    @property
    def db_path(self) -> Path:
        """Practice history."""
        return self.root / ".miyagi" / "miyagi.db"


def _files(folder: Path, *, skip: tuple[str, ...]) -> list[str]:
    """File names under `folder`, relative to it, outside any folder named in `skip`."""
    return sorted(
        str(p.relative_to(folder))
        for p in folder.rglob("*")
        if p.is_file() and p.suffix != ".pyc" and not set(skip) & set(p.relative_to(folder).parts)
    )


@dataclass(frozen=True)
class Prompt:
    """One prompt of a step, a folder `prompts/NN-<slug>/`, numbered from 1."""

    index: int
    slug: str
    path: Path

    @property
    def text(self) -> str:
        """The prompt's `PROMPT.md`."""
        return (self.path / "PROMPT.md").read_text()

    def files(self) -> list[str]:
        """The prompt's file names, relative to it, without the reference."""
        return _files(self.path, skip=NOT_COPIED)

    def reference_files(self) -> list[tuple[str, str]]:
        """The reference implementation after this prompt as (name, contents); only for reveal."""
        ref = self.path / REFERENCE
        return [(name, (ref / name).read_text(errors="replace")) for name in _files(ref, skip=JUNK)]


@dataclass(frozen=True)
class Step:
    """A step of a kata, one sitting, numbered from 1 in folder order."""

    index: int
    slug: str
    path: Path
    prompts: tuple[Prompt, ...]

    def starter_files(self) -> list[str]:
        """Files for the whole step, outside its prompt folders."""
        return _files(self.path, skip=NOT_COPIED)


@dataclass(frozen=True)
class Kata:
    """A kata read from its folder."""

    id: str
    title: str
    description: str
    language: str
    test_command: str
    skillset: str
    name: str
    path: Path
    steps: tuple[Step, ...]

    @property
    def address(self) -> str:
        """`<skillset>/<kata>`."""
        return f"{self.skillset}/{self.name}"


@dataclass(frozen=True)
class Problem:
    """Why a definition is invalid, and the file at fault."""

    path: Path
    message: str


def init_instance(root: Path) -> Instance:
    """Make an instance in `root`; refuse one that is already an instance."""
    instance = Instance(root)
    if (root / ".miyagi").exists():
        raise MiyagiError(f"{root} is already a miyagi instance")
    instance.katas_dir.mkdir(parents=True, exist_ok=True)
    instance.work_dir.mkdir(exist_ok=True)
    instance.db_path.parent.mkdir()
    store.connect(instance.db_path).close()
    (instance.db_path.parent / "settings.toml").write_text(SETTINGS)
    gitignore = root / ".gitignore"
    existing = gitignore.read_text() if gitignore.exists() else ""
    gitignore.write_text(existing + GITIGNORE)
    return instance


def find_instance(*, root: Path | None, env: Mapping[str, str], cwd: Path) -> Instance:
    """`--root`, else `MIYAGI_ROOT`, else the nearest folder holding `.miyagi/`."""
    if root is None and env.get("MIYAGI_ROOT"):
        root = Path(env["MIYAGI_ROOT"])
    candidates = [root] if root is not None else [cwd, *cwd.parents]
    for folder in candidates:
        if (folder / ".miyagi").is_dir():
            return Instance(folder.resolve())
    where = f"{root} is not" if root is not None else "Not inside"
    raise MiyagiError(f"{where} a miyagi instance; make one with `miyagi init`")


def validate_name(name: str) -> None:
    """Refuse a skillset, kata or step name that is not kebab-case."""
    if not NAME_RE.fullmatch(name):
        raise MiyagiError(f"invalid name {name!r}: {NAME_RULE}")


def slugify(text: str) -> str:
    """A kebab-case name from loose text: `Non-concurrent` gives `non-concurrent`."""
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_text.lower()).strip("-")
    if not slug:
        raise MiyagiError(f"cannot make a name from {text!r}: {NAME_RULE}")
    return slug


def new_address(address: str) -> tuple[str, str]:
    """`<skillset>/<kata>` for something new, each part slugified."""
    parts = address.strip("/").split("/")
    if len(parts) != 2:
        raise MiyagiError(f"invalid address {address!r}: use <skillset>/<kata>")
    return slugify(parts[0]), slugify(parts[1])


def parse_address(address: str) -> tuple[str, str]:
    """`<skillset>/<kata>` as its two names."""
    parts = address.strip("/").split("/")
    if len(parts) != 2:
        raise MiyagiError(f"invalid address {address!r}: use <skillset>/<kata>")
    for part in parts:
        validate_name(part)
    return parts[0], parts[1]


def load_katas(instance: Instance) -> tuple[list[Kata], list[Problem]]:
    """Every valid kata, ordered by address, and the problems with the others."""
    katas: list[Kata] = []
    problems: list[Problem] = []
    for skillset_dir in _subdirs(instance.katas_dir):
        if not NAME_RE.fullmatch(skillset_dir.name):
            problems.append(Problem(skillset_dir, NAME_RULE))
            continue
        for kata_dir in _subdirs(skillset_dir):
            kata, found = _load_kata(kata_dir)
            problems.extend(found)
            katas.extend([kata] if kata else [])
    counts = Counter(k.id for k in katas)
    problems.extend(
        Problem(k.path / "kata.toml", f"duplicate id {k.id}") for k in katas if counts[k.id] > 1
    )
    return [k for k in katas if counts[k.id] == 1], problems


def _subdirs(folder: Path) -> list[Path]:
    if not folder.is_dir():
        return []
    return sorted(p for p in folder.iterdir() if p.is_dir() and not p.name.startswith("."))


def _load_kata(path: Path) -> tuple[Kata | None, list[Problem]]:
    problems: list[Problem] = []
    if not NAME_RE.fullmatch(path.name):
        return None, [Problem(path, NAME_RULE)]
    toml_path = path / "kata.toml"
    data: dict[str, object] = {}
    try:
        data = tomllib.loads(toml_path.read_text())
    except FileNotFoundError:
        problems.append(Problem(toml_path, "missing"))
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as error:
        problems.append(Problem(toml_path, f"unreadable: {error}"))
    else:
        missing = [k for k in REQUIRED if not isinstance(data.get(k), str)]
        if not missing and not data["id"]:
            missing = ["id"]
        if missing:
            problems.append(Problem(toml_path, f"missing {', '.join(missing)}"))
    steps, step_problems = _load_steps(path / "steps")
    problems.extend(step_problems)
    if problems:
        return None, problems
    fields = {k: str(data.get(k, "")) for k in (*REQUIRED, "description")}
    return Kata(
        id=fields["id"],
        title=fields["title"],
        description=fields["description"],
        language=fields["language"],
        test_command=fields["test_command"],
        skillset=path.parent.name,
        name=path.name,
        path=path,
        steps=tuple(steps),
    ), []


def _load_steps(steps_dir: Path) -> tuple[list[Step], list[Problem]]:
    problems: list[Problem] = []
    found: list[tuple[int, str, Path]] = []
    for step_dir in _subdirs(steps_dir):
        match = STEP_RE.fullmatch(step_dir.name)
        if not match or not NAME_RE.fullmatch(match[2]):
            problems.append(Problem(step_dir, f"step folders are NN-<slug>; {NAME_RULE}"))
        else:
            found.append((int(match[1]), match[2], step_dir))
    if not found and not problems:
        problems.append(Problem(steps_dir, "no steps"))
    found.sort()
    steps = []
    for i, (_, slug, path) in enumerate(found, start=1):
        prompts, prompt_problems = _load_prompts(path)
        problems.extend(prompt_problems)
        steps.append(Step(i, slug, path, tuple(prompts)))
    return steps, problems


def _load_prompts(step_dir: Path) -> tuple[list[Prompt], list[Problem]]:
    """The step's prompt folders, in order; none yet is fine."""
    problems: list[Problem] = []
    if (step_dir / "PROMPT.md").is_file():
        problems.append(Problem(step_dir, f"PROMPT.md belongs in {PROMPTS}/NN-<slug>/"))
    prompts_dir = step_dir / PROMPTS
    found: list[tuple[int, str, Path]] = []
    for prompt_dir in _subdirs(prompts_dir):
        match = STEP_RE.fullmatch(prompt_dir.name)
        if not match or not NAME_RE.fullmatch(match[2]):
            problems.append(Problem(prompt_dir, f"prompt folders are NN-<slug>; {NAME_RULE}"))
        elif not (prompt_dir / "PROMPT.md").is_file():
            problems.append(Problem(prompt_dir, "no PROMPT.md"))
        else:
            found.append((int(match[1]), match[2], prompt_dir))
    found.sort()
    return [Prompt(i, name, path) for i, (_, name, path) in enumerate(found, start=1)], problems


def write_kata_toml(
    path: Path, *, kata_id: str, title: str, description: str, language: str, test_command: str
) -> None:
    """Write `kata.toml`; JSON strings are valid TOML basic strings."""
    fields = {
        "id": kata_id,
        "title": title,
        "description": description,
        "language": language,
        "test_command": test_command,
    }
    (path / "kata.toml").write_text(
        "".join(f"{key} = {json.dumps(value)}\n" for key, value in fields.items())
    )


def renumber_steps(steps_dir: Path, ordered: list[Path]) -> None:
    """Rename step folders to 01-…, 02-… in the given order."""
    moves = [(step_dir, step_dir.name.split("-", 1)[1]) for step_dir in ordered]
    for n, (step_dir, slug) in enumerate(moves, start=1):
        step_dir.rename(steps_dir / f".renumber-{n:02d}-{slug}")
    for n, (_, slug) in enumerate(moves, start=1):
        (steps_dir / f".renumber-{n:02d}-{slug}").rename(steps_dir / f"{n:02d}-{slug}")
