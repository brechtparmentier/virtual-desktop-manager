"""Maakt de schermafbeeldingen voor de README, met verzonnen gegevens.

    python tools/maak_schermafbeeldingen.py

Eén reeks per taal, in docs/images/<taal>.

Alles draait buiten beeld (offscreen) en met een eigen, tijdelijke APPDATA. De
metingen van echte vensters, desktops en geheugen staan uit: er kan dus niets
van je eigen scherm in de beelden belanden. Opnieuw draaien na een wijziging aan
de vensters is genoeg om de README bij te werken.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BEELDEN = ROOT / "docs" / "images"
TALEN = ("en", "nl")
# De app kiest haar taal bij het laden, dus elke taal krijgt een eigen proces.
TAAL = sys.argv[1] if len(sys.argv) > 1 else "en"
if TAAL not in TALEN:
    sys.exit(f"onbekende taal: {TAAL}")

# Vóór het laden van PySide6. Schaal 2 geeft scherpe tekst op elk scherm.
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["VIRTUAL_DESKTOPS_LANGUAGE"] = TAAL
os.environ["QT_SCALE_FACTOR"] = "2"
os.environ.setdefault("QT_QPA_FONTDIR", str(Path(os.environ["WINDIR"]) / "Fonts"))
sys.path.insert(0, str(ROOT))

from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication, QWidget

import virtual_desktops_gui as gui
from opruimen import Candidate, Survey
from parking import ParkCandidate
from parking_store import ParkedWindow, Reopen
from process_info import MemoryReport
from texts import t
from virtual_desktops import APP_VERSION, Desktop, WindowInfo

GB = 1024**3
NU = datetime(2026, 1, 15, 14, 0, tzinfo=timezone(timedelta(hours=1)))
NAMEN = {
    "nl": {
        "desktops": ("Verbouwing keuken", "Moestuin", "Reis Portugal", "Boekhouding"),
        "chrome": "Keukenkasten vergelijken",
        "excel": "Budget keuken.xlsx",
        "word": "Vragen aan de aannemer.docx",
        "code": "plattegrond",
        "notepad": "maten.txt",
        "opstelling": ("Allerlei", "Verbouwing keuken", "Boekhouding", "Mail"),
        "zin": "Offertes vergelijken, daarna de aannemer bellen.",
    },
    "en": {
        "desktops": ("Kitchen renovation", "Vegetable garden", "Trip to Portugal", "Bookkeeping"),
        "chrome": "Compare kitchen cabinets",
        "excel": "Kitchen budget.xlsx",
        "word": "Contractor questions.docx",
        "code": "floor-plan",
        "notepad": "measurements.txt",
        "opstelling": ("General", "Kitchen renovation", "Bookkeeping", "Mail"),
        "zin": "Compare the quotes, then call the contractor.",
    },
}[TAAL]
GUIDS = [f"{{AAAAAAAA-0000-0000-0000-00000000000{n}}}" for n in range(1, 5)]

DESKTOPS = [Desktop(nr, naam, nr == 0) for nr, naam in enumerate(NAMEN["desktops"])]
VENSTERS = [
    WindowInfo(10, "chrome", f"{NAMEN['chrome']} - Google Chrome", 1),
    WindowInfo(20, "EXCEL", f"{NAMEN['excel']} - Excel", 2),
    WindowInfo(30, "WINWORD", f"{NAMEN['word']} - Word", 3),
    WindowInfo(40, "Code", f"{NAMEN['code']} - Visual Studio Code", 4),
    WindowInfo(50, "notepad++", f"{NAMEN['notepad']} - Notepad++", 5),
]
GEHEUGEN = MemoryReport(
    per_desktop=dict(zip(GUIDS, (int(3.4 * GB), int(0.9 * GB), int(1.6 * GB), int(0.5 * GB)))),
    per_pid={10: int(1.8 * GB), 20: int(0.6 * GB), 30: int(0.5 * GB), 40: int(0.4 * GB), 50: GB // 10},
    windows_per_pid={10: 1, 20: 1, 30: 1, 40: 1, 50: 1},
)


def hoofdvenster(map_: Path) -> QWidget:
    venster = gui.DesktopWindow(config_path=map_ / "config.json")
    venster.layout_list.clear()
    venster.layout_list.addItems(list(NAMEN["opstelling"]))
    venster._sync_layout_chips()
    # Het geheugen eerst: zo wordt de lijst maar één keer getekend.
    venster._memory_guids = GUIDS
    venster._memory = GEHEUGEN
    venster._apply_snapshot((DESKTOPS, VENSTERS))
    # Buiten beeld is er geen systeemvak, dus staat die knop anders uit.
    venster.tray_button.setEnabled(True)
    venster.resize(1100, 760)
    return venster


def parkeren() -> QWidget:
    def kandidaat(venster: WindowInfo, reopen: str) -> ParkCandidate:
        bewaard = ParkedWindow(
            title=venster.title,
            exe_path=rf"C:\Programma\{venster.process_name}.exe",
            process_name=f"{venster.process_name}.exe",
            reopen=Reopen(
                command=("open", reopen) if reopen else (),
                label=reopen or venster.title,
                reason="" if reopen else t("reopen.browser"),
            ),
        )
        return ParkCandidate(venster.hwnd, bewaard, pid=venster.pid)

    heropent = ("", *(NAMEN[sleutel] for sleutel in ("excel", "word", "code", "notepad")))
    dialoog = gui.ParkDialog(
        NAMEN["desktops"][0],
        [kandidaat(venster, naam) for venster, naam in zip(VENSTERS, heropent)],
        memory=GEHEUGEN,
    )
    dialoog.note_edit.setText(NAMEN["zin"])
    dialoog.resize(760, 440)
    return dialoog


def geheugenvraag() -> QWidget:
    vraag = gui.MemoryQuestion(
        Survey(
            moment=NU,
            used=28 * GB,
            limit=32 * GB,
            candidates=[
                Candidate("desktop", NAMEN["desktops"][2], int(1.6 * GB), NU - timedelta(hours=5), guid=GUIDS[2]),
                Candidate(
                    "app", "Outlook", int(1.2 * GB), NU - timedelta(hours=3),
                    exe="olk.exe", hwnds=(11,), owners=(5,),
                ),
            ],
        )
    )
    vraag.adjustSize()
    return vraag


def main() -> int:
    if len(sys.argv) == 1:
        return max(subprocess.call([sys.executable, __file__, taal]) for taal in TALEN)
    doel = BEELDEN / TAAL
    doel.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tijdelijk:
        os.environ["APPDATA"] = tijdelijk
        # Niets meten op deze computer.
        gui.DesktopWindow._start_memory_measure = lambda self: None
        gui.DesktopWindow._start_activity_tracking = lambda self: None
        gui.version_label = lambda: APP_VERSION
        app = QApplication([])
        app.setFont(QFont("Segoe UI", 9))
        gui.apply_light_palette(app)
        beelden = {
            "main-window": hoofdvenster(Path(tijdelijk)),
            "park": parkeren(),
            "memory-question": geheugenvraag(),
        }
        for naam, venster in beelden.items():
            venster.show()
            app.processEvents()
            pad = doel / f"{naam}.png"
            if not venster.grab().save(str(pad)):
                print(f"niet bewaard: {pad}")
                return 1
            print(pad.relative_to(ROOT))
        beelden["main-window"]._teardown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
