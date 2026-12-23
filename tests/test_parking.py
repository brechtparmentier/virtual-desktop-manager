from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import parking
from parking import ParkCandidate, close_windows, describe_window, park, reopen_all
from parking_store import ParkedWindow, Reopen, load_parked

MOMENT = datetime(2026, 12, 6, 10, 0, tzinfo=timezone(timedelta(hours=1)))


def kandidaat(hwnd: int, title: str, *, command: tuple[str, ...] = ()) -> ParkCandidate:
    return ParkCandidate(
        hwnd,
        ParkedWindow(
            title=title,
            exe_path=r"C:\x\app.exe",
            process_name="app.exe",
            reopen=Reopen(command=command, label=title, reason="" if command else "zelf"),
        ),
    )


class Klok:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += seconds


def test_close_windows_waits_and_reports_what_stays_open() -> None:
    posted: list[int] = []
    open_windows = {1, 2, 3}
    klok = Klok()

    def owner(hwnd: int) -> int:
        # Venster 1 sluit meteen, 2 na een seconde, 3 vraagt om op te slaan.
        if hwnd == 2 and klok.now >= 1:
            open_windows.discard(2)
        return hwnd * 10 if hwnd in open_windows else 0

    def post(hwnd: int) -> None:
        posted.append(hwnd)
        if hwnd == 1:
            open_windows.discard(1)

    remaining = close_windows(
        {1: 10, 2: 20, 3: 30},
        wait_seconds=3,
        post=post,
        owner=owner,
        sleep=klok.sleep,
        clock=klok,
    )

    assert posted == [1, 2, 3]
    assert remaining == [3]
    assert klok.now >= 3


def test_close_windows_stops_waiting_when_all_closed() -> None:
    klok = Klok()
    open_windows = {1}
    remaining = close_windows(
        {1: 10},
        post=open_windows.discard,
        owner=lambda hwnd: 10 if hwnd in open_windows else 0,
        sleep=klok.sleep,
        clock=klok,
    )
    assert remaining == []
    assert klok.now == 0


def test_close_windows_leaves_a_reused_handle_alone() -> None:
    """Windows gaf nummer 1 intussen aan een ander proces, en 2 bestaat niet meer."""
    klok = Klok()
    posted: list[int] = []
    owners = {1: 99, 2: 0, 3: 30, 4: 0}

    def post(hwnd: int) -> None:
        posted.append(hwnd)
        owners[hwnd] = 77  # meteen na het sluiten hergebruikt door iets anders

    remaining = close_windows(
        {1: 10, 2: 20, 3: 30, 4: 0},
        post=post,
        owner=owners.__getitem__,
        sleep=klok.sleep,
        clock=klok,
    )
    assert posted == [3]
    assert remaining == []
    assert klok.now == 0


def _toon(windows: dict[int, int], owners: dict[int, int], iconic=(), lukt=True):
    from parking import show_window

    acties: list[tuple[str, int]] = []
    uitkomst = show_window(
        windows,
        owner=lambda hwnd: owners.get(hwnd, 0),
        minimized=lambda hwnd: hwnd in iconic,
        restore=lambda hwnd: acties.append(("herstel", hwnd)),
        foreground=lambda hwnd: acties.append(("voor", hwnd)) or lukt,
    )
    return uitkomst, acties


def test_show_window_restores_only_a_minimized_window() -> None:
    assert _toon({1: 5}, {1: 5}) == (True, [("voor", 1)])
    assert _toon({1: 5}, {1: 5}, iconic={1}) == (True, [("herstel", 1), ("voor", 1)])


def test_show_window_skips_a_reused_handle_and_reports_failure() -> None:
    assert _toon({1: 5, 2: 5}, {1: 9, 2: 5}) == (True, [("voor", 2)])
    assert _toon({1: 5}, {}) == (False, [])
    assert _toon({1: 5}, {1: 5}, lukt=False) == (False, [("voor", 1)])


def test_command_line_never_reaches_the_file(tmp_path: Path, monkeypatch) -> None:
    regel = r'"C:\x\app.exe" --token GEHEIM123 "C:\werk\plan.txt"'
    monkeypatch.setattr(parking, "window_pid", lambda _hwnd: 10)
    monkeypatch.setattr(parking.process_info, "exe_path", lambda _pid: r"C:\x\app.exe")
    monkeypatch.setattr(parking.process_info, "command_line", lambda _pid: regel)
    candidate = describe_window(1, "plan.txt - App", editor_cache={}, exists=lambda _p: True)
    # De opdrachtregel is wel gebruikt: het bestand komt eruit.
    assert candidate.window.reopen.command == (r"C:\x\app.exe", r"C:\werk\plan.txt")

    result = park(
        [candidate],
        desktop_name="Werk",
        desktop_guid="{G}",
        note="zin",
        moment=MOMENT,
        base=tmp_path,
        closer=lambda _windows: [],
    )
    text = result.parked.path.read_text(encoding="utf-8")
    assert "GEHEIM123" not in text
    assert "opdrachtregel" not in text


def test_old_file_with_command_line_stays_readable(tmp_path: Path) -> None:
    path = tmp_path / "oud.json"
    path.write_text(
        '{"geparkeerd_op": "2026-12-06T10:00:00+01:00", "zin": "oud",'
        ' "vensters": [{"titel": "Plan", "opdrachtregel": "app.exe --x"}]}',
        encoding="utf-8",
    )
    stored = load_parked(path)
    assert stored is not None
    assert [w.title for w in stored.windows] == ["Plan"]


def test_park_saves_before_closing_and_records_the_outcome(tmp_path: Path) -> None:
    candidates = [kandidaat(1, "Plan.docx - Word", command=("word", "plan")), kandidaat(2, "Chrome")]
    seen_before_close: list[int] = []

    def closer(_windows):
        # Het bestand moet er al zijn voor er iets gesloten wordt.
        seen_before_close.append(len(list(tmp_path.glob("*.json"))))
        return [2]

    result = park(
        candidates,
        desktop_name="Werk",
        desktop_guid="{G}",
        note="  Plan afwerken.  ",
        moment=MOMENT,
        base=tmp_path,
        closer=closer,
    )

    assert seen_before_close == [1]
    assert result.still_open == ("Chrome",)
    stored = load_parked(result.parked.path)
    assert stored.note == "Plan afwerken."
    assert [w.closed for w in stored.windows] == [True, False]


def test_reopen_all_reports_opened_and_failed() -> None:
    from parking_store import ParkedDesktop

    parked = ParkedDesktop(
        desktop_name="Werk",
        note="",
        parked_at=MOMENT,
        windows=(
            kandidaat(1, "goed", command=("a.exe", "x")).window,
            kandidaat(2, "stuk", command=("weg.exe",)).window,
            kandidaat(3, "zelf").window,
        ),
    )
    started: list[tuple[str, ...]] = []

    def starter(command):
        if command[0] == "weg.exe":
            raise FileNotFoundError(2, "Bestand niet gevonden")
        started.append(tuple(command))

    opened, failed = reopen_all(parked, starter)

    assert started == [("a.exe", "x")]
    assert opened == ["goed"]
    assert failed == ["stuk (Bestand niet gevonden)"]
