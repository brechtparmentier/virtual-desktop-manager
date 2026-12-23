"""Vensters kiezen op hun preview en samen op een nieuwe desktop zetten."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("PySide6")

from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication

import virtual_desktops_gui as gui
from qt_hulp import pomp_tot
from virtual_desktops import Desktop, DesktopManager
from virtual_desktops_gui import BundleDialog, DesktopWindow
from window_preview import (
    WS_EX_APPWINDOW,
    WS_EX_TOOLWINDOW,
    OpenWindow,
    is_blank,
    is_candidate,
    sort_by_desktop,
)

HIER = "{51EBD6E6-DE64-471E-B7FC-E80E1E634A75}"
DAAR = "{61EBD6E6-DE64-471E-B7FC-E80E1E634A75}"
VENSTERS = [OpenWindow(11, "Brief & nota", HIER), OpenWindow(22, "Mail", DAAR)]


def _app() -> QApplication:
    return QApplication.instance() or QApplication([])


class Runner:
    def __init__(self, output: str) -> None:
        self.output = output
        self.scripts: list[str] = []

    def run(self, script: str) -> str:
        self.scripts.append(script)
        return self.output


def _dialoog() -> BundleDialog:
    _app()
    return BundleDialog(VENSTERS, {HIER: "Allerlei", DAAR: "Mail"}, ["Allerlei"])


def test_bundle_windows_uses_one_script_and_reports_failures() -> None:
    runner = Runner("VDJSON_BEGIN\n[22]\nVDJSON_END")
    assert DesktopManager(runner).bundle_windows([11, 22], "Jan's werk") == [22]
    assert len(runner.scripts) == 1
    assert "'Jan''s werk'" in runner.scripts[0]
    assert "@(11,22)" in runner.scripts[0]


def test_bundle_windows_without_failures() -> None:
    runner = Runner("VDJSON_BEGIN\n[]\nVDJSON_END")
    assert DesktopManager(runner).bundle_windows([11], "Lab") == []


@pytest.mark.parametrize(
    ("kenmerken", "verwacht"),
    [
        ({}, True),
        ({"visible": False}, False),
        ({"title": "  "}, False),
        ({"ex_style": WS_EX_TOOLWINDOW}, False),
        ({"has_owner": True}, False),
        ({"has_owner": True, "ex_style": WS_EX_APPWINDOW}, True),
    ],
)
def test_is_candidate(kenmerken: dict, verwacht: bool) -> None:
    basis = {"visible": True, "title": "Brief", "ex_style": 0, "has_owner": False}
    assert is_candidate(**{**basis, **kenmerken}) is verwacht


def test_current_desktop_comes_first() -> None:
    assert sort_by_desktop(VENSTERS, [HIER, DAAR], DAAR) == VENSTERS[::-1]


def test_blank_image_is_recognised() -> None:
    image = QImage(200, 100, QImage.Format.Format_RGB32)
    image.fill(QColor("black"))
    assert is_blank(image)
    for x in range(100):
        for y in range(100):
            image.setPixelColor(x, y, QColor("white"))
    assert not is_blank(image)


def test_button_needs_a_window_and_a_name() -> None:
    dialog = _dialoog()
    assert not dialog.bundle_button.isEnabled()
    dialog.tiles[0].click()
    assert not dialog.bundle_button.isEnabled()
    dialog.name_edit.setText("Lab")
    assert dialog.bundle_button.isEnabled()
    assert dialog.bundle_button.text() == "Bundelen (1)"
    dialog.tiles[0].click()
    assert not dialog.bundle_button.isEnabled()


def test_existing_name_is_announced() -> None:
    dialog = _dialoog()
    dialog.name_edit.setText("Allerlei")
    assert dialog.bundle_button.text().startswith("Naar bestaande desktop")


def test_tile_shows_choice_desktop_and_ampersand() -> None:
    dialog = _dialoog()
    tile = dialog.tiles[0]
    assert tile.text() == "Brief && nota\nAllerlei"
    tile.click()
    assert tile.text().startswith("✓ ")


def test_dialog_emits_the_chosen_windows() -> None:
    dialog = _dialoog()
    gekozen: list[tuple] = []
    dialog.bundle_requested.connect(lambda hwnds, name: gekozen.append((hwnds, name)))
    for tile in dialog.tiles:
        tile.click()
    dialog.name_edit.setText(" Lab ")
    dialog.bundle_button.click()
    assert gekozen == [([11, 22], "Lab")]


class NepManager:
    def __init__(self) -> None:
        self.gebundeld: list[tuple] = []

    def poll_desktops(self) -> list[Desktop]:
        return [Desktop(0, "Allerlei", True)]

    list_desktops = poll_desktops

    def list_windows(self, **_kwargs) -> list:
        return []

    def bundle_windows(self, hwnds, name) -> list[int]:
        self.gebundeld.append((list(hwnds), name))
        return [22]

    def close(self) -> None:
        pass


def test_whole_flow_from_button_to_log(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = _app()
    beeld = QImage(40, 30, QImage.Format.Format_RGB32)
    beeld.fill(QColor("red"))
    gezien: list[int] = []
    monkeypatch.setattr(gui, "list_open_windows", lambda **_k: list(VENSTERS))
    monkeypatch.setattr(
        gui, "capture_window", lambda hwnd, _size: gezien.append(hwnd) or beeld
    )
    manager = NepManager()
    window = DesktopWindow(manager=manager, config_path=tmp_path / "config.json")  # type: ignore[arg-type]

    window.bundle_button.click()
    assert pomp_tot(app, lambda: window._bundle_dialog is not None and not window._busy)
    assert pomp_tot(app, lambda: len(gezien) == 2)
    dialog = window._bundle_dialog
    assert dialog is not None
    for tile in dialog.tiles:
        tile.click()
    dialog.name_edit.setText("Lab")
    dialog.bundle_button.click()

    assert pomp_tot(app, lambda: "1 van 2 vensters → Lab" in window.log.toPlainText())
    assert manager.gebundeld == [([11, 22], "Lab")]
    assert "niet verplaatst" in window.log.toPlainText()
    assert window._bundle_dialog is None
