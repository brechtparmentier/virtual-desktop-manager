"""Geparkeerde desktops bewaren en terug inlezen.

Parkeren betekent: de vensters van een desktop sluiten zonder de draad kwijt te
raken. Per parkeerbeurt komt er één JSON-bestand in
%APPDATA%\\VirtualDesktopManager\\geparkeerd. Dat bestand is de geheugensteun,
dus er wordt nooit iets gewist: terughalen zet er alleen een tijdstempel bij.

Lezen is vergevingsgezind. Een kapot of half bestand laat de rest van de lijst
staan, en ontbrekende velden krijgen een lege waarde in plaats van een fout.

De opdrachtregel van een programma komt hier bewust niet in: daar kunnen
wachtwoorden en toegangscodes in staan. Oude bestanden met het veld
"opdrachtregel" blijven leesbaar; dat veld wordt genegeerd, en verdwijnt als
het bestand bij het terughalen opnieuw geschreven wordt.
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from datetime import datetime
from pathlib import Path

from activity_store import CONFIG_DIR_NAME

PARKED_DIR_NAME = "geparkeerd"
FORMAT_VERSION = 1
# Tekens die Windows in een bestandsnaam weigert, plus stuurtekens.
_UNSAFE = re.compile(r'[<>:"/\\|?*\x00-\x1f]+')
_MAX_NAME = 60


@dataclass(frozen=True)
class Reopen:
    """Hoe een venster terug te openen is. Leeg `command` betekent: zelf openen."""

    command: tuple[str, ...] = ()
    label: str = ""
    reason: str = ""

    @property
    def possible(self) -> bool:
        return bool(self.command)


@dataclass(frozen=True)
class ParkedWindow:
    title: str
    exe_path: str
    process_name: str
    reopen: Reopen = field(default_factory=Reopen)
    closed: bool | None = None


@dataclass(frozen=True)
class ParkedDesktop:
    desktop_name: str
    note: str
    parked_at: datetime
    windows: tuple[ParkedWindow, ...] = ()
    desktop_guid: str = ""
    restored_at: tuple[datetime, ...] = ()
    path: Path | None = None

    @property
    def reopenable(self) -> list[ParkedWindow]:
        return [window for window in self.windows if window.reopen.possible]

    @property
    def manual(self) -> list[ParkedWindow]:
        return [window for window in self.windows if not window.reopen.possible]


def parked_dir(env: Mapping[str, str] | None = None) -> Path:
    env_map = os.environ if env is None else env
    appdata = env_map.get("APPDATA")
    root = Path(appdata) if appdata else Path.home()
    return root / CONFIG_DIR_NAME / PARKED_DIR_NAME


def safe_file_part(name: str) -> str:
    """Een desktopnaam die als stuk van een bestandsnaam kan dienen."""
    cleaned = _UNSAFE.sub("_", name).strip(" ._")
    return cleaned[:_MAX_NAME].rstrip(" ._") or "desktop"


def file_name(desktop_name: str, moment: datetime) -> str:
    return f"{safe_file_part(desktop_name)}-{moment:%Y-%m-%d_%H%M%S}.json"


def _reopen_to_dict(reopen: Reopen) -> dict:
    return {
        "opdracht": list(reopen.command),
        "label": reopen.label,
        "reden": reopen.reason,
    }


def _reopen_from_dict(data: object) -> Reopen:
    if not isinstance(data, dict):
        return Reopen()
    command = data.get("opdracht")
    if not isinstance(command, list) or not all(isinstance(p, str) for p in command):
        command = []
    return Reopen(
        command=tuple(command),
        label=str(data.get("label") or ""),
        reason=str(data.get("reden") or ""),
    )


def to_dict(parked: ParkedDesktop) -> dict:
    return {
        "versie": FORMAT_VERSION,
        "desktop": parked.desktop_name,
        "desktop_guid": parked.desktop_guid,
        "zin": parked.note,
        "geparkeerd_op": parked.parked_at.isoformat(timespec="seconds"),
        "teruggehaald_op": [
            moment.isoformat(timespec="seconds") for moment in parked.restored_at
        ],
        "vensters": [
            {
                "titel": window.title,
                "exe": window.exe_path,
                "proces": window.process_name,
                "heropenen": _reopen_to_dict(window.reopen),
                "gesloten": window.closed,
            }
            for window in parked.windows
        ],
    }


def _moment(value: object) -> datetime | None:
    try:
        return datetime.fromisoformat(str(value))
    except (TypeError, ValueError):
        return None


def from_dict(data: object, path: Path | None = None) -> ParkedDesktop | None:
    """Lees één parkeerbeurt. None als het geen bruikbare parkeerbeurt is."""
    if not isinstance(data, dict):
        return None
    parked_at = _moment(data.get("geparkeerd_op"))
    if parked_at is None:
        return None
    windows = []
    raw_windows = data.get("vensters")
    for item in raw_windows if isinstance(raw_windows, list) else []:
        if not isinstance(item, dict):
            continue
        closed = item.get("gesloten")
        windows.append(
            ParkedWindow(
                title=str(item.get("titel") or ""),
                exe_path=str(item.get("exe") or ""),
                process_name=str(item.get("proces") or ""),
                reopen=_reopen_from_dict(item.get("heropenen")),
                closed=closed if isinstance(closed, bool) else None,
            )
        )
    raw_restored = data.get("teruggehaald_op")
    restored = [
        moment
        for moment in (
            _moment(value)
            for value in (raw_restored if isinstance(raw_restored, list) else [])
        )
        if moment is not None
    ]
    return ParkedDesktop(
        desktop_name=str(data.get("desktop") or ""),
        note=str(data.get("zin") or ""),
        parked_at=parked_at,
        windows=tuple(windows),
        desktop_guid=str(data.get("desktop_guid") or ""),
        restored_at=tuple(restored),
        path=path,
    )


def _write_atomic(target: Path, data: dict) -> None:
    """Eerst naar een tijdelijk bestand, dan erover: nooit een half bestand."""
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_suffix(target.suffix + ".tmp")
    temp.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    os.replace(temp, target)


def save_parked(parked: ParkedDesktop, base: Path | None = None) -> Path:
    """Schrijf een nieuwe parkeerbeurt weg; een bestaand bestand blijft staan."""
    root = parked_dir() if base is None else base
    target = root / file_name(parked.desktop_name, parked.parked_at)
    counter = 2
    while target.exists():
        stem = file_name(parked.desktop_name, parked.parked_at)[: -len(".json")]
        target = root / f"{stem}-{counter}.json"
        counter += 1
    _write_atomic(target, to_dict(parked))
    return target


def update_parked(parked: ParkedDesktop) -> Path:
    """Schrijf een gewijzigde parkeerbeurt terug naar zijn eigen bestand."""
    if parked.path is None:
        raise ValueError("Deze parkeerbeurt heeft nog geen bestand.")
    _write_atomic(parked.path, to_dict(parked))
    return parked.path


def load_parked(path: Path) -> ParkedDesktop | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return from_dict(data, path)


def list_parked(base: Path | None = None) -> list[ParkedDesktop]:
    """Alle parkeerbeurten, de jongste eerst. Kapotte bestanden vallen weg."""
    root = parked_dir() if base is None else base
    try:
        paths = list(root.glob("*.json"))
    except OSError:
        return []
    found = [parked for parked in map(load_parked, paths) if parked is not None]
    return sorted(found, key=lambda parked: parked.parked_at.timestamp(), reverse=True)


def mark_restored(parked: ParkedDesktop, moment: datetime) -> ParkedDesktop:
    """Noteer dat de parkeerbeurt teruggehaald is. Het bestand blijft bestaan."""
    updated = replace(parked, restored_at=(*parked.restored_at, moment))
    update_parked(updated)
    return updated
