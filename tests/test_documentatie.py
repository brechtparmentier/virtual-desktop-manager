"""Elke verwijzing in de documentatie moet naar een bestaand bestand of kopje gaan."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
PAGINAS = sorted([*ROOT.glob("*.md"), *ROOT.glob("docs/**/*.md")])
LINK = re.compile(r"\]\(([^)\s]+)\)")


def ankers(pagina: Path) -> set[str]:
    """De namen die GitHub van de kopjes maakt."""
    kopjes = re.findall(r"(?m)^#+ (.+)$", pagina.read_text(encoding="utf-8"))
    return {re.sub(r"[^\w\- ]", "", kop.lower()).replace(" ", "-") for kop in kopjes}


@pytest.mark.parametrize("pagina", PAGINAS, ids=lambda p: p.name)
def test_links_go_somewhere(pagina: Path) -> None:
    for doel in LINK.findall(pagina.read_text(encoding="utf-8")):
        if doel.startswith("https://"):
            continue
        naam, _, anker = doel.partition("#")
        bestand = (pagina.parent / naam).resolve() if naam else pagina
        assert bestand.is_file(), f"{pagina.name}: {doel} bestaat niet"
        if anker:
            assert anker in ankers(bestand), f"{pagina.name}: kopje {doel} bestaat niet"
