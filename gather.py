"""Alles verzamelen: elk venster naar de huidige desktop en naar één scherm.

Optioneel daarna de lege desktops sluiten. Hier gaat nooit een venster of
programma dicht: vensters worden alleen verplaatst, en een desktop die nog een
venster heeft, blijft staan.

De Windows-aanroepen komen binnen als functies, zodat de volgorde en de
keuzes hier zonder echte desktops te testen zijn.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

from screens import ADMIN_REASON, ALREADY, MOVED, Monitor
from window_preview import OpenWindow

# Even wachten voor de controle: sommige programma's zetten zichzelf na een
# verplaatsing nog ergens anders neer.
SETTLE_SECONDS = 0.4
JUMPED_REASON = "sprong terug naar zijn oude scherm"
SKIPPED_TEXT = (
    "Geen lege desktops gesloten: het is niet zeker op welke desktop je staat."
)


@dataclass
class GatherResult:
    total: int = 0
    moved: int = 0
    already: int = 0
    desktop_failed: list[OpenWindow] = field(default_factory=list)
    screen_failed: list[tuple[OpenWindow, str]] = field(default_factory=list)
    removed: int = 0
    remove_failed: int = 0
    kept_desktops: int = 0
    # Niet zeker welke desktop de huidige is: dan sluiten we er geen.
    close_skipped: bool = False


def empty_desktops(
    order: Sequence[str], current: str | None, occupied: set[str]
) -> list[str] | None:
    """GUID's van de desktops zonder venster, behalve de huidige.

    None als niet vaststaat welke desktop de huidige is.
    """
    wanted = (current or "").upper()
    guids = [guid.upper() for guid in order]
    if wanted not in guids:
        return None
    return [guid for guid in guids if guid != wanted and guid not in occupied]


def _move(
    move_to_monitor: Callable[[int, Monitor, list[Monitor]], str],
    hwnd: int,
    target: Monitor,
    monitors: list[Monitor],
) -> str:
    try:
        return move_to_monitor(hwnd, target, monitors)
    except OSError as error:
        return f"fout: {error}"


def gather_all(
    *,
    target: Monitor,
    close_empty: bool,
    list_windows: Callable[[], list[OpenWindow]],
    desktop_order: Callable[[], list[str]],
    current_desktop: Callable[[], str | None],
    move_to_current: Callable[[list[int]], list[int]],
    monitors: list[Monitor],
    move_to_monitor: Callable[[int, Monitor, list[Monitor]], str],
    on_target: Callable[[int, Monitor], bool],
    remove_desktops: Callable[[list[str]], list[str]],
    sleep: Callable[[float], None],
) -> GatherResult:
    result = GatherResult()
    current = (current_desktop() or "").upper()
    windows = list_windows()
    result.total = len(windows)

    elsewhere = [item for item in windows if item.desktop_guid.upper() != current]
    failed = set(move_to_current([item.hwnd for item in elsewhere]))
    result.desktop_failed = [item for item in elsewhere if item.hwnd in failed]

    outcomes: dict[int, str] = {}
    candidates = [item for item in windows if item.hwnd not in failed]
    for item in candidates:
        outcomes[item.hwnd] = _move(move_to_monitor, item.hwnd, target, monitors)

    # Controle na een korte pauze, en één nieuwe poging voor wie terugsprong
    # of de eerste keer niet mee wilde. Beheerdersvensters hebben geen zin.
    sleep(SETTLE_SECONDS)
    for item in candidates:
        outcome = outcomes[item.hwnd]
        if outcome in (MOVED, ALREADY) and on_target(item.hwnd, target):
            continue
        if outcome == ADMIN_REASON:
            continue
        retry = _move(move_to_monitor, item.hwnd, target, monitors)
        if retry in (MOVED, ALREADY):
            outcomes[item.hwnd] = MOVED
        elif outcome in (MOVED, ALREADY):
            outcomes[item.hwnd] = JUMPED_REASON
        else:
            outcomes[item.hwnd] = retry
    if any(outcome == MOVED for outcome in outcomes.values()):
        sleep(SETTLE_SECONDS)
        for item in candidates:
            if outcomes[item.hwnd] == MOVED and not on_target(item.hwnd, target):
                outcomes[item.hwnd] = JUMPED_REASON

    for item in candidates:
        outcome = outcomes[item.hwnd]
        if outcome == MOVED:
            result.moved += 1
        elif outcome == ALREADY:
            result.already += 1
        else:
            result.screen_failed.append((item, outcome))

    if close_empty:
        occupied = {item.desktop_guid.upper() for item in list_windows()}
        order = desktop_order()
        empty = empty_desktops(order, current_desktop(), occupied)
        if empty is None:
            result.close_skipped = True
            return result
        not_removed = remove_desktops(empty)
        result.removed = len(empty) - len(not_removed)
        result.remove_failed = len(not_removed)
        result.kept_desktops = max(0, len(order) - 1 - len(empty))
    return result


def summary_lines(result: GatherResult, screen_label: str) -> list[str]:
    """Regels voor het logboek, met de vensters die niet mee wilden en waarom."""
    lines = [
        f"Verzameld op {screen_label}: {result.moved} verplaatst, "
        f"{result.already} stonden er al, "
        f"{len(result.desktop_failed) + len(result.screen_failed)} niet"
    ]
    for item in result.desktop_failed:
        lines.append(f"FOUT: niet naar deze desktop: {item.title}")
    for item, reason in result.screen_failed:
        lines.append(f"FOUT: niet naar het scherm: {item.title} ({reason})")
    if result.close_skipped:
        lines.append(f"FOUT: {SKIPPED_TEXT}")
    if result.removed or result.remove_failed or result.kept_desktops:
        lines.append(f"Lege desktops gesloten: {result.removed}")
    if result.remove_failed:
        lines.append(f"FOUT: {result.remove_failed} desktops niet gesloten")
    if result.kept_desktops:
        lines.append(
            f"{result.kept_desktops} desktops blijven open: daar staat nog een venster"
        )
    return lines



def explanation(result: GatherResult) -> str:
    """Korte uitleg bij "niet alles verplaatst": wat bleef staan, waarom, wat nu."""
    lines: list[str] = []
    admin = [item.title for item, reason in result.screen_failed if reason == ADMIN_REASON]
    jumped = [item.title for item, reason in result.screen_failed if reason == JUMPED_REASON]
    other = [
        (item.title, reason)
        for item, reason in result.screen_failed
        if reason not in (ADMIN_REASON, JUMPED_REASON)
    ]
    if admin:
        lines.append(
            "Draait als beheerder: " + ", ".join(admin) + ".\n"
            "Windows laat een gewoon programma zo'n venster niet verplaatsen. "
            "Sleep het zelf naar het scherm, of sluit het als je het niet meer nodig hebt."
        )
    if jumped:
        lines.append(
            "Sprong terug: " + ", ".join(jumped) + ".\n"
            "Het programma zette zichzelf terug. Sleep het zelf, of klik nog eens "
            "op Alles verzamelen."
        )
    if other:
        lines.append(
            "Windows weigerde: "
            + ", ".join(f"{title} ({reason})" for title, reason in other)
            + "."
        )
    if result.desktop_failed:
        lines.append(
            "Niet naar deze desktop: "
            + ", ".join(item.title for item in result.desktop_failed)
            + ".\nDie bleven op hun eigen desktop, en die desktop blijft daarom open."
        )
    if result.close_skipped:
        lines.append(SKIPPED_TEXT)
    if result.remove_failed:
        lines.append(f"{result.remove_failed} lege desktops gingen niet dicht.")
    return "\n\n".join(lines)
