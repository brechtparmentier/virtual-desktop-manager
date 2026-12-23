"""De git-SHA van de broncode waaruit gebouwd wordt.

Zonder stempel is achteraf niet te zien welke commit in een .exe zit; de
versie alleen volstaat niet, want tussen twee builds met dezelfde versie kan
de code verschillen. packaging/VirtueleDesktops.spec roept dit aan.
"""

from __future__ import annotations

import subprocess
import tempfile
from collections.abc import Callable, Sequence
from pathlib import Path

Runner = Callable[[Sequence[str], Path, "str | None"], str]

# GitButler legt een eigen commit bovenop de toegepaste branches. Die commit
# zegt niets over de code, dus stempelen we de branch eronder.
WORKSPACE_SUBJECT = "GitButler Workspace Commit"


def _run_git(args: Sequence[str], root: Path, index: str | None = None) -> str:
    """Geeft de uitvoer terug, of een lege string als git niets kan zeggen."""
    env = None
    if index is not None:
        import os

        env = dict(os.environ, GIT_INDEX_FILE=index)
    try:
        done = subprocess.run(
            ["git", *args],
            cwd=str(root),
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
            env=env,
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    if done.returncode != 0:
        return ""
    return done.stdout.strip()


def _worktree_differs(root: Path, ref: str, run: Runner) -> bool:
    """Wijkt de werkboom af van de commit?

    Met een eigen index, want die van de repository is hier onbetrouwbaar:
    GitButler laat er verwijderingen in staan voor bestanden die gewoon op
    schijf staan, en dan lijkt elke build vuil. Lukt het lezen niet, dan
    blijft de uitkomst 'vuil': liever te voorzichtig dan een valse stempel.
    """
    with tempfile.TemporaryDirectory() as tijdelijk:
        index = str(Path(tijdelijk) / "index")
        run(["read-tree", ref], root, index)
        return bool(run(["status", "--porcelain"], root, index))


def git_sha(root: Path | str, runner: Runner | None = None) -> str:
    """Korte SHA van de commit die gebouwd wordt, met -dirty bij afwijkingen.

    Geen git of geen repository? Dan een lege string: een build hoort daar
    niet op te stuklopen.
    """
    run = _run_git if runner is None else runner
    pad = Path(root)
    ref = "HEAD"
    if run(["log", "-1", "--format=%s", "HEAD"], pad, None) == WORKSPACE_SUBJECT:
        ref = "HEAD^"
    sha = run(["rev-parse", "--short=7", ref], pad, None)
    if not sha:
        return ""
    return f"{sha}-dirty" if _worktree_differs(pad, ref, run) else sha
