from __future__ import annotations

import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("PySide6")

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QPushButton, QSplitter, QSystemTrayIcon

from virtual_desktops import DEFAULT_DESKTOP_NAMES, Desktop
from virtual_desktops_gui import (
    DesktopRow,
    DesktopSwitcherBar,
    DesktopWindow,
    LayoutChipStrip,
    MoveToDesktopPopup,
    TaskWorker,
    bind_desktop,
)


def _app() -> QApplication:
    existing = QApplication.instance()
    if existing is not None:
        return existing
    return QApplication([])


def test_window_builds(tmp_path: Path) -> None:
    _app()
    window = DesktopWindow(config_path=tmp_path / "config.json")
    assert window.windowTitle() == "Virtuele desktops"
    assert "Nog niets gedaan" in window.summary_label.text()
    assert window.ensure_button.text() == "Werkopstelling zetten"
    assert window.tray_button.text() == "Naar systeemvak"
    assert window.status_chip.text() == "niet geladen"


def test_tray_menu_starts_with_the_version(tmp_path: Path, monkeypatch) -> None:
    _app()
    monkeypatch.setattr("virtual_desktops_gui.version_label", lambda: "9.8.7+ab12cd3")
    window = DesktopWindow(config_path=tmp_path / "config.json")
    # Offscreen is er geen systeemvak, dus het icoon hangen we er zelf aan.
    window._tray = QSystemTrayIcon(window)
    window._rebuild_tray_menu()
    actions = window._tray.contextMenu().actions()
    assert actions[0].text() == "Versie 9.8.7+ab12cd3"
    assert not actions[0].isEnabled()
    assert actions[1].isSeparator()
    assert actions[2].text() == "Tonen"
    assert actions[-1].text() == "Afsluiten"


def test_layout_list_starts_with_defaults(tmp_path: Path) -> None:
    _app()
    window = DesktopWindow(config_path=tmp_path / "config.json")
    names = [
        window.layout_list.item(index).text()
        for index in range(window.layout_list.count())
    ]
    assert names == DEFAULT_DESKTOP_NAMES


def test_move_popup_has_dutch_create_field() -> None:
    _app()
    popup = MoveToDesktopPopup(
        "Notepad",
        [
            Desktop(0, "Allerlei", True),
            Desktop(1, "Mail", False),
        ],
    )
    assert popup.name_edit.placeholderText() == "Nieuwe desktop…"
    assert popup.create_button.text() == "Maken en naartoe"
    assert not popup.create_button.isEnabled()
    popup.name_edit.setText("Lab")
    assert popup.create_button.isEnabled()
    popup.name_edit.setText("   ")
    assert not popup.create_button.isEnabled()


def test_bind_desktop_ignores_clicked_checked_flag() -> None:
    desktop = Desktop(0, "Allerlei", True)
    received: list[Desktop] = []
    bound = bind_desktop(received.append, desktop)
    bound(False)
    bound(True)
    bound()
    assert received == [desktop, desktop, desktop]


def test_desktop_row_action_buttons_do_not_pass_clicked_bool() -> None:
    _app()
    desktop = Desktop(1, "Mail", False)
    switched: list[object] = []
    renamed: list[object] = []
    removed: list[object] = []

    row = DesktopRow(
        desktop,
        selected=False,
        on_select=lambda: None,
        on_switch=lambda *args: switched.append(args),
        on_rename=lambda *args: renamed.append(args),
        on_remove=lambda *args: removed.append(args),
    )
    button = next(
        child for child in row.findChildren(QPushButton) if child.text() == "Springen"
    )
    button.click()
    assert switched == [()]
    # Hernoemen en verwijderen staan in het menu achter "Meer".
    row.rename_action.trigger()
    row.remove_action.trigger()
    assert renamed == [()]
    assert removed == [()]


def test_switcher_bar_builds_chips_offscreen() -> None:
    _app()
    bar = DesktopSwitcherBar()
    bar.set_desktops(
        [
            Desktop(0, "Allerlei", True),
            Desktop(1, "Mail", False),
        ]
    )
    chips = [
        button
        for button in bar.findChildren(QPushButton)
        if button.objectName().startswith("switcherChip")
    ]
    labels = [chip.text() for chip in chips]
    assert labels == ["Allerlei", "Mail"]
    current = next(
        chip for chip in chips if chip.objectName() == "switcherChipCurrent"
    )
    assert current.text() == "Allerlei"


def test_switcher_chip_click_emits_desktop_not_bool() -> None:
    _app()
    mail = Desktop(1, "Mail", False)
    bar = DesktopSwitcherBar()
    bar.set_desktops([Desktop(0, "Allerlei", True), mail])
    seen: list[object] = []
    bar.desktop_chosen.connect(seen.append)
    chip = next(
        button for button in bar.findChildren(QPushButton) if button.text() == "Mail"
    )
    chip.click()
    assert seen == [mail]


def test_switcher_close_hides_without_quitting() -> None:
    app = _app()
    bar = DesktopSwitcherBar()
    bar.show()
    hidden: list[bool] = []
    bar.closed_by_user.connect(lambda: hidden.append(True))
    bar.close()
    assert hidden == [True]
    assert not bar.isVisible()
    assert QApplication.instance() is app


def test_window_has_switcher_toggle(tmp_path: Path) -> None:
    _app()
    window = DesktopWindow(config_path=tmp_path / "config.json")
    assert window._switcher is not None
    assert "Switcher" in window.switcher_button.text()


def test_layout_chip_strip_renders_names() -> None:
    _app()
    strip = LayoutChipStrip()
    strip.set_names(["Allerlei", "Mail"])
    chips = strip.findChildren(QPushButton)
    assert [chip.text() for chip in chips] == ["Allerlei", "Mail"]


def test_layout_chip_strip_emits_selected_index() -> None:
    _app()
    strip = LayoutChipStrip()
    strip.set_names(["Allerlei", "Mail"])
    seen: list[int] = []
    strip.name_selected.connect(seen.append)
    mail = next(chip for chip in strip.findChildren(QPushButton) if chip.text() == "Mail")
    mail.click()
    assert seen == [1]


def test_window_minimum_size_fits_two_columns(tmp_path: Path) -> None:
    _app()
    window = DesktopWindow(config_path=tmp_path / "config.json")
    minimum = window.minimumSize()
    assert minimum.width() >= 900
    assert minimum.height() >= 640


def test_desktops_and_windows_sit_side_by_side(tmp_path: Path) -> None:
    _app()
    window = DesktopWindow(config_path=tmp_path / "config.json")
    horizontal = [
        splitter
        for splitter in window.findChildren(QSplitter)
        if splitter.orientation() == Qt.Orientation.Horizontal
    ]
    assert horizontal, "desktops and vensters should share a horizontal splitter"
    panes = [horizontal[0].widget(index) for index in range(horizontal[0].count())]
    windows_pane = next(
        pane
        for pane in panes
        if pane is window.window_list or pane.isAncestorOf(window.window_list)
    )
    desktops_pane = next(
        pane
        for pane in panes
        if pane is window.new_button or pane.isAncestorOf(window.new_button)
    )
    assert windows_pane is not desktops_pane


def test_layout_names_render_as_wrap_chips(tmp_path: Path) -> None:
    _app()
    window = DesktopWindow(config_path=tmp_path / "config.json")
    chips = [
        button
        for button in window.findChildren(QPushButton)
        if button.objectName() in {"layoutChip", "layoutChipSelected"}
    ]
    assert [chip.text() for chip in chips] == DEFAULT_DESKTOP_NAMES


def test_add_layout_name_creates_chip(tmp_path: Path) -> None:
    _app()
    window = DesktopWindow(config_path=tmp_path / "config.json")
    window.layout_edit.setText("Lab")
    window._add_layout_name()
    chips = [
        button
        for button in window.findChildren(QPushButton)
        if button.objectName() in {"layoutChip", "layoutChipSelected"}
    ]
    assert [chip.text() for chip in chips] == [*DEFAULT_DESKTOP_NAMES, "Lab"]


def test_remove_layout_name_removes_chip(tmp_path: Path) -> None:
    _app()
    window = DesktopWindow(config_path=tmp_path / "config.json")
    window.layout_list.setCurrentRow(0)
    window._remove_layout_name()
    chips = [
        button
        for button in window.findChildren(QPushButton)
        if button.objectName() in {"layoutChip", "layoutChipSelected"}
    ]
    assert [chip.text() for chip in chips] == DEFAULT_DESKTOP_NAMES[1:]


def test_log_stays_compact(tmp_path: Path) -> None:
    _app()
    window = DesktopWindow(config_path=tmp_path / "config.json")
    assert window.log.maximumHeight() <= 64
    window._append_log("FOUT: iets ging mis")
    assert "FOUT: iets ging mis" in window.log.toPlainText()


def test_run_task_while_busy_is_noop(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _app()
    window = DesktopWindow(config_path=tmp_path / "config.json")
    starts: list[object] = []
    monkeypatch.setattr(TaskWorker, "start", lambda self: starts.append(self))
    window._set_busy(True)
    window._run_task(lambda: 1, lambda _result: None)
    assert starts == []
    assert window._worker is None


def test_poll_desktops_skips_when_busy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _app()
    window = DesktopWindow(config_path=tmp_path / "config.json")
    assert window._switcher is not None
    window._switcher.show()
    starts: list[object] = []
    monkeypatch.setattr(TaskWorker, "start", lambda self: starts.append(self))
    window._set_busy(True)
    window._poll_desktops()
    assert starts == []
    assert window._switcher_poll_worker is None


def test_poll_desktops_does_not_start_second_worker(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _app()
    window = DesktopWindow(config_path=tmp_path / "config.json")
    assert window._switcher is not None
    window._switcher.show()
    starts: list[object] = []
    monkeypatch.setattr(TaskWorker, "start", lambda self: starts.append(self))
    window._poll_desktops()
    assert len(starts) == 1
    assert window._switcher_poll_worker is starts[0]
    window._poll_desktops()
    assert len(starts) == 1


def test_background_work_does_not_block_a_user_action(tmp_path: Path) -> None:
    """De kern van de starvation-bug: poll en pin mochten klikken tegenhouden."""
    _app()
    window = DesktopWindow(config_path=tmp_path / "config.json")

    assert not window._user_task_in_flight()

    # Doe alsof de achtergrondtaken lopen.
    window._switcher_poll_worker = object()  # type: ignore[assignment]
    window._switcher_pin_worker = object()  # type: ignore[assignment]

    assert window._task_in_flight(), "achtergrondwerk moet nieuw achtergrondwerk uitstellen"
    assert not window._user_task_in_flight(), "maar mag een klik niet tegenhouden"

    uitgevoerd: list[str] = []
    window._run_task(lambda: uitgevoerd.append("gedraaid"), lambda _r: None)
    assert window._worker is not None, "de gebruikersactie moet gestart zijn"

    window._worker = None
    window._set_busy(False)
    window._switcher_poll_worker = None
    window._switcher_pin_worker = None


def test_a_second_user_action_is_refused_and_says_so(tmp_path: Path) -> None:
    _app()
    window = DesktopWindow(config_path=tmp_path / "config.json")
    window._busy = True

    window._run_task(lambda: None, lambda _r: None)

    assert "overgeslagen" in window.log.toPlainText()
    window._busy = False


def test_the_switcher_is_owned_and_not_a_tool_window(tmp_path: Path) -> None:
    """WS_EX_TOOLWINDOW ontneemt het venster zijn ApplicationView.

    Zonder die view geeft Pin-Window TYPE_E_ELEMENTNOTFOUND. Een gewoon
    venster met een eigenaar blijft even goed uit de taakbalk.
    """
    from PySide6.QtCore import Qt

    _app()
    window = DesktopWindow(config_path=tmp_path / "config.json")
    bar = window._switcher
    assert bar is not None
    soort = bar.windowFlags() & Qt.WindowType.WindowType_Mask
    assert soort != Qt.WindowType.Tool, "Qt.Tool maakt vastpinnen onmogelijk"
    assert soort == Qt.WindowType.Window
    # De eigenaar houdt de switcher uit taakbalk en Alt+Tab.
    assert bar.parent() is window
    assert bar.windowFlags() & Qt.WindowType.FramelessWindowHint
    assert bar.windowFlags() & Qt.WindowType.WindowStaysOnTopHint


def test_an_unpinnable_switcher_is_not_retried(tmp_path: Path, monkeypatch) -> None:
    """Een venster dat Windows niet kan vastpinnen, wordt niet herhaald
    geprobeerd: dat verhongerde de gebruikersacties."""
    _app()
    window = DesktopWindow(config_path=tmp_path / "config.json")
    assert window._switcher_unpinnable == set()

    # _pin_switcher slaat zichzelf over onder offscreen; die poort openzetten
    # zodat de eigenlijke logica getest wordt in plaats van de early-return.
    monkeypatch.setenv("QT_QPA_PLATFORM", "windows")

    class _NepSwitcher:
        def __init__(self) -> None:
            self.gevraagd = 0

        def winId(self) -> int:
            self.gevraagd += 1
            return 4242

        def isVisible(self) -> bool:
            return True

    nep = _NepSwitcher()
    window._switcher = nep  # type: ignore[assignment]
    # Niet echt vastpinnen: dat startte een echte PowerShell, waarvan de duur
    # (wel of geen module, warme of koude start) bepaalde of de testrun hierna
    # crashte. Op CI ontbreekt de module helemaal.
    monkeypatch.setattr(window._manager, "pin_window", lambda _hwnd: None)

    window._switcher_unpinnable.add(4242)
    window._pin_switcher()
    assert window._switcher_pin_worker is None, "bekend onpinbaar venster: geen nieuwe poging"
    assert nep.gevraagd == 1, "het handle moet wél opgevraagd zijn"

    # Een ander handle mag nog wel geprobeerd worden.
    window._switcher_unpinnable.clear()
    window._pin_switcher()
    assert window._switcher_pin_worker is not None, "onbekend venster: wel proberen"

    # Het opruimen (wachtrij uitpompen, poort terug op offscreen) doet de
    # fixture ruim_vensters_op, ook als een assert hierboven faalt.
    assert window._switcher_pin_worker.wait(3000), "de pin-thread moet klaar zijn"
    window._switcher = None
