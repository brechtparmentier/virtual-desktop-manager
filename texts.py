"""Alle teksten die de gebruiker ziet, uit één bestand per taal.

De teksten staan in languages/<taal>.json, als sleutel en tekst. In de code
staat alleen de sleutel: t("parked.title"). Een waarde vul je in met een naam,
bijvoorbeeld t("new.exists", name=naam) voor "Desktop {name} bestaat al.".

Wat naar een logbestand gaat dat een ander programma leest, hoort hier niet:
de velden en keuzes in opruim-<datum>.jsonl moeten in elke taal gelijk blijven.
"""

from __future__ import annotations

import ctypes
import json
import os
import sys
from pathlib import Path

# Voor wie Windows in een taal heeft die de app niet kent.
FALLBACK = "en"
# Gaat voor op alles; de tests en het beeldenscript zetten hiermee de taal vast.
LANGUAGE_ENV = "VIRTUAL_DESKTOPS_LANGUAGE"
# Taalcodes van Windows (het deel zonder land) voor de talen die we hebben.
WINDOWS_LANGUAGES = {0x09: "en", 0x13: "nl"}
LANGUAGE_DIR = Path(__file__).resolve().parent / "languages"


def load(language: str) -> dict[str, str]:
    path = LANGUAGE_DIR / f"{language}.json"
    return json.loads(path.read_text(encoding="utf-8"))


def available() -> list[str]:
    """De talen waarvoor er een bestand is."""
    return sorted(path.stem for path in LANGUAGE_DIR.glob("*.json"))


def windows_language() -> str:
    """De taal waarin Windows zelf staat, of leeg als we die niet kennen."""
    if sys.platform != "win32":
        return ""
    # De onderste tien bits zijn de taal, de rest is het land.
    code = ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF
    return WINDOWS_LANGUAGES.get(code, "")


def saved_language() -> str:
    """De taal die de gebruiker koos, of leeg voor "zoals Windows".

    Hier en niet via virtual_desktops: die module heeft zelf al teksten nodig
    terwijl ze geladen wordt.
    """
    root = Path(os.environ.get("APPDATA") or Path.home())
    try:
        data = json.loads(
            (root / "VirtualDesktopManager" / "config.json").read_text(encoding="utf-8")
        )
    except (OSError, ValueError):
        return ""
    value = data.get("language") if isinstance(data, dict) else ""
    return value if isinstance(value, str) else ""


def choose_language() -> str:
    """De keuze van de gebruiker, anders de taal van Windows, anders Engels."""
    known = available()
    for wanted in (os.environ.get(LANGUAGE_ENV, ""), saved_language(), windows_language()):
        if wanted in known:
            return wanted
    return FALLBACK


# Eén keer gekozen bij de start: een andere taal geldt na een herstart.
LANGUAGE = choose_language()
_TEXTS = load(LANGUAGE)


def t(key: str, /, **values: object) -> str:
    """De tekst bij een sleutel, met de waarden ingevuld.

    Alleen de tekst uit het taalbestand is een sjabloon. Een venstertitel met
    accolades erin wordt dus letterlijk getoond. Ontbreekt een sleutel, dan zie
    je de sleutel zelf: lelijk, maar de app blijft werken.
    """
    template = _TEXTS.get(key)
    return key if template is None else template.format(**values)
