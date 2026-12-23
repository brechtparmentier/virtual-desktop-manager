"""Hit-test voor de knop Maximaliseren / Vorig formaat."""

from __future__ import annotations

import ctypes
import sys
from collections.abc import Callable
from ctypes import wintypes

HTMAXBUTTON = 9
WM_RBUTTONDOWN = 0x0204
WM_NCHITTEST = 0x0084
WH_MOUSE_LL = 14
HC_ACTION = 0
GA_ROOT = 2
DWMWA_CAPTION_BUTTON_BOUNDS = 5

user32 = ctypes.windll.user32
dwmapi = ctypes.windll.dwmapi
LRESULT = ctypes.c_ssize_t
HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)


class POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


class RECT(ctypes.Structure):
    _fields_ = [
        ("left", ctypes.c_long),
        ("top", ctypes.c_long),
        ("right", ctypes.c_long),
        ("bottom", ctypes.c_long),
    ]


class MSLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("pt", POINT),
        ("mouseData", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


user32.CallNextHookEx.restype = LRESULT
user32.CallNextHookEx.argtypes = [
    ctypes.c_void_p,
    ctypes.c_int,
    wintypes.WPARAM,
    wintypes.LPARAM,
]
user32.SetWindowsHookExW.restype = wintypes.HHOOK
user32.WindowFromPoint.restype = wintypes.HWND
user32.GetAncestor.restype = wintypes.HWND
user32.SendMessageW.restype = LRESULT
if hasattr(user32, "PhysicalToLogicalPointForPerMonitorDPI"):
    user32.PhysicalToLogicalPointForPerMonitorDPI.restype = wintypes.BOOL
    user32.PhysicalToLogicalPointForPerMonitorDPI.argtypes = [
        wintypes.HWND,
        ctypes.POINTER(POINT),
    ]


def is_max_restore_hit(hit_code: int) -> bool:
    return int(hit_code) == HTMAXBUTTON


def is_restore_segment(rel_x: float, width: float) -> bool:
    if width <= 0:
        return False
    third = width / 3.0
    return third <= rel_x < 2 * third


def restore_segment_rect(
    left: int, top: int, right: int, bottom: int
) -> tuple[int, int, int, int]:
    width = right - left
    if width <= 0:
        return int(left), int(top), int(right), int(bottom)
    third = width / 3.0
    return int(left + third), int(top), int(left + 2 * third), int(bottom)


def scale_physical_to_logical(
    x: int, y: int, device_pixel_ratio: float
) -> tuple[int, int]:
    if device_pixel_ratio <= 0:
        return int(x), int(y)
    return round(x / device_pixel_ratio), round(y / device_pixel_ratio)


def scale_physical_rect_to_logical(
    rect: tuple[int, int, int, int], device_pixel_ratio: float
) -> tuple[int, int, int, int]:
    left, top, right, bottom = rect
    logical_left, logical_top = scale_physical_to_logical(
        left, top, device_pixel_ratio
    )
    logical_right, logical_bottom = scale_physical_to_logical(
        right, bottom, device_pixel_ratio
    )
    return logical_left, logical_top, logical_right, logical_bottom


def default_switcher_origin(
    width: int,
    height: int,
    *,
    screen: tuple[int, int, int, int],
    margin: int = 10,
) -> tuple[int, int]:
    screen_left, screen_top, screen_right, screen_bottom = screen
    x = screen_left + (screen_right - screen_left - width) // 2
    y = screen_top + margin
    return _clamp_to_screen(
        x,
        y,
        width,
        height,
        screen_left,
        screen_top,
        screen_right,
        screen_bottom,
    )


def place_popup(
    popup_width: int,
    popup_height: int,
    *,
    screen: tuple[int, int, int, int],
    anchor: tuple[int, int, int, int] | None = None,
    cursor: tuple[int, int] | None = None,
    gap: int = 4,
) -> tuple[int, int]:
    screen_left, screen_top, screen_right, screen_bottom = screen
    if anchor is not None:
        _left, top, right, bottom = anchor
        x = right - popup_width
        y = bottom + gap
        if y + popup_height > screen_bottom:
            y = top - gap - popup_height
    elif cursor is not None:
        x, y = cursor
    else:
        x, y = screen_left, screen_top
    return _clamp_to_screen(
        x,
        y,
        popup_width,
        popup_height,
        screen_left,
        screen_top,
        screen_right,
        screen_bottom,
    )


def _clamp_to_screen(
    x: int,
    y: int,
    width: int,
    height: int,
    screen_left: int,
    screen_top: int,
    screen_right: int,
    screen_bottom: int,
) -> tuple[int, int]:
    available_width = screen_right - screen_left
    available_height = screen_bottom - screen_top
    if width >= available_width:
        x = screen_left
    else:
        x = min(max(x, screen_left), screen_right - width)
    if height >= available_height:
        y = screen_top
    else:
        y = min(max(y, screen_top), screen_bottom - height)
    return int(x), int(y)


def _point_to_screen(hwnd: int, x: int, y: int) -> tuple[int, int]:
    point = POINT(x, y)
    user32.MapWindowPoints(wintypes.HWND(hwnd), None, ctypes.byref(point), 1)
    return int(point.x), int(point.y)


def restore_button_screen_rect(hwnd: int) -> tuple[int, int, int, int] | None:
    bounds = _caption_button_screen_rect(hwnd)
    if bounds is None:
        return None
    return restore_segment_rect(*bounds)


def win32_physical_to_logical(hwnd: int, x: int, y: int) -> tuple[int, int] | None:
    if sys.platform != "win32":
        return None
    converter = getattr(user32, "PhysicalToLogicalPointForPerMonitorDPI", None)
    if converter is None:
        return None
    point = POINT(x, y)
    if not converter(wintypes.HWND(hwnd), ctypes.byref(point)):
        return None
    return int(point.x), int(point.y)


def _caption_button_screen_rect(hwnd: int) -> tuple[int, int, int, int] | None:
    bounds = RECT()
    status = dwmapi.DwmGetWindowAttribute(
        wintypes.HWND(hwnd),
        DWMWA_CAPTION_BUTTON_BOUNDS,
        ctypes.byref(bounds),
        ctypes.sizeof(bounds),
    )
    if status != 0 or bounds.right <= bounds.left:
        return None
    left, top = _point_to_screen(hwnd, bounds.left, bounds.top)
    right, bottom = _point_to_screen(hwnd, bounds.right, bounds.bottom)
    return left, top, right, bottom


def _hit_test(hwnd: int, screen_x: int, screen_y: int) -> int:
    packed = (screen_y << 16) | (screen_x & 0xFFFF)
    return int(user32.SendMessageW(wintypes.HWND(hwnd), WM_NCHITTEST, 0, packed))


def toplevel_hwnd(hwnd: int) -> int:
    root = user32.GetAncestor(wintypes.HWND(hwnd), GA_ROOT)
    return int(root or hwnd)


def window_title(hwnd: int) -> str:
    length = int(user32.GetWindowTextLengthW(wintypes.HWND(hwnd))) + 1
    buffer = ctypes.create_unicode_buffer(length)
    user32.GetWindowTextW(wintypes.HWND(hwnd), buffer, length)
    return buffer.value.strip()


def point_on_restore_button(screen_x: int, screen_y: int) -> int | None:
    hwnd = int(user32.WindowFromPoint(POINT(screen_x, screen_y)) or 0)
    if hwnd == 0:
        return None
    root = toplevel_hwnd(hwnd)
    bounds = _caption_button_screen_rect(root)
    if bounds is not None:
        left, top, right, bottom = bounds
        if not (left <= screen_x < right and top <= screen_y < bottom):
            return None
        if is_restore_segment(screen_x - left, right - left):
            return root
        return None
    if is_max_restore_hit(_hit_test(root, screen_x, screen_y)):
        return root
    return None


class RestoreButtonHook:
    def __init__(self, on_hit: Callable[[int, int, int], None]) -> None:
        self._on_hit = on_hit
        self._hook: int | None = None
        self._proc: HOOKPROC | None = None

    def start(self) -> bool:
        if sys.platform != "win32" or self._hook is not None:
            return False

        def _callback(ncode: int, wparam: int, lparam: int) -> int:
            if ncode == HC_ACTION and int(wparam) == WM_RBUTTONDOWN:
                info = ctypes.cast(lparam, ctypes.POINTER(MSLLHOOKSTRUCT)).contents
                target = point_on_restore_button(int(info.pt.x), int(info.pt.y))
                if target:
                    self._on_hit(target, int(info.pt.x), int(info.pt.y))
                    return 1
            return int(user32.CallNextHookEx(None, ncode, wparam, lparam))

        self._proc = HOOKPROC(_callback)
        handle = user32.SetWindowsHookExW(WH_MOUSE_LL, self._proc, None, 0)
        self._hook = int(handle) if handle else None
        return self._hook is not None

    def stop(self) -> None:
        if self._hook is None:
            return
        user32.UnhookWindowsHookEx(self._hook)
        self._hook = None
        self._proc = None
