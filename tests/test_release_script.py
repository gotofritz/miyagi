"""The script that publishes a merged version, run with a stand-in for `gh`."""

import os
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parent.parent / ".github" / "scripts" / "release-python.sh"

# It knows the tags in $FAKE/released, and writes down what it is asked to create.
GH = """#!/usr/bin/env bash
case "$1 $2" in
  "release view") grep -qx -- "$3" "$FAKE/released" ;;
  "release create")
    echo "$*" >>"$FAKE/created"
    while [[ $# -gt 0 && "$1" != --notes-file ]]; do shift; done
    cat "$2" >>"$FAKE/notes" ;;
  *) exit 9 ;;
esac
"""

CHANGELOG = "## v0.2.0 (2026-12-30)\n\n### Feat\n\n- new\n\n## v0.1.0 (2026-12-01)\n\n- old\n"


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A repository whose version 0.2.0 is not released yet."""
    folder = tmp_path / "repo"
    folder.mkdir()
    subprocess.run(["git", "init", "-q", str(folder)], check=True)
    write_project(folder)
    fake = tmp_path / "fake"
    fake.mkdir()
    (fake / "released").write_text("v0.1.0\n")
    (fake / "gh").write_text(GH)
    (fake / "gh").chmod(0o755)
    return folder


def write_project(
    folder: Path, *, version: str = "0.2.0", tag: str = "v$version", changelog: str = CHANGELOG
) -> None:
    """Write a project that commitizen is set up for."""
    folder.mkdir(exist_ok=True)
    (folder / "pyproject.toml").write_text(
        f'[project]\nversion = "{version}"\n\n[tool.commitizen]\ntag_format = "{tag}"\n'
    )
    (folder / "CHANGELOG.md").write_text(changelog)


def publish(repo: Path) -> tuple[subprocess.CompletedProcess[str], str, str]:
    """Run the script, and give its result, what `gh` created and the notes."""
    subprocess.run(["git", "-C", str(repo), "add", "."], check=True)
    fake = repo.parent / "fake"
    env = os.environ | {
        "PATH": f"{fake}:{os.environ['PATH']}",
        "FAKE": str(fake),
        "GITHUB_REPOSITORY": "someone/project",
    }
    done = subprocess.run(
        ["bash", str(SCRIPT), "abc123"], cwd=repo, env=env, capture_output=True, text=True
    )
    created, notes = fake / "created", fake / "notes"
    return (
        done,
        created.read_text() if created.exists() else "",
        notes.read_text() if notes.exists() else "",
    )


def test_release_new_version_is_published_with_its_section(repo: Path) -> None:
    """The notes are the version's own section, on the commit that passed."""
    done, created, notes = publish(repo)
    assert done.returncode == 0, done.stderr
    assert "release create v0.2.0 " in created
    assert "--target abc123" in created
    assert "- new" in notes
    assert "- old" not in notes


def test_release_version_already_released_publishes_nothing(repo: Path) -> None:
    """A push without a new version changes nothing."""
    (repo.parent / "fake" / "released").write_text("v0.2.0\n")
    done, created, _ = publish(repo)
    assert (done.returncode, created) == (0, "")


def test_release_project_in_subfolder_is_published_with_its_own_tag(repo: Path) -> None:
    """The tag comes from the project's own `tag_format`."""
    (repo / "pyproject.toml").unlink()
    (repo / "CHANGELOG.md").unlink()
    write_project(
        repo / "tools", tag="tools-v${version}", changelog=CHANGELOG.replace("## v", "## tools-v")
    )
    done, created, notes = publish(repo)
    assert done.returncode == 0, done.stderr
    assert "release create tools-v0.2.0 " in created
    assert "- new" in notes


def test_release_never_released_publishes_nothing(repo: Path) -> None:
    """Before the first `make release` there is no changelog."""
    (repo / "CHANGELOG.md").unlink()
    done, created, _ = publish(repo)
    assert (done.returncode, created) == (0, "")


def test_release_without_commitizen_publishes_nothing(repo: Path) -> None:
    """A project that does not use commitizen is left alone."""
    (repo / "pyproject.toml").write_text('[project]\nversion = "0.2.0"\n')
    done, created, _ = publish(repo)
    assert (done.returncode, created) == (0, "")


def test_release_section_missing_fails_and_names_version_and_file(repo: Path) -> None:
    """A version bumped by hand has no section."""
    write_project(repo, version="0.3.0")
    done, created, _ = publish(repo)
    assert (done.returncode, created) == (1, "")
    assert "CHANGELOG.md has no section for v0.3.0" in done.stderr


def test_release_version_under_legacy_tag_publishes_nothing(repo: Path) -> None:
    """A version released before the tag format changed is not published again."""
    pyproject = repo / "pyproject.toml"
    text = pyproject.read_text().replace('"v$version"', '"server-v$version"')
    pyproject.write_text(text + 'legacy_tag_formats = ["v$version"]\n')
    (repo.parent / "fake" / "released").write_text("v0.2.0\n")
    done, created, _ = publish(repo)
    assert (done.returncode, created) == (0, "")


def test_release_workflow_runs_the_script_with_bash() -> None:
    """A repository that got the script from frip has it without the executable bit."""
    workflow = SCRIPT.parent.parent / "workflows" / "release-python.yml"

    assert f"run: bash .github/scripts/{SCRIPT.name}" in workflow.read_text()
