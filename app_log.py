"""Regels uit het logvenster ook naar schijf, zodat een fout navolgbaar blijft.

Het venster houdt zijn tekst alleen in het geheugen. Bij een geïnstalleerde,
console-loze app is er dan niets meer te bekijken zodra je afsluit.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from datetime import datetime
from pathlib import Path

CONFIG_DIR_NAME = "VirtualDesktopManager"
APP_LOG_NAME = "app.log"
APP_LOG_MAX_BYTES = 512 * 1024


def app_log_path(env: Mapping[str, str] | None = None) -> Path:
    env_map = os.environ if env is None else env
    appdata = env_map.get("APPDATA")
    root = Path(appdata) if appdata else Path.home()
    return root / CONFIG_DIR_NAME / APP_LOG_NAME


def append_line(
    line: str,
    *,
    path: Path | None = None,
    max_bytes: int = APP_LOG_MAX_BYTES,
    stamp: str | None = None,
) -> Path | None:
    """Voeg een regel toe. Geeft None terug als schrijven niet lukt.

    Logging mag de GUI nooit onderuithalen, dus elke fout wordt ingeslikt.
    """
    target = app_log_path() if path is None else path
    moment = datetime.now().strftime("%Y-%m-%d %H:%M:%S") if stamp is None else stamp
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists() and target.stat().st_size > max_bytes:
            try:
                target.unlink()
            except OSError:
                pass
        with target.open("a", encoding="utf-8", errors="replace") as handle:
            for part in line.splitlines() or [""]:
                handle.write(f"{moment}  {part}\n")
    except OSError:
        return None
    return target
