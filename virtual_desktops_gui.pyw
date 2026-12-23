r"""Windowed entry point: start de GUI zonder console.

Dubbelklikken op dit bestand (of een snelkoppeling ernaar) laat Windows
pythonw.exe gebruiken. Er wordt geen console geopend en er is geen respawn
nodig, dus ook geen kort zwart venster. Loopt het mis, dan staat de traceback
in %APPDATA%\VirtualDesktopManager\launch-error.log.
"""

from __future__ import annotations

import os
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))


def _emergency_log(text: str) -> None:
    """Laatste vangnet, zonder projectimports.

    gui_launch schrijft normaal het foutlog, maar als dat bestand zelf niet
    importeerbaar is valt de dubbelklik anders volledig stil.
    """
    try:
        root = Path(os.environ.get("APPDATA") or Path.home())
        target = root / "VirtualDesktopManager" / "launch-error.log"
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("a", encoding="utf-8", errors="replace") as handle:
            print("=== start mislukt voordat gui_launch geladen was ===", file=handle)
            print(text, file=handle)
    except OSError:
        pass


try:
    from gui_launch import maybe_detach_and_exit, run_with_crash_log
except BaseException:
    _emergency_log(traceback.format_exc())
    raise


def _run() -> int:
    # Binnen de helper, zodat een falende import ook in het log belandt.
    from virtual_desktops_gui import main

    return main()


if maybe_detach_and_exit():
    raise SystemExit(0)

raise SystemExit(run_with_crash_log(_run))
