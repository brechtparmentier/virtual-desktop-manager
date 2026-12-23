"""Beeldschermen opsommen en een venster naar een ander scherm verplaatsen.

Voor "Alles verzamelen": elk venster komt op het gekozen scherm. Een venster
wordt hier alleen verplaatst, nooit gesloten.

SetWindowPlacement en niet SetWindowPos: die eerste houdt de toestand van het
venster vast. Een gemaximaliseerd venster blijft gemaximaliseerd (Windows
maximaliseert op het scherm van de normale positie), een geminimaliseerd
venster blijft geminimaliseerd en gaat open op het nieuwe scherm.
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
from dataclasses import dataclass

from texts import t

MONITOR_DEFAULTTONEAREST = 2
MONITORINFOF_PRIMARY = 1
SW_SHOWNORMAL = 1
SW_SHOWMINIMIZED = 2
SW_SHOWMAXIMIZED = 3
SW_SHOWNOACTIVATE = 4
SW_SHOWMINNOACTIVE = 7
SW_RESTORE = 9
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010

Rect = tuple[int, int, int, int]

# Uitkomst van move_to_monitor. Al het andere is de reden waarom het niet lukte.
MOVED = "verplaatst"
ALREADY = "al op dit scherm"
ADMIN_REASON = t("screen.reason.admin")

# Eigen WinDLL: argtypes op ctypes.windll zouden ook in de andere modules gelden.
user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
TOKEN_QUERY = 0x0008
TOKEN_ELEVATION = 20
ERROR_ACCESS_DENIED = 5


class RECT(ctypes.Structure):
    _fields_ = [
        ("left", ctypes.c_long),
        ("top", ctypes.c_long),
        ("right", ctypes.c_long),
        ("bottom", ctypes.c_long),
    ]


class POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


class MONITORINFOEXW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", RECT),
        ("rcWork", RECT),
        ("dwFlags", wintypes.DWORD),
        ("szDevice", ctypes.c_wchar * 32),
    ]


class WINDOWPLACEMENT(ctypes.Structure):
    _fields_ = [
        ("length", wintypes.UINT),
        ("flags", wintypes.UINT),
        ("showCmd", wintypes.UINT),
        ("ptMinPosition", POINT),
        ("ptMaxPosition", POINT),
        ("rcNormalPosition", RECT),
    ]


HANDLE = ctypes.c_void_p
MONITORENUMPROC = ctypes.WINFUNCTYPE(
    wintypes.BOOL, HANDLE, HANDLE, ctypes.POINTER(RECT), wintypes.LPARAM
)


def _declare(function, restype, *argtypes) -> None:
    function.restype = restype
    function.argtypes = list(argtypes)


_declare(
    user32.EnumDisplayMonitors,
    wintypes.BOOL,
    HANDLE,
    HANDLE,
    MONITORENUMPROC,
    wintypes.LPARAM,
)
_declare(user32.GetMonitorInfoW, wintypes.BOOL, HANDLE, ctypes.POINTER(MONITORINFOEXW))
_declare(user32.MonitorFromWindow, HANDLE, HANDLE, wintypes.DWORD)
_declare(user32.GetWindowPlacement, wintypes.BOOL, HANDLE, ctypes.POINTER(WINDOWPLACEMENT))
_declare(user32.SetWindowPlacement, wintypes.BOOL, HANDLE, ctypes.POINTER(WINDOWPLACEMENT))
_declare(user32.IsWindow, wintypes.BOOL, HANDLE)
_declare(user32.GetWindowRect, wintypes.BOOL, HANDLE, ctypes.POINTER(RECT))
_declare(
    user32.GetWindowThreadProcessId, wintypes.DWORD, HANDLE, ctypes.POINTER(wintypes.DWORD)
)
_declare(kernel32.OpenProcess, HANDLE, wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
_declare(kernel32.GetCurrentProcess, HANDLE)
_declare(kernel32.CloseHandle, wintypes.BOOL, HANDLE)
_declare(advapi32.OpenProcessToken, wintypes.BOOL, HANDLE, wintypes.DWORD, ctypes.POINTER(HANDLE))
_declare(
    advapi32.GetTokenInformation,
    wintypes.BOOL,
    HANDLE,
    ctypes.c_int,
    ctypes.c_void_p,
    wintypes.DWORD,
    ctypes.POINTER(wintypes.DWORD),
)
_declare(user32.ShowWindow, wintypes.BOOL, HANDLE, ctypes.c_int)
_declare(
    user32.SetWindowPos,
    wintypes.BOOL,
    HANDLE,
    HANDLE,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    wintypes.UINT,
)


@dataclass(frozen=True)
class Monitor:
    device: str
    rect: Rect
    work: Rect
    primary: bool


def _rect(value: RECT) -> Rect:
    return int(value.left), int(value.top), int(value.right), int(value.bottom)


def _info(handle) -> MONITORINFOEXW | None:
    info = MONITORINFOEXW()
    info.cbSize = ctypes.sizeof(MONITORINFOEXW)
    if not user32.GetMonitorInfoW(handle, ctypes.byref(info)):
        return None
    return info


def _monitor(info: MONITORINFOEXW) -> Monitor:
    return Monitor(
        device=info.szDevice,
        rect=_rect(info.rcMonitor),
        work=_rect(info.rcWork),
        primary=bool(info.dwFlags & MONITORINFOF_PRIMARY),
    )


def sort_monitors(monitors: list[Monitor]) -> list[Monitor]:
    """Van links naar rechts, dan van boven naar onder: zo staan ze op je bureau."""
    return sorted(monitors, key=lambda item: (item.rect[0], item.rect[1]))


def list_monitors() -> list[Monitor]:
    monitors: list[Monitor] = []

    @MONITORENUMPROC
    def collect(handle, _hdc, _rect_pointer, _lparam) -> bool:
        info = _info(handle)
        if info is not None:
            monitors.append(_monitor(info))
        return True

    user32.EnumDisplayMonitors(None, None, collect, 0)
    return sort_monitors(monitors)


def monitor_of_window(hwnd: int) -> Monitor | None:
    handle = user32.MonitorFromWindow(hwnd, MONITOR_DEFAULTTONEAREST)
    info = _info(handle) if handle else None
    return _monitor(info) if info is not None else None


def describe_monitor(number: int, monitor: Monitor, *, here: bool = False) -> str:
    """'Scherm 2 · 2560 × 1440 · hoofdscherm · hier staat de app'."""
    left, top, right, bottom = monitor.rect
    parts = [
        t("screen.number", number=number),
        t("screen.size", width=right - left, height=bottom - top),
    ]
    if monitor.primary:
        parts.append(t("screen.primary"))
    if here:
        parts.append(t("screen.here"))
    return " · ".join(parts)


def default_monitor_index(monitors: list[Monitor], current: Monitor | None) -> int:
    """Het scherm waar de app staat, anders het hoofdscherm, anders het eerste."""
    for index, monitor in enumerate(monitors):
        if current is not None and same_monitor(monitor, current):
            return index
    for index, monitor in enumerate(monitors):
        if monitor.primary:
            return index
    return 0


def same_monitor(first: Monitor | None, second: Monitor | None) -> bool:
    """Op naam (zoals DISPLAY2), niet op coördinaten.

    De coördinaten hangen af van de DPI-instelling van de thread die ze vraagt;
    de naam niet. Zo blijft de vergelijking juist, ook tussen threads.
    """
    if first is None or second is None:
        return False
    return first.device == second.device


def on_monitor(hwnd: int, target: Monitor) -> bool:
    return same_monitor(monitor_of_window(hwnd), target)


def window_rect(hwnd: int) -> Rect | None:
    rect = RECT()
    if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
        return None
    return _rect(rect)


def _token_elevated(process) -> bool | None:
    token = HANDLE()
    if not advapi32.OpenProcessToken(process, TOKEN_QUERY, ctypes.byref(token)):
        return None
    try:
        value = wintypes.DWORD()
        size = wintypes.DWORD()
        if not advapi32.GetTokenInformation(
            token, TOKEN_ELEVATION, ctypes.byref(value), ctypes.sizeof(value), ctypes.byref(size)
        ):
            return None
        return bool(value.value)
    finally:
        kernel32.CloseHandle(token)


def window_is_elevated(hwnd: int) -> bool | None:
    """Draait het programma achter dit venster als beheerder? None: onbekend."""
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    process = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
    if not process:
        return None
    try:
        return _token_elevated(process)
    finally:
        kernel32.CloseHandle(process)


def self_is_elevated() -> bool:
    return bool(_token_elevated(kernel32.GetCurrentProcess()))


def contains_point(rect: Rect, x: int, y: int) -> bool:
    left, top, right, bottom = rect
    return left <= x < right and top <= y < bottom


def monitor_at(monitors: list[Monitor], rect: Rect) -> Monitor | None:
    """Het scherm met het midden van `rect`, anders het scherm dat er het dichtst bij ligt."""
    if not monitors:
        return None
    cx = (rect[0] + rect[2]) // 2
    cy = (rect[1] + rect[3]) // 2
    for monitor in monitors:
        if contains_point(monitor.rect, cx, cy):
            return monitor

    def distance(monitor: Monitor) -> int:
        left, top, right, bottom = monitor.rect
        dx = max(left - cx, 0, cx - right)
        dy = max(top - cy, 0, cy - bottom)
        return dx * dx + dy * dy

    return min(monitors, key=distance)


def fit_rect(rect: Rect, source_work: Rect, target_work: Rect) -> Rect:
    """Zelfde plek ten opzichte van het werkgebied, maar op het andere scherm.

    Te groot voor het nieuwe scherm: kleiner maken tot het past. Valt het er
    deels buiten: terugschuiven tot het er helemaal op staat.
    """
    left, top, right, bottom = rect
    t_left, t_top, t_right, t_bottom = target_work
    width = max(1, min(right - left, t_right - t_left))
    height = max(1, min(bottom - top, t_bottom - t_top))
    x = t_left + (left - source_work[0])
    y = t_top + (top - source_work[1])
    x = max(t_left, min(x, t_right - width))
    y = max(t_top, min(y, t_bottom - height))
    return x, y, x + width, y + height


def workspace_offset(primary_work: Rect, primary_rect: Rect) -> tuple[int, int]:
    """rcNormalPosition telt vanaf het werkgebied van het hoofdscherm, niet vanaf (0, 0).

    Staat de taakbalk links of boven, dan schuift dat werkgebied op. Het verschil
    moet erbij om schermcoördinaten te krijgen.
    """
    return primary_work[0] - primary_rect[0], primary_work[1] - primary_rect[1]


def placement_show_command(show_cmd: int) -> int:
    """Behoud de toestand, maar zonder het venster naar voren te halen."""
    if show_cmd in (SW_SHOWMINIMIZED, SW_SHOWMINNOACTIVE):
        return SW_SHOWMINNOACTIVE
    if show_cmd == SW_SHOWMAXIMIZED:
        return SW_SHOWMAXIMIZED
    return SW_SHOWNOACTIVATE


def move_to_monitor(hwnd: int, target: Monitor, monitors: list[Monitor]) -> str:
    """Zet het venster op `target`.

    Geeft MOVED, ALREADY of de reden waarom het niet lukte. Een venster van
    een programma dat als beheerder draait, mag een gewoon programma niet
    verplaatsen: dat zeggen we dan ook zo.
    """
    if not user32.IsWindow(hwnd):
        return t("screen.reason.closed")
    if not self_is_elevated() and window_is_elevated(hwnd):
        return ADMIN_REASON
    placement = WINDOWPLACEMENT()
    placement.length = ctypes.sizeof(WINDOWPLACEMENT)
    if not user32.GetWindowPlacement(hwnd, ctypes.byref(placement)):
        return t("screen.reason.position", error=ctypes.get_last_error())

    if same_monitor(monitor_of_window(hwnd), target):
        return ALREADY

    primary = next((item for item in monitors if item.primary), None)
    dx, dy = workspace_offset(primary.work, primary.rect) if primary else (0, 0)
    normal = _rect(placement.rcNormalPosition)
    on_screen = (normal[0] + dx, normal[1] + dy, normal[2] + dx, normal[3] + dy)
    source = monitor_at(monitors, on_screen)
    maximized = placement.showCmd == SW_SHOWMAXIMIZED
    if same_monitor(source, target):
        # Normale positie staat al goed, het venster zelf niet (gemaximaliseerd
        # of vastgeklikt op een ander scherm).
        new_rect = on_screen
    else:
        new_rect = fit_rect(on_screen, source.work if source else target.work, target.work)

    placement.rcNormalPosition = RECT(
        new_rect[0] - dx, new_rect[1] - dy, new_rect[2] - dx, new_rect[3] - dy
    )
    placement.showCmd = placement_show_command(placement.showCmd)
    if not user32.SetWindowPlacement(hwnd, ctypes.byref(placement)):
        error = ctypes.get_last_error()
        if error == ERROR_ACCESS_DENIED:
            return t("screen.reason.denied")
        return t("screen.reason.refused", error=error)
    if maximized:
        _ensure_maximized_on(hwnd, target, new_rect)
    if same_monitor(monitor_of_window(hwnd), target):
        return MOVED
    return t("screen.reason.stayed")


def _ensure_maximized_on(hwnd: int, target: Monitor, rect: Rect) -> None:
    """Sommige vensters blijven gemaximaliseerd op hun oude scherm staan.

    Dan: even herstellen, verschuiven en opnieuw maximaliseren.
    """
    if same_monitor(monitor_of_window(hwnd), target):
        return
    user32.ShowWindow(hwnd, SW_RESTORE)
    user32.SetWindowPos(
        hwnd,
        None,
        rect[0],
        rect[1],
        rect[2] - rect[0],
        rect[3] - rect[1],
        SWP_NOZORDER | SWP_NOACTIVATE,
    )
    user32.ShowWindow(hwnd, SW_SHOWMAXIMIZED)
