"""Bewaakt de levensduur van TaskWorker.

Achtergrond: de app gooide een worker weg zodra die zijn resultaat meldde. Dat
signaal wordt nog vanuit run() gestuurd, dus de thread draaide dan nog. Een
QThread vernietigen terwijl hij draait breekt Qt hardhandig af — 14 crashes in
30 dagen, 0xC0000409 in Qt6Core.dll, en geen spoor in app.log omdat het proces
meteen weg was.

Deze tests dwingen dat venster af in plaats van te hopen op de race. Wie het
opruimen terugzet naar de resultaathandler, laat hier niet één test falen maar
de hele testrun crashen — precies zoals de app deed.
"""

from __future__ import annotations

import os
import threading
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("PySide6")

from PySide6.QtCore import QObject
from PySide6.QtWidgets import QApplication
from shiboken6 import Shiboken

from qt_hulp import WACHT, pomp_tot
from virtual_desktops_gui import DesktopWindow, TaskWorker



class GestuurdeWorker(TaskWorker):
    """Als TaskWorker, maar run() blijft na het melden hangen tot de test lost.

    Met een slot in plaats van een sleep: het racevenster staat dan open zolang
    de test wil, ongeacht hoe druk de machine is. Een tijdgebonden variant hiervan
    liet onder belasting een draaiende thread achter, en die werd bij het
    afsluiten van de interpreter alsnog vernietigd — dezelfde crash, nu door de
    test veroorzaakt.
    """

    def __init__(self, fn, slot: threading.Event, parent=None) -> None:
        super().__init__(fn, parent)
        self._slot = slot

    def run(self) -> None:
        self.finished_ok.emit(self._fn())
        # De grens is een noodrem: raakt een test in de fout voor hij lost, dan
        # loopt de thread alsnog uit in plaats van te blijven staan.
        self._slot.wait(WACHT)


def _app() -> QApplication:
    existing = QApplication.instance()
    return existing if existing is not None else QApplication([])


# Workers waarvan de thread na de noodrem nog liep: hun ouder blijft hier
# leven, zodat Python hem niet samen met een draaiende QThread opruimt.
_VASTGEHOUDEN: list[QObject] = []


def test_the_result_really_does_arrive_while_the_thread_still_runs() -> None:
    # Zonder deze vaststelling bewijst de volgende test niets: dan zou het
    # opruimen toevallig veilig zijn in plaats van door opzet.
    app = _app()
    ouder = QObject()
    slot = threading.Event()
    gezien: dict[str, object] = {}
    worker = GestuurdeWorker(lambda: 42, slot, parent=ouder)
    worker.finished_ok.connect(
        lambda value: gezien.update(waarde=value, draaide_nog=worker.isRunning())
    )
    worker.start()
    try:
        assert pomp_tot(app, lambda: "waarde" in gezien)
        assert gezien["waarde"] == 42
        assert gezien["draaide_nog"] is True
    finally:
        slot.set()
        # Vóór de frame afloopt: faalt een assert hierboven, dan ruimt Python
        # `ouder` op, en daarmee de nog draaiende thread. Dat zou de hele run
        # afbreken in plaats van deze test te laten falen. Loopt de thread na
        # de noodrem nog, dan blijft de ouder leven en faalt de test hieronder.
        if not worker.wait(int(WACHT * 1000)):
            _VASTGEHOUDEN.append(ouder)
    assert pomp_tot(app, lambda: not Shiboken.isValid(worker))


def test_a_worker_survives_being_let_go_the_moment_it_reports() -> None:
    # Het patroon van _on_task_ok: de handler laat zijn verwijzing los zodra het
    # resultaat er is, terwijl de thread nog draait. De worker hangt aan een
    # ouder, net als in de app aan het venster. Zou het opruimen aan het
    # resultaat hangen in plaats van aan finished, dan sterft deze testrun hier
    # met 0xC0000409 in plaats van dat er een test faalt.
    app = _app()
    ouder = QObject()
    slot = threading.Event()
    gezien: dict[str, object] = {}
    worker = GestuurdeWorker(lambda: "klaar", slot, parent=ouder)
    worker.finished_ok.connect(lambda value: gezien.update(waarde=value))
    worker.start()
    try:
        assert pomp_tot(app, lambda: "waarde" in gezien)
        assert worker.isRunning()
    finally:
        slot.set()
        # Vóór de frame afloopt: faalt een assert hierboven, dan ruimt Python
        # `ouder` op, en daarmee de nog draaiende thread. Dat zou de hele run
        # afbreken in plaats van deze test te laten falen. Loopt de thread na
        # de noodrem nog, dan blijft de ouder leven en faalt de test hieronder.
        if not worker.wait(int(WACHT * 1000)):
            _VASTGEHOUDEN.append(ouder)
    # Uitpompen tot de worker echt weg is: zo blijft er geen draaiende thread
    # achter die bij het afsluiten van de interpreter alsnog vernietigd wordt.
    assert pomp_tot(app, lambda: not Shiboken.isValid(worker))
    assert gezien["waarde"] == "klaar"


def test_a_finished_worker_is_cleaned_up_on_its_own() -> None:
    # En het moet ook echt opgeruimd raken: elke poll maakt een worker, dus
    # blijven ze anders een halve dag liggen.
    app = _app()
    gezien: dict[str, object] = {}
    worker = TaskWorker(lambda: 1)
    worker.finished_ok.connect(lambda value: gezien.update(waarde=value))
    worker.start()
    assert pomp_tot(app, lambda: "waarde" in gezien)
    worker.wait(2000)
    assert pomp_tot(app, lambda: not Shiboken.isValid(worker))


def test_the_cleanup_hangs_on_finished_and_not_on_the_result() -> None:
    # Qt garandeert dat finished pas afgaat nadat run() is teruggekeerd. Daar
    # hoort het opruimen aan, en nergens anders.
    worker = TaskWorker(lambda: None)
    assert worker.receivers("2finished()") >= 1


def test_detach_worker_actually_disconnects(tmp_path: Path) -> None:
    # worker.disconnect() zonder argumenten bestaat niet in PySide6 en wierp een
    # TypeError die werd opgevangen, dus er werd nooit iets losgeknoopt.
    _app()
    window = DesktopWindow(config_path=tmp_path / "config.json")
    worker = TaskWorker(lambda: 1)
    ontvangen: list[object] = []
    worker.finished_ok.connect(ontvangen.append)
    worker.failed.connect(ontvangen.append)

    window._detach_worker(worker)

    worker.finished_ok.emit("resultaat")
    worker.failed.emit("fout")
    assert ontvangen == []


def test_detaching_keeps_the_cleanup_connected(tmp_path: Path) -> None:
    # Het losknopen mag finished niet meenemen, anders lekt elke worker.
    _app()
    window = DesktopWindow(config_path=tmp_path / "config.json")
    worker = TaskWorker(lambda: 1)
    worker.finished_ok.connect(lambda _value: None)
    worker.failed.connect(lambda _message: None)
    window._detach_worker(worker)
    assert worker.receivers("2finished()") >= 1


@pytest.mark.filterwarnings("ignore::RuntimeWarning")
def test_detaching_twice_is_harmless(tmp_path: Path) -> None:
    # PySide6 moppert bij het losknopen van een leeg signaal; dat mag geen fout
    # worden, want het afsluiten knoopt los wat de handler misschien al deed.
    _app()
    window = DesktopWindow(config_path=tmp_path / "config.json")
    worker = TaskWorker(lambda: 1)
    worker.finished_ok.connect(lambda _value: None)
    window._detach_worker(worker)
    window._detach_worker(worker)


def test_teardown_survives_an_already_cleaned_up_worker(tmp_path: Path) -> None:
    # Bij het afsluiten kan een worker al via finished opgeruimd zijn; dat mag
    # het afsluiten niet alsnog onderuithalen.
    app = _app()
    window = DesktopWindow(config_path=tmp_path / "config.json")
    worker = TaskWorker(lambda: 1)
    worker.start()
    worker.wait(2000)
    assert pomp_tot(app, lambda: not Shiboken.isValid(worker))
    window._worker = worker
    window._teardown()
    assert window._worker is None
