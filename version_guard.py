"""Elk versienummer hoort bij één commit; het bouwscript bewaakt dat.

packaging/build.cmd roept dit twee keer aan. "check" stopt het bouwen als
APP_VERSION al bij andere code hoort, of niet hoger is dan een vorige versie.
"record" onthoudt na een geslaagde build het nummer als git-tag, bv. v1.2.0.
De tag staat alleen in deze werkkopie tot iemand hem pusht.
"""

from __future__ import annotations

import re
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

from build_stamp import git_sha
from virtual_desktops import APP_VERSION, build_sha, version_tuple

ROOT = Path(__file__).resolve().parent
VERSION_TAG = re.compile(r"v\d+(\.\d+)+")


def _git(root: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", *args],
        cwd=root,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if done.returncode != 0:
        raise RuntimeError(done.stderr.strip() or f"git {args[0]} mislukte")
    return done.stdout.strip()


def _commit(root: Path, ref: str) -> str:
    return _git(root, "rev-parse", "--verify", f"{ref}^{{commit}}")


def problem(root: Path, version: str, sha: str) -> str | None:
    """Waarom dit nummer niet gebouwd mag worden, of None als het mag.

    sha is de stempel uit build_stamp: een korte commit, met -dirty erachter
    als er wijzigingen zijn die niet in die commit zitten.
    """
    tags = [t for t in _git(root, "tag", "--list").split() if VERSION_TAG.fullmatch(t)]
    own = f"v{version}"
    if own in tags and not sha.endswith("-dirty"):
        if _commit(root, own) == _commit(root, sha):
            return None  # dezelfde code opnieuw bouwen mag
    if own in tags:
        return f"Versie {version} is al gebruikt voor andere code."
    highest = max(tags, key=lambda t: version_tuple(t[1:]), default=None)
    if highest and version_tuple(version) <= version_tuple(highest[1:]):
        return f"Versie {version} is niet hoger dan {highest[1:]}, die al gebouwd is."
    return None


def record(root: Path, version: str, sha: str) -> str:
    """Onthoud het nummer. Een build met losse wijzigingen telt niet mee."""
    if sha.endswith("-dirty"):
        return f"Proefversie met losse wijzigingen: {version} blijft vrij."
    tag = f"v{version}"
    if not _git(root, "tag", "--list", tag):
        _git(root, "tag", "--no-sign", tag, _commit(root, sha))
    return f"Versienummer {version} is nu gebruikt (tag {tag})."


def main(argv: Sequence[str]) -> int:
    if list(argv) not in (["check"], ["record"]):
        print("Gebruik: python version_guard.py check|record")
        return 2
    # Na het bouwen telt wat er in de .exe gestempeld is, niet wat er nu staat.
    sha = git_sha(ROOT) if argv[0] == "check" else build_sha()
    if not sha:
        print("    Geen git-repository: het versienummer is niet gecontroleerd.")
        return 0
    try:
        if argv[0] == "record":
            print(record(ROOT, APP_VERSION, sha))
            return 0
        reason = problem(ROOT, APP_VERSION, sha)
    except (OSError, RuntimeError) as fout:
        print(f"    Versienummer controleren of onthouden mislukt: {fout}")
        return 1
    if reason:
        print(f"    {reason}")
        print("    Verhoog APP_VERSION in virtual_desktops.py en bouw opnieuw.")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
