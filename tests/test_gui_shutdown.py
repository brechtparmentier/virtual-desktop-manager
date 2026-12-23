"""Afsluiten terwijl een achtergrondtaak nog loopt, mag de app niet laten crashen.

Een QThread die nog draait als Qt het venster afbreekt, beëindigt het proces
met 0xC0000409, zonder spoor in app.log. Elk scenario draait daarom in een
eigen proces: de exitcode vertelt of het misging.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

pytest.importorskip("PySide6")

REPO = Path(__file__).resolve().parent.parent
SCENARIO = Path(__file__).resolve().parent / "afsluit_scenario.py"


def _afsluiten(soort: str, appdata: Path) -> tuple[int, float | None, str]:
    result = subprocess.run(
        [sys.executable, str(SCENARIO), soort, str(REPO), str(appdata)],
        capture_output=True,
        text=True,
        timeout=120,
    )
    match = re.search(r"AFSLUITEN_DUURDE ([0-9.]+)", result.stdout)
    duur = float(match.group(1)) if match else None
    return result.returncode, duur, (result.stdout + result.stderr)[-2000:]


@pytest.mark.skipif(
    not any(shutil.which(exe) for exe in ("powershell.exe", "pwsh.exe")),
    reason="geen PowerShell op deze machine",
)
def test_quitting_during_a_powershell_call_is_quick_and_clean(tmp_path: Path) -> None:
    code, duur, uitvoer = _afsluiten("powershell", tmp_path)
    assert code == 0, f"exitcode {code:#x}\n{uitvoer}"
    # PowerShell wordt eerst gestopt; het afsluiten wacht dus niet op de
    # aanroep van 60 s, en ook niet op een vaste wachttijd per worker.
    assert duur is not None and duur < 2.0, uitvoer


def test_quitting_during_python_work_waits_instead_of_crashing(tmp_path: Path) -> None:
    code, duur, uitvoer = _afsluiten("python", tmp_path)
    assert code == 0, f"exitcode {code:#x}\n{uitvoer}"
    assert duur is not None, uitvoer
