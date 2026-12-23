"""Alle teksten die de gebruiker ziet, uit één bestand per taal.

De teksten staan in languages/<taal>.json, als sleutel en tekst. In de code
staat alleen de sleutel: t("parked.title"). Een waarde vul je in met een naam,
bijvoorbeeld t("new.exists", name=naam) voor "Desktop {name} bestaat al.".

Wat naar een logbestand gaat dat een ander programma leest, hoort hier niet:
de velden en keuzes in opruim-<datum>.jsonl moeten in elke taal gelijk blijven.
"""

from __future__ import annotations

import json
from pathlib import Path

LANGUAGE = "nl"
LANGUAGE_DIR = Path(__file__).resolve().parent / "languages"


def load(language: str) -> dict[str, str]:
    path = LANGUAGE_DIR / f"{language}.json"
    return json.loads(path.read_text(encoding="utf-8"))


_TEXTS = load(LANGUAGE)


def t(key: str, /, **values: object) -> str:
    """De tekst bij een sleutel, met de waarden ingevuld.

    Alleen de tekst uit het taalbestand is een sjabloon. Een venstertitel met
    accolades erin wordt dus letterlijk getoond. Ontbreekt een sleutel, dan zie
    je de sleutel zelf: lelijk, maar de app blijft werken.
    """
    template = _TEXTS.get(key)
    return key if template is None else template.format(**values)
