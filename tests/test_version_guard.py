"""Een versienummer mag maar voor één commit gebruikt worden."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

import version_guard
from version_guard import problem, record


def git(root: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-c", "user.name=Test", "-c", "user.email=test@localhost", *args],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


def commit(root: Path, text: str) -> str:
    (root / "code.txt").write_text(text, encoding="utf-8")
    git(root, "add", "code.txt")
    git(root, "commit", "-q", "--no-gpg-sign", "-m", text)
    return git(root, "rev-parse", "--short=7", "HEAD")


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    git(tmp_path, "init", "-q")
    return tmp_path


def test_number_is_free_until_it_is_built(repo: Path) -> None:
    eerste = commit(repo, "een")
    assert problem(repo, "1.2.0", eerste) is None
    record(repo, "1.2.0", eerste)
    assert problem(repo, "1.2.0", eerste) is None  # zelfde code opnieuw bouwen
    assert "al gebruikt" in problem(repo, "1.2.0", f"{eerste}-dirty")
    tweede = commit(repo, "twee")
    assert "al gebruikt" in problem(repo, "1.2.0", tweede)
    assert problem(repo, "1.2.1", tweede) is None


def test_number_must_go_up(repo: Path) -> None:
    record(repo, "1.10.0", commit(repo, "een"))
    git(repo, "tag", "los-label")
    tweede = commit(repo, "twee")
    assert "niet hoger dan 1.10.0" in problem(repo, "1.9.0", tweede)
    assert problem(repo, "1.11.0", tweede) is None


def test_trial_build_does_not_use_up_the_number(repo: Path) -> None:
    sha = commit(repo, "een")
    assert "blijft vrij" in record(repo, "1.2.0", f"{sha}-dirty")
    assert git(repo, "tag", "--list") == ""


def test_annotated_tag_counts_too(repo: Path) -> None:
    sha = commit(repo, "een")
    git(repo, "tag", "--no-sign", "-a", "v1.2.0", "-m", "uitgave")
    assert problem(repo, "1.2.0", sha) is None
    assert "al gebruikt" in problem(repo, "1.2.0", commit(repo, "twee"))


def test_exit_codes(repo: Path, monkeypatch: pytest.MonkeyPatch, capsys) -> None:
    monkeypatch.setattr(version_guard, "ROOT", repo)
    monkeypatch.setattr(version_guard, "APP_VERSION", "1.2.0")
    monkeypatch.setattr(version_guard, "build_sha", lambda: git(repo, "rev-parse", "--short=7", "HEAD"))
    commit(repo, "een")
    assert version_guard.main(["check"]) == 0
    assert version_guard.main(["record"]) == 0
    commit(repo, "twee")
    assert version_guard.main(["check"]) == 1
    assert "Verhoog APP_VERSION" in capsys.readouterr().out
    assert version_guard.main([]) == 2


def test_source_without_git_still_builds(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(version_guard, "git_sha", lambda _root: "")
    assert version_guard.main(["check"]) == 0


def test_build_script_checks_first_and_records_last() -> None:
    script = (Path(version_guard.__file__).parent / "packaging" / "build.cmd").read_text("utf-8")
    assert script.index("version_guard.py check ||") < script.index("PyInstaller --noconfirm")
    assert script.index("version_guard.py record ||") > script.index('"%ISCC%" /D')
