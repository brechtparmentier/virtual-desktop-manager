"""De app draait maar één keer: getest met echte processen naast elkaar."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

import single_instance
from single_instance import OWNER, SILENT, SingleInstance, instance_name

ROOT = Path(__file__).resolve().parent.parent

# De echte main(), met een leeg venster in plaats van de hele app. STOP sluit
# traag af, zoals de app die nog op haar achtergrondtaken wacht.
APP = """
import sys, threading, time
from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import QApplication, QWidget
import virtual_desktops_gui as gui

def zeg(tekst):
    print(tekst, flush=True)

class Venster(QWidget):
    stop = Signal()
    def __init__(self):
        super().__init__()
        self.stop.connect(self._stop, Qt.ConnectionType.QueuedConnection)
        threading.Thread(target=self._luister, daemon=True).start()
    def _luister(self):
        sys.stdin.readline()
        self.stop.emit()
    def _stop(self):
        zeg("STOPT")
        time.sleep(1.5)
        QApplication.quit()
    def refresh(self): zeg("GESTART")
    def _teardown(self): pass
    def _restore_from_tray(self): zeg("NAAR VOREN")
    def _append_log(self, regel): zeg(regel)

gui.DesktopWindow = Venster
gui.warn_not_responding = lambda: zeg("REAGEERT NIET")
raise SystemExit(gui.main())
"""


@pytest.fixture
def start(eigen_appdata: Path):
    lopend: list[subprocess.Popen] = []

    def _start() -> subprocess.Popen:
        proces = subprocess.Popen(
            [sys.executable, "-c", APP],
            cwd=ROOT,
            env={**os.environ, "APPDATA": str(eigen_appdata), "PYTHONIOENCODING": "utf-8"},
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
            encoding="utf-8",
        )
        lopend.append(proces)
        return proces

    yield _start
    for proces in lopend:
        if proces.poll() is None:
            proces.kill()
        proces.communicate()


def regel(proces: subprocess.Popen) -> str:
    return proces.stdout.readline().strip()


def test_second_start_shows_the_first_and_stops(start) -> None:
    eerste = start()
    assert regel(eerste) == "GESTART"
    for _ in range(2):  # ook een derde start werkt
        volgende = start()
        uitvoer, _fout = volgende.communicate(timeout=30)
        assert volgende.returncode == 0
        assert uitvoer.strip() == ""
        assert regel(eerste) == "NAAR VOREN"
        assert "draaide al" in regel(eerste)
    assert eerste.poll() is None


def test_start_during_shutdown_takes_over(start) -> None:
    eerste = start()
    assert regel(eerste) == "GESTART"
    eerste.stdin.write("stop\n")
    eerste.stdin.flush()
    assert regel(eerste) == "STOPT"
    tweede = start()
    assert regel(tweede) == "GESTART"
    assert eerste.wait(timeout=10) == 0


def test_start_after_a_crash_just_works(start) -> None:
    eerste = start()
    assert regel(eerste) == "GESTART"
    eerste.kill()
    eerste.wait(timeout=10)
    assert regel(start()) == "GESTART"


def test_silent_first_instance_is_reported() -> None:
    """Bezet door een ander proces dat nooit antwoordt."""
    code = (
        "import sys; from single_instance import SingleInstance;"
        "s = SingleInstance('Local\\\\vdm-test-stil'); print(s.claim(), flush=True);"
        "sys.stdin.readline()"
    )
    bezet = subprocess.Popen(
        [sys.executable, "-c", code],
        cwd=ROOT,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    )
    try:
        assert regel(bezet) == OWNER
        tweede = SingleInstance("Local\\vdm-test-stil")
        assert tweede.claim(wait_ms=200) == SILENT
        tweede.close()
    finally:
        bezet.communicate("\n", timeout=10)


def test_without_windows_handles_the_app_still_starts(monkeypatch) -> None:
    class Weigert:
        def __getattr__(self, _naam):
            return lambda *_a: None

    monkeypatch.setattr(single_instance, "_kernel32", Weigert())
    assert SingleInstance("Local\\vdm-test-weigert").claim() == OWNER


def test_name_follows_the_data_folder() -> None:
    een = instance_name({"APPDATA": r"C:\data\een\Roaming"})
    assert een == instance_name({"APPDATA": r"c:\DATA\EEN\roaming"})
    assert een != instance_name({"APPDATA": r"C:\data\twee\Roaming"})
