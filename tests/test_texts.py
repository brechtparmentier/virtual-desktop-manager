"""De teksten staan in languages/<taal>.json; de code gebruikt alleen sleutels."""

from __future__ import annotations

import ast
import re
import string
from datetime import datetime, timezone
from pathlib import Path

import pytest

import opruimen
import texts
from opruimen import Candidate
from texts import t
from virtual_desktops import (
    default_desktop_name,
    load_layout_names,
    save_language,
    save_layout_names,
)

ROOT = Path(__file__).resolve().parent.parent
# Bouwgereedschap: die uitvoer ziet alleen wie de app bouwt.
BUILD_TOOLS = {"build_info.py", "build_stamp.py", "version_guard.py"}
MODULES = sorted(p for p in ROOT.glob("*.py") if p.name not in BUILD_TOOLS)

# Hier hoort altijd tekst voor de gebruiker, dus nooit een vaste tekst.
SHOWS_TEXT = {
    "QAction", "QCheckBox", "QLabel", "QPushButton", "StatusChip", "_append_log",
    "_card", "_set_chip", "addAction", "setPlaceholderText", "setText",
    "setToolTip", "setWindowTitle",
}
# Zinnen die geen tekst voor de gebruiker zijn.
NOT_FOR_USERS = {
    "GitButler Workspace Commit",
    "laat staan",  # opruimen.KEEP: vaste waarde in het log
    "Desktop zonder naam",  # opruimen.NAMELESS: vaste waarde in het log
    "geen antwoord",  # single_instance.SILENT: interne uitkomst
    "al op dit scherm",  # screens.ALREADY: interne uitkomst
    "code - insiders",
    "Code - Insiders",
    "Windows Terminal",
    "VS Code",
    "microsoft ",
    " - File Explorer",
    " - Verkenner",
    " (Workspace)",  # zo noemt VS Code het zelf in zijn titelbalk
    "(onbekend)",
}
CODE_LIKE = re.compile(r"\n.*\n|\$|-Desktop|-Hwnd|Get-Desktop|#desktopRow|=== start|queue\.")


def trees():
    for path in MODULES:
        yield path.name, ast.parse(path.read_text(encoding="utf-8"))


def calls_to_t():
    for name, tree in trees():
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "t"
            ):
                yield f"{name}:{node.lineno}", node


def placeholders(template: str) -> set[str]:
    return {field for _t, field, _s, _c in string.Formatter().parse(template) if field}


def test_elke_sleutel_in_de_code_bestaat_en_krijgt_de_juiste_waarden():
    table = texts.load("nl")
    wrong = []
    for where, node in calls_to_t():
        assert len(node.args) == 1 and isinstance(node.args[0], ast.Constant), (
            f"{where}: de sleutel moet letterlijk in de code staan"
        )
        key = node.args[0].value
        given = {item.arg for item in node.keywords}
        if key not in table:
            wrong.append(f"{where}: {key} staat niet in nl.json")
        elif placeholders(table[key]) != given:
            wrong.append(f"{where}: {key} krijgt {given}, verwacht {placeholders(table[key])}")
    assert not wrong, "\n".join(wrong)


def test_geen_ongebruikte_teksten():
    used = {node.args[0].value for _where, node in calls_to_t()}
    used.add("language.name")  # staat in het taalmenu, uit elk bestand apart
    assert set(texts.load("nl")) - used == set()


@pytest.mark.parametrize("path", sorted((ROOT / "languages").glob("*.json")), ids=lambda p: p.stem)
def test_elke_taal_heeft_dezelfde_sleutels_en_waarden(path):
    """Geldt vanzelf ook voor elke taal die er later bij komt."""
    dutch, other = texts.load("nl"), texts.load(path.stem)
    assert set(other) == set(dutch)
    assert {k: placeholders(v) for k, v in other.items()} == {
        k: placeholders(v) for k, v in dutch.items()
    }


def _docstrings(tree: ast.AST) -> set[int]:
    return {
        id(node.value)
        for node in ast.walk(tree)
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant)
    }


def test_geen_vaste_schermtekst_meer_in_de_code():
    found = []
    for name, tree in trees():
        skip = _docstrings(tree)
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                called = getattr(node.func, "id", getattr(node.func, "attr", ""))
                if called in SHOWS_TEXT and node.args:
                    for part in ast.walk(node.args[0]):
                        if isinstance(part, ast.Call):
                            break
                        if isinstance(part, ast.Constant) and isinstance(part.value, str):
                            if re.search(r"[A-Za-z]{2}", part.value):
                                found.append(f"{name}:{part.lineno} {part.value!r}")
            if not isinstance(node, ast.Constant) or not isinstance(node.value, str):
                continue
            text = node.value
            if id(node) in skip or text in NOT_FOR_USERS or CODE_LIKE.search(text):
                continue
            if re.search(r"[A-Za-z]{2,}[^A-Za-z]* [^A-Za-z]*[A-Za-z]{2,}", text):
                found.append(f"{name}:{node.lineno} {text!r}")
    assert not found, "\n".join(sorted(set(found)))


def test_alle_talen_zijn_echt_vertaald():
    """Een vergeten vertaling valt op als een lange tekst letterlijk gelijk is."""
    dutch, english = texts.load("nl"), texts.load("en")
    same = [k for k, v in dutch.items() if english[k] == v and len(v.split()) > 3]
    assert same == []


@pytest.mark.parametrize(
    ("env", "saved", "windows", "expected"),
    [
        ("", "", "nl", "nl"),
        ("", "", "en", "en"),
        ("", "", "", "en"),  # bv. een Franse Windows
        ("", "nl", "en", "nl"),
        ("", "xx", "nl", "nl"),  # een taal die we niet hebben
        ("en", "nl", "nl", "en"),
    ],
)
def test_taalkeuze(monkeypatch, env, saved, windows, expected):
    monkeypatch.setenv(texts.LANGUAGE_ENV, env)
    monkeypatch.setattr(texts, "saved_language", lambda: saved)
    monkeypatch.setattr(texts, "windows_language", lambda: windows)
    assert texts.choose_language() == expected


def test_gekozen_taal_wordt_onthouden_naast_de_andere_instellingen():
    save_layout_names(["Werk"])
    save_language("en")
    assert texts.saved_language() == "en"
    assert load_layout_names() == ["Werk"]
    save_language("")
    assert texts.saved_language() == ""


def test_kapotte_instellingen_houden_de_start_niet_tegen(eigen_appdata):
    folder = eigen_appdata / "VirtualDesktopManager"
    folder.mkdir()
    for inhoud in ("{", "[]", '{"language": 3}'):
        (folder / "config.json").write_text(inhoud, encoding="utf-8")
        assert texts.saved_language() == ""


def test_accolades_in_een_titel_blijven_letterlijk():
    titel = "main.py {naam} {} - Editor"
    assert t("log.pin", title=titel) == f"Vastpinnen: {titel}"


def test_ontbrekende_sleutel_breekt_de_app_niet():
    assert t("bestaat.niet", name="x") == "bestaat.niet"


def test_waarden_in_het_opruimlog_liggen_vast(monkeypatch):
    """Een ander programma kan deze woorden lezen, in welke taal je ook werkt."""
    assert (opruimen.KEEP, opruimen.PARK, opruimen.CLOSE, opruimen.IGNORED) == (
        "laat staan", "parkeren", "sluiten", "genegeerd",
    )
    monkeypatch.setitem(texts._TEXTS, "question.nameless", "Unnamed desktop")
    nu = datetime(2026, 12, 23, 12, 0, tzinfo=timezone.utc)
    lang_geleden = datetime(2026, 12, 23, 1, 0, tzinfo=timezone.utc)
    (gekozen,) = opruimen.pick_candidates(
        now=nu,
        desktops=[opruimen.DesktopState("{A}", "", 2 * 1024**3)],
        apps=[],
        seen=opruimen.Seen(earliest=lang_geleden),
    )
    assert isinstance(gekozen, Candidate)
    assert gekozen.label == "Unnamed desktop"
    record = opruimen.answer_record(nu, gekozen, opruimen.PARK)
    assert (record["app"], record["keuze"]) == ("Desktop zonder naam", "parkeren")


def test_naam_van_een_naamloze_desktop_volgt_de_module_niet_de_taal(monkeypatch):
    """De module noemt hem altijd "Desktop N"; de app vergelijkt daarmee."""
    monkeypatch.setitem(texts._TEXTS, "desktop.fallback", "Bureau {number}")
    assert default_desktop_name(0) == "Desktop 1"


def test_taalbestanden_gaan_mee_in_de_installatie():
    spec = (ROOT / "packaging" / "VirtueleDesktops.spec").read_text(encoding="utf-8")
    assert '"languages", "*.json"' in spec


def test_taalmenu_toont_de_keuze_en_bewaart_ze(monkeypatch):
    from PySide6.QtWidgets import QApplication, QMessageBox

    from virtual_desktops_gui import DesktopWindow

    _app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(QMessageBox, "information", lambda *_a: None)
    window = DesktopWindow()

    def chosen() -> list[str]:
        menu = window._language_menu(window)
        return [action.text() for action in menu.actions() if action.isChecked()]

    names = [action.text() for action in window._language_menu(window).actions()]
    assert names == ["Zoals Windows", "English", "Nederlands"]
    assert chosen() == ["Zoals Windows"]
    window._set_language("en")
    assert chosen() == ["English"]
