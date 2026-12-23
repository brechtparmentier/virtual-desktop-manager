"""Een desktop parkeren en terughalen: het werk achter de knoppen.

De GUI roept dit aan vanuit een achtergrondthread. Volgorde bij parkeren:
eerst het JSON-bestand wegschrijven, pas dan sluiten. Loopt er iets mis bij
het sluiten, dan is de geheugensteun al bewaard.

Sluiten gaat met WM_CLOSE, precies wat het kruisje doet. Een app die vraagt om
op te slaan, krijgt die vraag gewoon; we wachten even en melden wat open bleef.
Windows kan het nummer van een verdwenen venster hergebruiken. Daarom gaat er
alleen een sluitverzoek naar een venster dat nog van hetzelfde proces is.
Een proces doden doen we nooit.
"""

from __future__ import annotations

import ctypes
import os
import subprocess
import time
from collections.abc import Callable, Mapping, Sequence
from ctypes import wintypes
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path

import process_info
from parking_store import ParkedDesktop, ParkedWindow, save_parked, update_parked
from reopen_rules import (
    EditorWindow,
    decide_reopen,
    program_key,
    read_editor_windows,
    read_typora_recent,
)

WM_CLOSE = 0x0010
SW_RESTORE = 9
CLOSE_WAIT_SECONDS = 6.0
CLOSE_POLL_SECONDS = 0.25
DETACHED_PROCESS = 0x00000008
CREATE_NEW_PROCESS_GROUP = 0x00000200

_user32 = ctypes.WinDLL("user32", use_last_error=True)
_user32.PostMessageW.argtypes = (
    wintypes.HWND,
    wintypes.UINT,
    wintypes.WPARAM,
    wintypes.LPARAM,
)
_user32.PostMessageW.restype = wintypes.BOOL
_user32.GetWindowThreadProcessId.argtypes = (
    wintypes.HWND,
    ctypes.POINTER(wintypes.DWORD),
)
_user32.GetWindowThreadProcessId.restype = wintypes.DWORD
_user32.IsIconic.argtypes = (wintypes.HWND,)
_user32.IsIconic.restype = wintypes.BOOL
_user32.ShowWindowAsync.argtypes = (wintypes.HWND, ctypes.c_int)
_user32.ShowWindowAsync.restype = wintypes.BOOL
_user32.SetForegroundWindow.argtypes = (wintypes.HWND,)
_user32.SetForegroundWindow.restype = wintypes.BOOL


@dataclass(frozen=True)
class ParkCandidate:
    hwnd: int
    window: ParkedWindow
    pid: int = 0


@dataclass(frozen=True)
class ParkResult:
    parked: ParkedDesktop
    still_open: tuple[str, ...]


@dataclass(frozen=True)
class RestoreResult:
    parked: ParkedDesktop
    opened: tuple[str, ...]
    failed: tuple[str, ...]


def window_pid(hwnd: int) -> int:
    pid = wintypes.DWORD()
    _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return int(pid.value)


def editor_storage_paths(env: dict[str, str] | None = None) -> dict[str, Path]:
    """Waar VS Code en Cursor hun open vensters bijhouden."""
    appdata = Path((env or os.environ).get("APPDATA", str(Path.home())))
    return {
        "code": appdata / "Code" / "User" / "globalStorage" / "storage.json",
        "code - insiders": appdata
        / "Code - Insiders"
        / "User"
        / "globalStorage"
        / "storage.json",
        "cursor": appdata / "Cursor" / "User" / "globalStorage" / "storage.json",
    }


def recent_document_readers(
    env: dict[str, str] | None = None,
) -> dict[str, Callable[[], list[str]]]:
    """Programma's die alleen de bestandsnaam in de titel tonen, maar wel een
    lijst van recente bestanden bijhouden."""
    appdata = Path((env or os.environ).get("APPDATA", str(Path.home())))
    return {"typora": lambda: read_typora_recent(appdata / "Typora" / "history.data")}


def _recent_for(key: str, cache: dict[str, list[str]] | None) -> list[str]:
    reader = recent_document_readers().get(key)
    if reader is None:
        return []
    if cache is None:
        return reader()
    if key not in cache:
        cache[key] = reader()
    return cache[key]


def describe_window(
    hwnd: int,
    title: str,
    *,
    editor_cache: dict[str, list[EditorWindow]],
    recent_cache: dict[str, list[str]] | None = None,
    exists: Callable[[str], bool] = os.path.exists,
) -> ParkCandidate:
    pid = window_pid(hwnd)
    exe = process_info.exe_path(pid)
    name = Path(exe).name if exe else ""
    # Alleen om de heropenactie te bepalen, nooit bewaren: er kunnen
    # wachtwoorden en toegangscodes in staan.
    command = process_info.command_line(pid)
    key = program_key(exe, name)
    storage = editor_storage_paths().get(key)
    if storage is not None and key not in editor_cache:
        editor_cache[key] = read_editor_windows(storage)
    reopen = decide_reopen(
        exe_path=exe,
        process_name=name,
        title=title,
        command_line=command,
        editor_candidates=editor_cache.get(key, []),
        recent_documents=_recent_for(key, recent_cache),
        exists=exists,
    )
    return ParkCandidate(
        pid=pid,
        hwnd=hwnd,
        window=ParkedWindow(
            title=title,
            exe_path=exe,
            process_name=name,
            reopen=reopen,
        ),
    )


def collect_desktop(guid: str) -> list[ParkCandidate]:
    """De vensters op één desktop, met wat nodig is om ze terug te openen."""
    from window_preview import list_open_windows

    wanted = guid.upper()
    cache: dict[str, list[EditorWindow]] = {}
    recent: dict[str, list[str]] = {}
    return [
        describe_window(
            window.hwnd, window.title, editor_cache=cache, recent_cache=recent
        )
        for window in list_open_windows(exclude_pid=os.getpid())
        if window.desktop_guid.upper() == wanted
    ]


def close_windows(
    windows: Mapping[int, int],
    *,
    wait_seconds: float = CLOSE_WAIT_SECONDS,
    post: Callable[[int], object] | None = None,
    owner: Callable[[int], int] = window_pid,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> list[int]:
    """Vraag elk venster netjes te sluiten; geeft terug wat nog open staat.

    `windows` is hwnd -> het proces waar het venster bij hoorde toen de gebruiker
    het te zien kreeg. Hoort het nummer nu bij een ander proces, dan is het
    bedoelde venster al weg en laten we het nieuwe met rust.
    """
    post = post or (lambda hwnd: _user32.PostMessageW(hwnd, WM_CLOSE, 0, 0))

    def alive(hwnd: int) -> bool:
        expected = windows[hwnd]
        return expected > 0 and owner(hwnd) == expected

    asked = []
    for hwnd in windows:
        if alive(hwnd):
            post(hwnd)
            asked.append(hwnd)
    deadline = clock() + wait_seconds
    remaining = [hwnd for hwnd in asked if alive(hwnd)]
    while remaining and clock() < deadline:
        sleep(CLOSE_POLL_SECONDS)
        remaining = [hwnd for hwnd in remaining if alive(hwnd)]
    return remaining


def show_window(
    windows: Mapping[int, int],
    *,
    owner: Callable[[int], int] = window_pid,
    minimized: Callable[[int], object] = _user32.IsIconic,
    restore: Callable[[int], object] | None = None,
    foreground: Callable[[int], object] = _user32.SetForegroundWindow,
) -> bool:
    """Haal het bovenste venster dat nog bestaat naar voren. Sluit niets.

    `windows` is hwnd -> proces, bovenste venster eerst, zoals bij
    close_windows. Staat het venster op een andere desktop, dan schakelt Windows
    zelf over. Roep dit rechtstreeks vanuit een klik aan: alleen het proces dat
    de klik kreeg, mag van Windows een ander venster naar voren halen.
    """
    # Async: een vastgelopen programma mag deze app niet laten wachten.
    restore = restore or (lambda hwnd: _user32.ShowWindowAsync(hwnd, SW_RESTORE))
    for hwnd, expected in windows.items():
        if expected <= 0 or owner(hwnd) != expected:
            continue
        # Alleen dan: herstellen zou een gemaximaliseerd venster verkleinen.
        if minimized(hwnd):
            restore(hwnd)
        return bool(foreground(hwnd))
    return False


def park(
    candidates: Sequence[ParkCandidate],
    *,
    desktop_name: str,
    desktop_guid: str,
    note: str,
    moment: datetime | None = None,
    base: Path | None = None,
    closer: Callable[[Mapping[int, int]], list[int]] = close_windows,
) -> ParkResult:
    """Bewaar eerst, sluit daarna, en noteer per venster of het dicht ging."""
    parked = ParkedDesktop(
        desktop_name=desktop_name,
        note=note.strip(),
        parked_at=moment or datetime.now().astimezone(),
        windows=tuple(candidate.window for candidate in candidates),
        desktop_guid=desktop_guid,
    )
    path = save_parked(parked, base)
    parked = replace(parked, path=path)
    still_open = set(closer({candidate.hwnd: candidate.pid for candidate in candidates}))
    parked = replace(
        parked,
        windows=tuple(
            replace(candidate.window, closed=candidate.hwnd not in still_open)
            for candidate in candidates
        ),
    )
    update_parked(parked)
    return ParkResult(
        parked=parked,
        still_open=tuple(
            candidate.window.title
            for candidate in candidates
            if candidate.hwnd in still_open
        ),
    )


def launch(command: Sequence[str]) -> None:
    """Start los van deze app, zodat afsluiten hier niets meeneemt."""
    subprocess.Popen(  # noqa: S603 — opdracht komt uit ons eigen parkeerbestand
        list(command),
        creationflags=DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP,
        close_fds=True,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def reopen_all(
    parked: ParkedDesktop, starter: Callable[[Sequence[str]], None] = launch
) -> tuple[list[str], list[str]]:
    """Open wat heropenbaar is. Geeft (geopend, mislukt) als leesbare regels."""
    opened: list[str] = []
    failed: list[str] = []
    for window in parked.reopenable:
        label = window.reopen.label or window.title
        try:
            starter(window.reopen.command)
        except OSError as error:
            failed.append(f"{label} ({error.strerror or error})")
        else:
            opened.append(label)
    return opened, failed
