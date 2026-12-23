"""Zoekt persoonlijke gegevens en geheimen in de bestanden van deze repo.

    python tools/controleer_prive.py
    python tools/controleer_prive.py --woorden pad\\naar\\lijst.txt

Draait bij elke PR. Met --woorden geef je een eigen lijst mee, één woord per
regel. Die lijst hoort niet in deze repo te staan.

De uitvoer toont bestand, regel en soort, nooit de gevonden tekst zelf: het
logboek van een publieke repo is ook publiek.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Verzonnen gebruikersnamen die in tests en voorbeelden mogen staan.
VOORBEELDNAMEN = {"b", "dev", "naam", "gebruiker", "public"}

PATRONEN = {
    "e-mailadres": re.compile(r"\b[\w.+-]+@(?!users\.noreply\.github\.com)[\w-]+(?:\.[\w-]+)+\b"),
    "privésleutel": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "token": re.compile(
        r"\b(?:gh[pousr]_\w{20,}|github_pat_\w{20,}|sk-[\w-]{20,}|AKIA[0-9A-Z]{16}"
        r"|xox[abprs]-[\w-]{10,}|AIza[\w-]{30,})"
    ),
    "wachtwoord": re.compile(
        r"(?i)\b(?:password|passwd|wachtwoord|secret|api[_-]?key)\b\s*[:=]\s*[\"'][^\"']{6,}[\"']"
    ),
    "gesprekslink": re.compile(r"https?://(?:claude\.ai|chatgpt\.com|chat\.openai\.com)/\S+"),
}
THUISMAP = re.compile(r"(?i)(?:[a-z]:[\\/]+users[\\/]+|/home/)([\w.-]+)")


def controleer_tekst(tekst: str, woorden: tuple[str, ...] = ()) -> list[tuple[int, str]]:
    """Geeft per treffer het regelnummer en de soort."""
    gevonden: list[tuple[int, str]] = []
    for nummer, regel in enumerate(tekst.splitlines(), start=1):
        for soort, patroon in PATRONEN.items():
            if patroon.search(regel):
                gevonden.append((nummer, soort))
        if any(naam.lower() not in VOORBEELDNAMEN for naam in THUISMAP.findall(regel)):
            gevonden.append((nummer, "thuismap met een echte naam"))
        klein = regel.lower()
        if any(woord.lower() in klein for woord in woorden):
            gevonden.append((nummer, "woord uit de eigen lijst"))
    return gevonden


def is_binair(inhoud: bytes) -> bool:
    """Zelfde vuistregel als git. In een PNG lijkt willekeur soms op een adres."""
    return b"\0" in inhoud[:8000]


def bestanden(root: Path) -> list[Path]:
    uit = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=root,
        capture_output=True,
        check=True,
    ).stdout.decode("utf-8")
    return [root / naam for naam in uit.split("\0") if naam]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Zoekt persoonlijke gegevens in de repo.")
    parser.add_argument("--woorden", type=Path, help="eigen lijst, één woord per regel")
    args = parser.parse_args(argv)
    woorden: tuple[str, ...] = ()
    if args.woorden:
        regels = args.woorden.read_text(encoding="utf-8").splitlines()
        woorden = tuple(regel.strip() for regel in regels if regel.strip())

    treffers = 0
    paden = [pad for pad in bestanden(ROOT) if pad.is_file()]
    for pad in paden:
        naam = pad.relative_to(ROOT).as_posix()
        if controleer_tekst(naam, woorden):
            print(f"{naam}: bestandsnaam")
            treffers += 1
        inhoud = pad.read_bytes()
        if is_binair(inhoud):
            continue
        tekst = inhoud.decode("utf-8", errors="ignore")
        for nummer, soort in controleer_tekst(tekst, woorden):
            print(f"{naam}:{nummer}: {soort}")
            treffers += 1
    print(f"{len(paden)} bestanden nagekeken, {treffers} treffer(s).")
    return 1 if treffers else 0


if __name__ == "__main__":
    sys.exit(main())
