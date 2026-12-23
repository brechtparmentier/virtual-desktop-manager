"""Aflezen wie er nu bezig is: welke virtuele desktop, en hoe lang het stil is.

Bewust zonder PowerShell en zonder COM. Windows houdt de actieve desktop in het
register bij en de laatste invoer in een tellertje van user32. Beide zijn
goedkoop genoeg om elke minuut te bevragen zonder dat je er iets van merkt, en
dat is precies wat tijdregistratie nodig heeft: de switcher-poll in de GUI stopt
zodra de balk verborgen is. Die poll leest dezelfde registerwaarden.
"""

from __future__ import annotations

import ctypes
import uuid
import winreg
from ctypes import wintypes

VIRTUAL_DESKTOPS_KEY = (
    r"SOFTWARE\Microsoft\Windows\CurrentVersion\Explorer\VirtualDesktops"
)
DESKTOPS_KEY = VIRTUAL_DESKTOPS_KEY + r"\Desktops"
GUID_BYTES = 16
TICK_WRAP = 1 << 32

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32


class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]


def format_guid(raw: bytes) -> str | None:
    """De 16 ruwe registerbytes als {51EBD6E6-DE64-471E-B7FC-E80E1E634A75}."""
    if len(raw) != GUID_BYTES:
        return None
    return "{" + str(uuid.UUID(bytes_le=raw)).upper() + "}"


def split_guids(raw: bytes) -> list[str]:
    """VirtualDesktopIDs is één blok van aan elkaar geplakte GUID's, op volgorde."""
    guids = []
    for start in range(0, len(raw) - GUID_BYTES + 1, GUID_BYTES):
        guid = format_guid(raw[start : start + GUID_BYTES])
        if guid is not None:
            guids.append(guid)
    return guids


def tick_gap(now: int, then: int) -> int:
    """Verschil tussen twee 32-bits tellers, bestand tegen de overloop.

    GetTickCount loopt na ~49,7 dagen uptime over naar nul. Zonder het masker
    levert dat één absurde stiltemeting per twee maanden op.
    """
    return (now - then) % TICK_WRAP


def _read_value(key_path: str, name: str) -> object | None:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path) as key:
            value, _kind = winreg.QueryValueEx(key, name)
    except OSError:
        return None
    return value


def current_desktop_guid() -> str | None:
    """De desktop die nu vooraan staat, of None als het register zwijgt."""
    raw = _read_value(VIRTUAL_DESKTOPS_KEY, "CurrentVirtualDesktop")
    return format_guid(raw) if isinstance(raw, bytes) else None


def desktop_order() -> list[str]:
    """De levende desktops op volgorde. Los van de Desktops-sleutel, die oude bewaart."""
    raw = _read_value(VIRTUAL_DESKTOPS_KEY, "VirtualDesktopIDs")
    return split_guids(raw) if isinstance(raw, bytes) else []


def desktop_names() -> dict[str, str]:
    """GUID -> naam. Windows bewaart hier ook al verwijderde desktops."""
    names: dict[str, str] = {}
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, DESKTOPS_KEY) as key:
            index = 0
            while True:
                try:
                    child = winreg.EnumKey(key, index)
                except OSError:
                    break
                index += 1
                value = _read_value(rf"{DESKTOPS_KEY}\{child}", "Name")
                if isinstance(value, str) and value.strip():
                    names[child.upper()] = value
    except OSError:
        return names
    return names


def idle_seconds() -> float:
    """Seconden sinds de laatste toetsaanslag of muisbeweging.

    Loopt tijdens het vergrendelscherm vanzelf op, want daar komt geen invoer
    binnen. Aparte sessiemeldingen zijn dus niet nodig.
    """
    info = LASTINPUTINFO()
    info.cbSize = ctypes.sizeof(info)
    if not user32.GetLastInputInfo(ctypes.byref(info)):
        return 0.0
    return tick_gap(kernel32.GetTickCount(), info.dwTime) / 1000.0


def awake_seconds() -> float:
    """Seconden sinds opstarten, zonder de tijd in slaapstand.

    Naast de wandklok in elke meting: loopt de wandklok door terwijl dit
    stilstaat, dan sliep de machine. Dat is iets anders dan een gecrashte
    tracker, en het telt anders mee.
    """
    value = ctypes.c_ulonglong()
    if not kernel32.QueryUnbiasedInterruptTime(ctypes.byref(value)):
        return 0.0
    return value.value / 10_000_000.0


# ------------------------------------------------------------ voorgrondvenster

TITLE_LIMIT = 80


def shorten_title(title: str, limit: int = TITLE_LIMIT) -> str:
    """Eén regel, hooguit `limit` tekens. Lange titels krijgen een … achteraan."""
    text = " ".join(str(title).split())
    if len(text) <= limit:
        return text
    return text[: max(limit - 1, 0)].rstrip() + "…"


def exe_name(path: str) -> str:
    """'C:\\...\\chrome.exe' -> 'chrome.exe', in kleine letters."""
    return path.replace("/", "\\").rsplit("\\", 1)[-1].lower()


def foreground_window() -> tuple[str, str]:
    """(programma, ingekorte titel) van het venster vooraan; leeg als er geen is.

    Dezelfde goedkope user32-aanroepen als de rest van deze module: geen
    UI Automation, geen PowerShell.
    """
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return "", ""
    pid = wintypes.DWORD(0)
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    length = user32.GetWindowTextLengthW(hwnd)
    buffer = ctypes.create_unicode_buffer(max(length, 0) + 1)
    user32.GetWindowTextW(hwnd, buffer, len(buffer))
    import process_info

    path = process_info.exe_path(int(pid.value)) if pid.value else ""
    return exe_name(path) if path else "", shorten_title(buffer.value)


# ------------------------------------------------------------ geheugendruk


class MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [
        ("dwLength", wintypes.DWORD),
        ("dwMemoryLoad", wintypes.DWORD),
        ("ullTotalPhys", ctypes.c_ulonglong),
        ("ullAvailPhys", ctypes.c_ulonglong),
        ("ullTotalPageFile", ctypes.c_ulonglong),
        ("ullAvailPageFile", ctypes.c_ulonglong),
        ("ullTotalVirtual", ctypes.c_ulonglong),
        ("ullAvailVirtual", ctypes.c_ulonglong),
        ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
    ]


def commit_bytes() -> tuple[int, int] | None:
    """(commit in gebruik, commitlimiet) in bytes, of None als Windows zwijgt.

    In GlobalMemoryStatusEx heet de commitlimiet ullTotalPageFile (RAM plus
    wisselbestand) en de nog vrije commit ullAvailPageFile. Dezelfde cijfers
    als "Toegewezen" in Taakbeheer.
    """
    status = MEMORYSTATUSEX()
    status.dwLength = ctypes.sizeof(status)
    if not kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
        return None
    limit = int(status.ullTotalPageFile)
    if limit <= 0:
        return None
    return limit - int(status.ullAvailPageFile), limit


def commit_percent(used: int, limit: int) -> float:
    return round(100.0 * used / limit, 1) if limit > 0 else 0.0
