"""Losse app-run voor test_gui_shutdown: sluit af terwijl een actie nog loopt.

Draait als eigen proces, zodat een crash (0xC0000409) zichtbaar wordt als
exitcode in plaats van de hele testrun mee te nemen.

Gebruik: python afsluit_scenario.py <powershell|python> <repo-map> <appdata>
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

soort, repo, appdata = sys.argv[1], sys.argv[2], sys.argv[3]
os.environ["APPDATA"] = appdata
os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, repo)

from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import virtual_desktops_gui as gui  # noqa: E402
from virtual_desktops import DesktopManager, PersistentPowerShellRunner  # noqa: E402

nep = Path(appdata) / "VdmNepModule.psm1"
nep.write_text("function Get-Niets {}\n", encoding="utf-8")
app = QApplication([])
runner = PersistentPowerShellRunner(module=str(nep), timeout=60)
manager = DesktopManager(runner)
window = gui.DesktopWindow(config_path=Path(appdata) / "config.json", manager=manager)
app.aboutToQuit.connect(window._teardown)

if soort == "powershell":
    # Een PowerShell-aanroep die veel langer duurt dan het afsluiten mag duren.
    werk = lambda: runner.run("Start-Sleep -Seconds 60")  # noqa: E731
else:
    # Python-werk dat PowerShell stoppen niet onderbreekt: het afsluiten moet
    # erop wachten in plaats van de thread te vernietigen.
    # Langer dan de oude vaste wachttijd (2 s) na het afsluiten op 1,5 s.
    werk = lambda: time.sleep(6)  # noqa: E731

window._run_task(werk, lambda _result: None)
gestart: list[float] = []


def afsluiten() -> None:
    gestart.append(time.monotonic())
    window._quit_from_tray()


QTimer.singleShot(1500, afsluiten)
app.exec()
print(f"AFSLUITEN_DUURDE {time.monotonic() - gestart[0]:.2f}", flush=True)
