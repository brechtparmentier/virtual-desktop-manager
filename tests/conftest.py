"""Houdt de testrun weg van de echte gebruikersmap.

De GUI-tests bouwen een echt DesktopWindow, en dat schrijft elke logregel naar
%APPDATA%\\VirtualDesktopManager\\app.log. Zonder deze afscherming vulde een
testrun het logbestand van de gebruiker met honderden regels, inclusief
verzonnen fouten als "FOUT: iets ging mis". Dat is precies het bestand dat de
handleiding je laat nakijken wanneer er iets misgaat, en app_log gooit het boven
512 KB weg — testruis duwt er dus echte sporen uit.

Sinds er ook tijdregistratie in zit weegt het zwaarder: onder diezelfde map
staan de dagbestanden met gewerkte uren. Die mogen door een testrun nooit
aangeraakt worden.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

from qt_hulp import pomp_tot

# Vóór het importeren van de testmodules, die PySide6 op moduleniveau laden.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
# De tests verwachten Nederlandse teksten, ook op een Engelstalige Windows.
os.environ["VIRTUAL_DESKTOPS_LANGUAGE"] = "nl"


@pytest.fixture(autouse=True)
def eigen_appdata(tmp_path_factory, monkeypatch) -> Path:
    """Geef elke test een eigen APPDATA.

    Zowel app_log als activity_store en config_path lezen de omgevingsvariabele
    op het moment van gebruik, dus dit vangt ze alle drie. Autouse en niet
    alleen op de GUI-tests: de volgende test die per ongeluk naar de echte map
    schrijft, hoort er niet te kunnen zijn.
    """
    root = tmp_path_factory.mktemp("appdata")
    monkeypatch.setenv("APPDATA", str(root))
    return root


@pytest.fixture(autouse=True)
def ruim_vensters_op(monkeypatch):
    """Breek na elke test elk DesktopWindow af, ook als de test faalde.

    Anders leven ze door in de volgende tests, met hun workers, timers en een
    klaarstaande singleShot(_pin_switcher). Een latere test die de lus laat
    draaien, verwerkt dan hun achtergebleven gebeurtenissen: een draaiende
    QThread die vernietigd wordt, of een echte PowerShell-pin die bij het
    afsluiten nog loopt. Allebei breken ze de hele run af in plaats van één
    test te laten falen.
    """
    yield
    if "virtual_desktops_gui" not in sys.modules:
        return
    from PySide6.QtCore import QEvent
    from PySide6.QtWidgets import QApplication
    from shiboken6 import Shiboken

    from virtual_desktops_gui import DesktopWindow, TaskWorker

    app = QApplication.instance()
    if app is None:
        return
    # De poort dicht vóór er iets verwerkt wordt, wat de test ook zette:
    # onder offscreen pint _pin_switcher niets en start dus geen PowerShell.
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    vensters = [w for w in app.topLevelWidgets() if isinstance(w, DesktopWindow)]
    eerste_fout: Exception | None = None
    for venster in list(vensters):
        try:
            venster._teardown()
        except Exception as fout:  # noqa: BLE001 — eerst alles opruimen
            eerste_fout = eerste_fout or fout
        # _teardown kent alleen de workers in zijn attributen. Een test die
        # zo'n attribuut zelf op None zet, laat een thread achter die anders
        # samen met het venster vernietigd wordt terwijl hij nog draait.
        for worker in venster.findChildren(TaskWorker):
            if not worker.wait(5000):
                eerste_fout = eerste_fout or AssertionError(
                    "een TaskWorker draaide na 5 s nog; venster niet opgeruimd"
                )
                break
        else:
            venster.deleteLater()
            continue
        # Een thread die blijft lopen: het venster niet vernietigen, anders
        # breekt de hele run af in plaats van dat deze test faalt.
        vensters.remove(venster)
    # Eerst de achtergebleven signalen afhandelen terwijl de vensters nog
    # bestaan, dan de verwijderingen. processEvents doet die laatste niet voor
    # een deleteLater van buiten een gebeurtenislus, zoals hier.
    app.processEvents()
    app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    opgeruimd = pomp_tot(
        app, lambda: not any(Shiboken.isValid(w) for w in vensters)
    )
    if eerste_fout is not None:
        raise eerste_fout
    assert opgeruimd, "een DesktopWindow raakte na de test niet opgeruimd"
