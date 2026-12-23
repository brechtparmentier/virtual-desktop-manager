"""De schermen van parkeren en terughalen, en de hele weg vanaf de knop."""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QPushButton

import parking
import virtual_desktops_gui as gui
from parking import ParkCandidate, RestoreResult
from parking_store import ParkedDesktop, ParkedWindow, Reopen, list_parked, save_parked
from process_info import MemoryReport, SharedGroup
from qt_hulp import pomp_tot
from virtual_desktops import Desktop
from virtual_desktops_gui import (
    DesktopRow,
    DesktopWindow,
    ParkDialog,
    ParkedListDialog,
    RestoreDialog,
    format_parked_item,
    park_window_line,
)

MOMENT = datetime(2026, 12, 6, 10, 30, tzinfo=timezone(timedelta(hours=1)))
GB = 1024 * 1024 * 1024
WERK = "{AAAAAAAA-0000-0000-0000-000000000001}"
THUIS = "{AAAAAAAA-0000-0000-0000-000000000002}"


def _app() -> QApplication:
    return QApplication.instance() or QApplication([])


def venster(title: str, *, command: tuple[str, ...] = ()) -> ParkedWindow:
    return ParkedWindow(
        title=title,
        exe_path=r"C:\x\app.exe",
        process_name="app.exe",
        reopen=Reopen(command=command, label=title, reason="" if command else "zelf"),
    )


KANDIDATEN = [
    ParkCandidate(1, venster("Plan.docx - Word", command=("word", "plan")), pid=10),
    ParkCandidate(2, venster("* Naamloos - Notepad3"), pid=20),
]


def geparkeerd(**kwargs) -> ParkedDesktop:
    basis = dict(
        desktop_name="Werk",
        note="Plan afwerken, daarna mailen.",
        parked_at=MOMENT,
        windows=tuple(candidate.window for candidate in KANDIDATEN),
    )
    basis.update(kwargs)
    return ParkedDesktop(**basis)


def test_enter_in_the_note_never_parks() -> None:
    app = _app()
    dialog = ParkDialog("Werk", list(KANDIDATEN))
    verstuurd: list[str] = []
    dialog.park_requested.connect(verstuurd.append)
    dialog.show()
    app.processEvents()
    dialog.note_edit.setText("Plan afwerken")
    dialog.note_edit.setFocus()
    for toets in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
        QTest.keyClick(dialog.note_edit, toets)
    app.processEvents()
    assert verstuurd == []
    assert dialog.isVisible()
    dialog.park_button.click()
    assert verstuurd == ["Plan afwerken"]


# ------------------------------------------------------------ teksten


def test_park_window_line_says_what_happens() -> None:
    assert park_window_line(KANDIDATEN[0].window) == "Plan.docx - Word  ·  ↺ heropent"
    assert park_window_line(KANDIDATEN[1].window).endswith("✎ zelf openen  ·  ⚠ niet bewaard?")


def test_park_window_line_with_memory() -> None:
    assert park_window_line(KANDIDATEN[0].window, "1,2 GB") == (
        "1,2 GB  ·  Plan.docx - Word  ·  ↺ heropent"
    )


def test_park_dialog_puts_the_heaviest_window_first() -> None:
    _app()
    kandidaten = [
        ParkCandidate(1, venster("Licht"), pid=10),
        ParkCandidate(2, venster("Zwaar"), pid=20),
    ]
    report = MemoryReport(per_pid={10: 100 * 1024 * 1024, 20: 2 * GB}, windows_per_pid={10: 1, 20: 1})
    dialog = ParkDialog("Werk", kandidaten, memory=report)
    rows = [dialog.window_list.item(i).text() for i in range(dialog.window_list.count())]
    assert rows[0].startswith("2,0 GB  ·  Zwaar")
    assert rows[1].startswith("100 MB  ·  Licht")


def test_format_parked_item() -> None:
    text = format_parked_item(geparkeerd(restored_at=(MOMENT + timedelta(days=1),)))
    zin, details = text.split("\n")
    assert zin == "Plan afwerken, daarna mailen."
    assert details == (
        "Werk · 06/12/2026 10:30 · 2 vensters, 1 heropent vanzelf · teruggehaald 07/12 10:30"
    )


# ------------------------------------------------------------ schermen


def test_park_dialog_needs_a_sentence_before_closing() -> None:
    _app()
    dialog = ParkDialog("Werk", KANDIDATEN)
    gevraagd: list[str] = []
    dialog.park_requested.connect(gevraagd.append)

    assert dialog.window_list.count() == 2
    assert dialog.park_button.text() == "Parkeren en sluiten (2)"
    assert not dialog.park_button.isEnabled()
    dialog.note_edit.setText("   ")
    assert not dialog.park_button.isEnabled()
    dialog.note_edit.setText(" Plan afwerken ")
    assert dialog.park_button.isEnabled()
    dialog.park_button.click()
    assert gevraagd == ["Plan afwerken"]


def test_park_dialog_without_windows_cannot_park() -> None:
    _app()
    dialog = ParkDialog("Leeg", [])
    dialog.note_edit.setText("Iets")
    assert not dialog.park_button.isEnabled()


def test_parked_list_emits_the_choice() -> None:
    _app()
    items = [geparkeerd(desktop_name="Nieuw"), geparkeerd(desktop_name="Oud")]
    dialog = ParkedListDialog(items)
    gekozen: list[ParkedDesktop] = []
    dialog.restore_requested.connect(gekozen.append)
    dialog.parked_list.setCurrentRow(1)
    dialog.restore_button.click()
    assert [item.desktop_name for item in gekozen] == ["Oud"]


def test_empty_parked_list_has_no_restore() -> None:
    _app()
    dialog = ParkedListDialog([])
    assert not dialog.restore_button.isEnabled()


def test_restore_dialog_shows_sentence_and_manual_list() -> None:
    _app()
    dialog = RestoreDialog(
        RestoreResult(geparkeerd(), ("Plan.docx - Word",), ("weg.exe (niet gevonden)",))
    )
    labels = [label.text() for label in dialog.findChildren(gui.QLabel)]
    assert "Plan afwerken, daarna mailen." in labels
    rows = [dialog.manual_list.item(i).text() for i in range(dialog.manual_list.count())]
    assert rows == ["* Naamloos - Notepad3", "Lukte niet: weg.exe (niet gevonden)"]


def test_desktop_row_park_button_and_memory() -> None:
    _app()
    geklikt: list[tuple] = []
    row = DesktopRow(
        Desktop(0, "Werk", False),
        selected=False,
        on_select=lambda: None,
        on_switch=lambda: None,
        on_rename=lambda: None,
        on_remove=lambda: None,
        on_park=lambda *args: geklikt.append(args),
        memory_text="1,2 GB",
    )
    knop = next(b for b in row.findChildren(QPushButton) if b.text() == "Parkeren")
    knop.click()
    assert geklikt == [()]
    assert "1,2 GB" in [label.text() for label in row.findChildren(gui.QLabel)]


# ------------------------------------------------------------ de hele weg


class NepManager:
    def __init__(self) -> None:
        self.desktops = [Desktop(0, "Werk", True), Desktop(1, "Thuis", False)]
        self.gewisseld: list[str] = []
        self.gemaakt: list[str] = []

    def list_desktops(self) -> list[Desktop]:
        return list(self.desktops)

    poll_desktops = list_desktops

    def list_windows(self, **_kwargs) -> list:
        from virtual_desktops import WindowInfo

        return [
            WindowInfo(pid=10, process_name="notepad", title="Licht", hwnd=1),
            WindowInfo(pid=20, process_name="chrome", title="Zwaar", hwnd=2),
        ]

    def create_named(self, name: str) -> None:
        self.gemaakt.append(name)
        self.desktops.append(Desktop(len(self.desktops), name, False))

    def switch_desktop(self, target) -> None:
        self.gewisseld.append(target.name)

    def close(self) -> None:
        pass


@pytest.fixture
def nep_omgeving(monkeypatch: pytest.MonkeyPatch):
    import activity_capture

    monkeypatch.setattr(activity_capture, "desktop_order", lambda: [WERK, THUIS])
    monkeypatch.setattr(gui, "list_open_windows", lambda **_k: [])
    monkeypatch.setattr(
        "process_info.measure_desktops",
        lambda _w, _o=(): MemoryReport(
            per_desktop={WERK: 2 * GB},
            shared=[SharedGroup("chrome", GB, (WERK, THUIS))],
            per_pid={10: 50 * 1024 * 1024, 20: GB},
            windows_per_pid={10: 1, 20: 3},
        ),
    )
    monkeypatch.setattr(gui, "RESTORE_SWITCH_PAUSE", 0)


def test_memory_shows_per_desktop_and_shared(tmp_path: Path, nep_omgeving) -> None:
    app = _app()
    window = DesktopWindow(manager=NepManager(), config_path=tmp_path / "c.json")  # type: ignore[arg-type]
    window.refresh()
    assert pomp_tot(app, lambda: window._memory is not None and not window._busy)
    rows = [window.desktop_rows.itemAt(i).widget() for i in range(window.desktop_rows.count())]
    teksten = [label.text() for row in rows for label in row.findChildren(gui.QLabel)]
    assert "2,0 GB" in teksten
    assert "0 MB" in teksten
    assert window.shared_memory_label.text() == "Gedeeld: chrome 1,0 GB (Werk, Thuis)"
    vensters = [window.window_list.item(i).text() for i in range(window.window_list.count())]
    assert vensters == [
        "1,0 GB voor 3 vensters · Zwaar · chrome",
        "50 MB · Licht · notepad",
    ]


def test_park_from_button_to_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, nep_omgeving
) -> None:
    app = _app()
    gesloten: list[dict[int, int]] = []
    monkeypatch.setattr(parking, "collect_desktop", lambda guid: list(KANDIDATEN))
    monkeypatch.setattr(
        parking, "close_windows", lambda windows: gesloten.append(windows) or [2]
    )
    # park() kreeg close_windows al als standaard mee; die vervangen we daar.
    echte_park = parking.park
    monkeypatch.setattr(
        parking, "park", lambda c, **k: echte_park(c, closer=parking.close_windows, **k)
    )
    window = DesktopWindow(manager=NepManager(), config_path=tmp_path / "c.json")  # type: ignore[arg-type]
    window.refresh()
    assert pomp_tot(app, lambda: not window._busy and window._desktops)

    window._on_park_clicked(window._desktops[1])
    assert pomp_tot(app, lambda: window._park_dialog is not None and not window._busy)
    dialog = window._park_dialog
    dialog.note_edit.setText("Plan afwerken")
    dialog.park_button.click()
    assert pomp_tot(app, lambda: not window._busy and list_parked())

    assert gesloten == [{1: 10, 2: 20}]
    stored = list_parked()[0]
    assert stored.desktop_name == "Thuis"
    assert stored.desktop_guid == THUIS
    assert stored.note == "Plan afwerken"
    log = window.log.toPlainText()
    assert "Geparkeerd: Thuis, 1 van 2 vensters dicht" in log
    assert "Niet gesloten (vraagt allicht om op te slaan): * Naamloos - Notepad3" in log


def test_restore_creates_desktop_reopens_and_marks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, nep_omgeving
) -> None:
    app = _app()
    gestart: list[tuple] = []
    monkeypatch.setattr(parking, "launch", lambda command: gestart.append(tuple(command)))
    # reopen_all kreeg launch al als standaard; geef de nep expliciet door.
    echte_reopen = parking.reopen_all
    monkeypatch.setattr(parking, "reopen_all", lambda p: echte_reopen(p, parking.launch))
    path = save_parked(geparkeerd(desktop_name="Project X"))
    manager = NepManager()
    window = DesktopWindow(manager=manager, config_path=tmp_path / "c.json")  # type: ignore[arg-type]

    window._on_parked_clicked()
    lijst = window._parked_dialog
    assert lijst is not None and lijst.parked_list.count() == 1
    lijst.restore_button.click()
    assert pomp_tot(app, lambda: not window._busy and window._restore_dialogs)

    assert manager.gemaakt == ["Project X"]
    assert manager.gewisseld == ["Project X"]
    assert gestart == [("word", "plan")]
    assert path.exists()
    assert len(list_parked()[0].restored_at) == 1
    assert "Teruggehaald: Project X, 1 vensters geopend" in window.log.toPlainText()


def test_restore_reuses_an_existing_desktop(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, nep_omgeving
) -> None:
    app = _app()
    monkeypatch.setattr(parking, "reopen_all", lambda p: ([], []))
    manager = NepManager()
    window = DesktopWindow(manager=manager, config_path=tmp_path / "c.json")  # type: ignore[arg-type]

    save_parked(geparkeerd(desktop_name="Thuis"))
    window._restore(list_parked()[0])
    assert pomp_tot(app, lambda: not window._busy and window._restore_dialogs)
    assert manager.gemaakt == []
    assert manager.gewisseld == ["Thuis"]
