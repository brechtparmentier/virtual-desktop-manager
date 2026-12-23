"""De app draait maar één keer tegelijk.

Een tweede start vraagt het eerste exemplaar om zijn venster te tonen en stopt
dan zelf. Twee exemplaren naast elkaar geven twee iconen in het systeemvak en
dubbele metingen.

Een benoemde mutex van Windows beslist wie de eerste is. Windows geeft die
vanzelf vrij als het proces stopt, ook na een crash, dus er blijft nooit een
slotbestand achter. Twee benoemde events dragen de vraag ("toon je") en het
antwoord ("gezien") over.
"""

from __future__ import annotations

import ctypes
import hashlib
import os
from collections.abc import Mapping
from ctypes import wintypes

OWNER = "eerste"
SHOWN = "getoond"
SILENT = "geen antwoord"

# Ruimer dan het afsluiten duurt: wie de app sluit en meteen weer start, krijgt
# een nieuw exemplaar zodra het oude weg is.
WAIT_MS = 15_000

ERROR_ALREADY_EXISTS = 183
WAIT_OBJECT_0 = 0
WAIT_ABANDONED_0 = 0x80
ASFW_ANY = 0xFFFFFFFF

_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_user32 = ctypes.WinDLL("user32", use_last_error=True)
_kernel32.CreateMutexW.argtypes = (ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR)
_kernel32.CreateMutexW.restype = wintypes.HANDLE
_kernel32.CreateEventW.argtypes = (
    ctypes.c_void_p,
    wintypes.BOOL,
    wintypes.BOOL,
    wintypes.LPCWSTR,
)
_kernel32.CreateEventW.restype = wintypes.HANDLE
_kernel32.SetEvent.argtypes = (wintypes.HANDLE,)
_kernel32.ResetEvent.argtypes = (wintypes.HANDLE,)
_kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
_kernel32.WaitForMultipleObjects.argtypes = (
    wintypes.DWORD,
    ctypes.POINTER(wintypes.HANDLE),
    wintypes.BOOL,
    wintypes.DWORD,
)
_kernel32.WaitForMultipleObjects.restype = wintypes.DWORD
_kernel32.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
_kernel32.WaitForSingleObject.restype = wintypes.DWORD
_user32.AllowSetForegroundWindow.argtypes = (wintypes.DWORD,)


def instance_name(env: Mapping[str, str] | None = None) -> str:
    """Eén naam per gegevensmap: wie dezelfde bestanden schrijft, is dezelfde app."""
    appdata = (os.environ if env is None else env).get("APPDATA", "")
    digest = hashlib.sha256(os.path.normcase(appdata).encode("utf-8")).hexdigest()
    return f"Local\\VirtualDesktopManager-{digest[:16]}"


class SingleInstance:
    """Houd dit object vast zolang de app draait."""

    def __init__(self, name: str | None = None) -> None:
        base = name or instance_name()
        self._mutex = _kernel32.CreateMutexW(None, True, base)
        self._first = bool(self._mutex) and (
            ctypes.get_last_error() != ERROR_ALREADY_EXISTS
        )
        self._show_event = _kernel32.CreateEventW(None, False, False, base + "-toon")
        self._seen_event = _kernel32.CreateEventW(None, False, False, base + "-gezien")

    def claim(self, wait_ms: int = WAIT_MS) -> str:
        """OWNER: start gewoon. SHOWN: de eerste toont zich, stop zelf.

        SILENT: er draait een exemplaar, maar het antwoordt niet.
        """
        if self._first:
            return OWNER
        if not (self._mutex and self._show_event and self._seen_event):
            # Windows geeft de middelen niet. Liever een tweede exemplaar dan een
            # app die niet meer start.
            return OWNER
        _kernel32.ResetEvent(self._seen_event)
        # Dit proces kreeg net de klik en mag dus naar voren; geef dat recht door.
        _user32.AllowSetForegroundWindow(ASFW_ANY)
        _kernel32.SetEvent(self._show_event)
        handles = (wintypes.HANDLE * 2)(self._seen_event, self._mutex)
        outcome = _kernel32.WaitForMultipleObjects(2, handles, False, wait_ms)
        if outcome == WAIT_OBJECT_0:
            return SHOWN
        if outcome in (WAIT_OBJECT_0 + 1, WAIT_ABANDONED_0 + 1):
            # De eerste was net aan het afsluiten: nu zijn wij de eerste.
            self._first = True
            _kernel32.ResetEvent(self._show_event)
            return OWNER
        return SILENT

    def show_requested(self) -> bool:
        """Voor de eerste: is de app nog eens gestart? Antwoordt dan meteen."""
        if not self._show_event:
            return False
        if _kernel32.WaitForSingleObject(self._show_event, 0) != WAIT_OBJECT_0:
            return False
        _kernel32.SetEvent(self._seen_event)
        return True

    def close(self) -> None:
        for attr in ("_mutex", "_show_event", "_seen_event"):
            handle = getattr(self, attr)
            setattr(self, attr, None)
            if handle:
                _kernel32.CloseHandle(handle)
