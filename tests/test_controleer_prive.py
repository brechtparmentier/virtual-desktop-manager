from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

from controleer_prive import controleer_tekst, is_binair  # noqa: E402

# In stukken geschreven, anders vindt de controle dit bestand zelf.
AT = "@"
FOUT = [
    ("mail naar iemand" + AT + "example.org", "e-mailadres"),
    ("-----BEGIN RSA " + "PRIVATE KEY-----", "privésleutel"),
    ("ghp" + "_" + "a" * 36, "token"),
    ("password" + ' = "' + 'geheim123"', "wachtwoord"),
    ("https://claude" + ".ai/code/x", "gesprekslink"),
    ("C:\\Users" + "\\Jan\\bestand.txt", "thuismap met een echte naam"),
    ("/home" + "/jan/repos", "thuismap met een echte naam"),
]


@pytest.mark.parametrize(("regel", "soort"), FOUT)
def test_private_data_is_found(regel: str, soort: str) -> None:
    assert controleer_tekst("schoon\n" + regel) == [(2, soort)]


def test_examples_are_allowed() -> None:
    assert controleer_tekst(r"C:\Users\b\Downloads en /home/dev/repos") == []
    assert controleer_tekst("1+x" + AT + "users.noreply.github.com") == []


def test_own_words_are_found_without_case() -> None:
    assert controleer_tekst("Dit is GEHEIMPROJECT", ("geheimproject",)) == [
        (1, "woord uit de eigen lijst")
    ]


def test_an_image_is_skipped_but_text_is_not() -> None:
    assert is_binair(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR")
    assert not is_binair("Privé en gewoon".encode("utf-8"))
