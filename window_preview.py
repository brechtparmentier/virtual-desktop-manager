"""Open vensters opsommen en er een verkleinde afbeelding van maken.

Los van DesktopManager.list_windows: Get-Process kent per proces maar één
hoofdvenster, dus van vijf Chrome-vensters kwam er één in de lijst. Hier komt
elk venster apart terug, met de GUID van de desktop waar het op staat.

De functies draaien in een achtergrondthread: PrintWindow op een 4K-venster kost
rond de 100 ms. Ze geven daarom QImage terug; QPixmap mag enkel in de GUI-thread.
"""

from __future__ import annotations

import ctypes
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from ctypes import wintypes
from dataclasses import dataclass

from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtGui import QImage

GW_OWNER = 4
GWL_EXSTYLE = -20
GCLP_HICON = -14
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_APPWINDOW = 0x00040000
PW_RENDERFULLCONTENT = 2
WM_GETICON = 0x007F
ICON_BIG = 1
SMTO_ABORTIFHUNG = 0x0002
DWMWA_EXTENDED_FRAME_BOUNDS = 9
ICON_TIMEOUT_MS = 200
COINIT_APARTMENTTHREADED = 2
CLSCTX_INPROC_SERVER = 1
CLSID_VIRTUAL_DESKTOP_MANAGER = "aa509086-5ca9-4c25-8f95-589d3c07b48a"
IID_VIRTUAL_DESKTOP_MANAGER = "a5cd92ff-29be-454c-8d04-d82879fb3f1b"
# Plaats in de vtable van IVirtualDesktopManager.
VTABLE_RELEASE = 2
VTABLE_GET_WINDOW_DESKTOP_ID = 4

# Eigen WinDLL-objecten: ctypes.windll wordt gedeeld met window_chrome en
# activity_capture, en argtypes die we hier zetten zouden ook daar gelden.
user32 = ctypes.WinDLL("user32")
gdi32 = ctypes.WinDLL("gdi32")
ole32 = ctypes.WinDLL("ole32")
dwmapi = ctypes.WinDLL("dwmapi")

HANDLE = ctypes.c_void_p
WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, HANDLE, wintypes.LPARAM)


class GUID(ctypes.Structure):
    _fields_ = [("raw", ctypes.c_ubyte * 16)]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD),
        ("biWidth", wintypes.LONG),
        ("biHeight", wintypes.LONG),
        ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD),
        ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD),
        ("biXPelsPerMeter", wintypes.LONG),
        ("biYPelsPerMeter", wintypes.LONG),
        ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]


def _declare(function, restype, *argtypes) -> None:
    function.restype = restype
    function.argtypes = list(argtypes)


_declare(user32.EnumWindows, wintypes.BOOL, WNDENUMPROC, wintypes.LPARAM)
_declare(user32.IsWindowVisible, wintypes.BOOL, HANDLE)
_declare(user32.IsIconic, wintypes.BOOL, HANDLE)
_declare(user32.IsHungAppWindow, wintypes.BOOL, HANDLE)
_declare(user32.GetWindow, HANDLE, HANDLE, wintypes.UINT)
_declare(user32.GetWindowLongPtrW, ctypes.c_ssize_t, HANDLE, ctypes.c_int)
_declare(user32.GetClassLongPtrW, ctypes.c_size_t, HANDLE, ctypes.c_int)
_declare(user32.GetWindowTextLengthW, ctypes.c_int, HANDLE)
_declare(user32.GetWindowTextW, ctypes.c_int, HANDLE, wintypes.LPWSTR, ctypes.c_int)
_declare(
    user32.GetWindowThreadProcessId,
    wintypes.DWORD,
    HANDLE,
    ctypes.POINTER(wintypes.DWORD),
)
_declare(user32.GetWindowRect, wintypes.BOOL, HANDLE, ctypes.POINTER(wintypes.RECT))
_declare(user32.PrintWindow, wintypes.BOOL, HANDLE, HANDLE, wintypes.UINT)
_declare(user32.GetDC, HANDLE, HANDLE)
_declare(user32.ReleaseDC, ctypes.c_int, HANDLE, HANDLE)
_declare(
    user32.SendMessageTimeoutW,
    ctypes.c_ssize_t,
    HANDLE,
    wintypes.UINT,
    wintypes.WPARAM,
    wintypes.LPARAM,
    wintypes.UINT,
    wintypes.UINT,
    ctypes.POINTER(ctypes.c_size_t),
)
_declare(gdi32.CreateCompatibleDC, HANDLE, HANDLE)
_declare(
    gdi32.CreateCompatibleBitmap, HANDLE, HANDLE, ctypes.c_int, ctypes.c_int
)
_declare(gdi32.SelectObject, HANDLE, HANDLE, HANDLE)
_declare(gdi32.DeleteObject, wintypes.BOOL, HANDLE)
_declare(gdi32.DeleteDC, wintypes.BOOL, HANDLE)
_declare(
    gdi32.GetDIBits,
    ctypes.c_int,
    HANDLE,
    HANDLE,
    wintypes.UINT,
    wintypes.UINT,
    HANDLE,
    ctypes.POINTER(BITMAPINFOHEADER),
    wintypes.UINT,
)
_declare(
    dwmapi.DwmGetWindowAttribute,
    ctypes.c_long,
    HANDLE,
    wintypes.DWORD,
    HANDLE,
    wintypes.DWORD,
)
_declare(ole32.CoInitializeEx, ctypes.c_long, HANDLE, wintypes.DWORD)
_declare(ole32.CoUninitialize, None)
_declare(
    ole32.CoCreateInstance,
    ctypes.c_long,
    ctypes.POINTER(GUID),
    HANDLE,
    wintypes.DWORD,
    ctypes.POINTER(GUID),
    ctypes.POINTER(HANDLE),
)


@dataclass(frozen=True)
class OpenWindow:
    hwnd: int
    title: str
    desktop_guid: str


def is_candidate(
    *, visible: bool, title: str, ex_style: int, has_owner: bool
) -> bool:
    """Dezelfde keuze als Alt+Tab: geen hulpvensters, geen naamloze vensters."""
    if not visible or not title.strip():
        return False
    if ex_style & WS_EX_TOOLWINDOW:
        return False
    return not has_owner or bool(ex_style & WS_EX_APPWINDOW)


def sort_by_desktop(
    windows: list[OpenWindow], order: list[str], current: str | None
) -> list[OpenWindow]:
    """De huidige desktop eerst, daarna de andere in hun volgorde.

    sorted is stabiel: binnen een desktop blijft de volgorde van EnumWindows
    staan, dus het laatst gebruikte venster vooraan.
    """
    rank = {guid.upper(): index for index, guid in enumerate(order)}
    if current:
        rank[current.upper()] = -1
    return sorted(
        windows, key=lambda window: rank.get(window.desktop_guid, len(order))
    )


def _guid(text: str) -> GUID:
    return GUID((ctypes.c_ubyte * 16)(*uuid.UUID(text).bytes_le))


@contextmanager
def _desktop_lookup() -> Iterator:
    """Geeft een functie hwnd -> desktop-GUID, of None als Windows er geen kent."""
    # S_OK en S_FALSE vragen allebei om een CoUninitialize, een fout niet.
    initialized = ole32.CoInitializeEx(None, COINIT_APARTMENTTHREADED) >= 0
    pointer = HANDLE()
    try:
        status = ole32.CoCreateInstance(
            ctypes.byref(_guid(CLSID_VIRTUAL_DESKTOP_MANAGER)),
            None,
            CLSCTX_INPROC_SERVER,
            ctypes.byref(_guid(IID_VIRTUAL_DESKTOP_MANAGER)),
            ctypes.byref(pointer),
        )
        if status < 0 or not pointer.value:
            raise OSError("Windows geeft geen toegang tot de virtuele desktops.")
        vtable = ctypes.cast(
            ctypes.cast(pointer, ctypes.POINTER(HANDLE))[0], ctypes.POINTER(HANDLE)
        )
        get_desktop_id = ctypes.WINFUNCTYPE(
            ctypes.c_long, HANDLE, HANDLE, ctypes.POINTER(GUID)
        )(vtable[VTABLE_GET_WINDOW_DESKTOP_ID])
        release = ctypes.WINFUNCTYPE(wintypes.ULONG, HANDLE)(vtable[VTABLE_RELEASE])

        def lookup(hwnd: int) -> str | None:
            found = GUID()
            if get_desktop_id(pointer, hwnd, ctypes.byref(found)) < 0:
                return None
            value = uuid.UUID(bytes_le=bytes(found.raw))
            return "{" + str(value).upper() + "}" if value.int else None

        try:
            yield lookup
        finally:
            release(pointer)
    finally:
        if initialized:
            ole32.CoUninitialize()


def _window_text(hwnd: int) -> str:
    length = user32.GetWindowTextLengthW(hwnd) + 1
    buffer = ctypes.create_unicode_buffer(length)
    user32.GetWindowTextW(hwnd, buffer, length)
    return buffer.value.strip()


def _window_pid(hwnd: int) -> int:
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return int(pid.value)


def _toplevel_handles() -> list[int]:
    handles: list[int] = []

    @WNDENUMPROC
    def collect(hwnd, _lparam) -> bool:
        if hwnd:
            handles.append(int(hwnd))
        return True

    user32.EnumWindows(collect, 0)
    return handles


def list_open_windows(*, exclude_pid: int | None = None) -> list[OpenWindow]:
    """Elk venster dat je kan verplaatsen, op alle desktops.

    Een venster zonder desktop-GUID (zoals het onzichtbare venster van de
    Windows-invoerervaring) valt weg: daar kan Move-Window ook niets mee.
    """
    windows: list[OpenWindow] = []
    with _desktop_lookup() as lookup:
        for hwnd in _toplevel_handles():
            title = _window_text(hwnd)
            if not is_candidate(
                visible=bool(user32.IsWindowVisible(hwnd)),
                title=title,
                ex_style=user32.GetWindowLongPtrW(hwnd, GWL_EXSTYLE),
                has_owner=bool(user32.GetWindow(hwnd, GW_OWNER)),
            ):
                continue
            if exclude_pid is not None and _window_pid(hwnd) == exclude_pid:
                continue
            guid = lookup(hwnd)
            if guid is not None:
                windows.append(OpenWindow(hwnd, title, guid))
    return windows


def capture_window(hwnd: int, size: QSize) -> QImage | None:
    """Een verkleinde afbeelding van het venster, of None als dat niet lukt.

    Een geminimaliseerd venster heeft geen inhoud om te tekenen, en een venster
    dat niet reageert zou PrintWindow laten hangen.
    """
    if user32.IsIconic(hwnd) or user32.IsHungAppWindow(hwnd):
        return None
    rect = wintypes.RECT()
    if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
        return None
    width, height = rect.right - rect.left, rect.bottom - rect.top
    if width <= 0 or height <= 0:
        return None
    image = _print_window(hwnd, width, height)
    if image is None:
        return None
    image = image.copy(_visible_part(hwnd, rect))
    if is_blank(image):
        return None
    return image.scaled(
        size,
        Qt.AspectRatioMode.KeepAspectRatio,
        Qt.TransformationMode.SmoothTransformation,
    )


def _visible_part(hwnd: int, rect: wintypes.RECT) -> QRect:
    """Het venster zonder de onzichtbare greeprand, die PrintWindow zwart tekent."""
    whole = QRect(0, 0, rect.right - rect.left, rect.bottom - rect.top)
    frame = wintypes.RECT()
    status = dwmapi.DwmGetWindowAttribute(
        hwnd, DWMWA_EXTENDED_FRAME_BOUNDS, ctypes.byref(frame), ctypes.sizeof(frame)
    )
    if status != 0:
        return whole
    visible = whole.intersected(
        QRect(
            frame.left - rect.left,
            frame.top - rect.top,
            frame.right - frame.left,
            frame.bottom - frame.top,
        )
    )
    return whole if visible.isEmpty() else visible


def _print_window(hwnd: int, width: int, height: int) -> QImage | None:
    screen = user32.GetDC(None)
    memory = gdi32.CreateCompatibleDC(screen)
    bitmap = gdi32.CreateCompatibleBitmap(screen, width, height)
    try:
        if not memory or not bitmap:
            return None
        previous = gdi32.SelectObject(memory, bitmap)
        printed = user32.PrintWindow(hwnd, memory, PW_RENDERFULLCONTENT)
        gdi32.SelectObject(memory, previous)
        if not printed:
            return None
        header = BITMAPINFOHEADER(
            biSize=ctypes.sizeof(BITMAPINFOHEADER),
            biWidth=width,
            biHeight=-height,  # negatief: bovenste rij eerst
            biPlanes=1,
            biBitCount=32,
        )
        pixels = bytearray(width * height * 4)
        target = (ctypes.c_char * len(pixels)).from_buffer(pixels)
        if not gdi32.GetDIBits(
            memory, bitmap, 0, height, target, ctypes.byref(header), 0
        ):
            return None
        # copy(): de QImage wijst anders naar pixels, dat hierna verdwijnt.
        return QImage(
            pixels, width, height, width * 4, QImage.Format.Format_RGB32
        ).copy()
    finally:
        if bitmap:
            gdi32.DeleteObject(bitmap)
        if memory:
            gdi32.DeleteDC(memory)
        user32.ReleaseDC(None, screen)


def is_blank(image: QImage) -> bool:
    """Eén egale kleur: het venster tekende niets, dan is het icoon duidelijker."""
    steps = 24
    first = image.pixel(0, 0)
    return all(
        image.pixel(
            column * (image.width() - 1) // steps, row * (image.height() - 1) // steps
        )
        == first
        for row in range(steps + 1)
        for column in range(steps + 1)
    )


def window_icon(hwnd: int) -> QImage | None:
    """Het programma-icoon, als vervanging wanneer er geen preview is."""
    result = ctypes.c_size_t()
    user32.SendMessageTimeoutW(
        hwnd,
        WM_GETICON,
        ICON_BIG,
        0,
        SMTO_ABORTIFHUNG,
        ICON_TIMEOUT_MS,
        ctypes.byref(result),
    )
    handle = result.value or user32.GetClassLongPtrW(hwnd, GCLP_HICON)
    if not handle:
        return None
    image = QImage.fromHICON(handle)
    return None if image.isNull() else image
