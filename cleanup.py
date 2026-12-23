"""Na "Alles verzamelen": welke vensters mag de app aanbieden om te sluiten?

Dezelfde regels als de vraag "mag dit dicht?" (opruimen.py): nooit Logi
Options+, KeePassXC, Windows-onderdelen, pwsh/PowerShell of Claude, ook niet
als ze in een ander programma draaien (Windows Terminal met pwsh erin).

Sluiten zelf gebeurt pas na een klik, met WM_CLOSE zoals het kruisje
(parking.close_windows). Het programma beslist zelf wat het dan doet; de meeste
vragen eerst of je niet-bewaard werk wilt opslaan.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from opruimen import guards_tree, is_protected
from process_info import ProcessEntry
from window_preview import OpenWindow


@dataclass(frozen=True)
class ClosableWindow:
    window: OpenWindow
    app: str
    # Het proces op het moment van tonen; close_windows kijkt dat opnieuw na.
    pid: int


def app_label(exe: str) -> str:
    """'chrome.exe' -> 'chrome'."""
    name = exe.rsplit("\\", 1)[-1]
    return name[:-4] if name.lower().endswith(".exe") else name


def closable_windows(
    windows: list[OpenWindow],
    *,
    pid_of: Callable[[int], int],
    table: Mapping[int, ProcessEntry],
    path_of: Callable[[int], str],
    own_pid: int,
) -> list[ClosableWindow]:
    children: dict[int, list[int]] = {}
    for entry in table.values():
        if entry.parent != entry.pid:
            children.setdefault(entry.parent, []).append(entry.pid)

    def tree(root: int) -> list[int]:
        found, stack, seen = [], [root], set()
        while stack:
            pid = stack.pop()
            if pid in seen:
                continue
            seen.add(pid)
            found.append(pid)
            stack.extend(children.get(pid, ()))
        return found

    result: list[ClosableWindow] = []
    for window in windows:
        pid = pid_of(window.hwnd)
        entry = table.get(pid)
        if pid <= 0 or pid == own_pid or entry is None:
            continue
        if is_protected(entry.name, path_of(pid)):
            continue
        pids = tree(pid)
        if guards_tree((table[p].name, path_of(p)) for p in pids if p in table):
            continue
        result.append(ClosableWindow(window, app_label(entry.name), pid))
    return result
