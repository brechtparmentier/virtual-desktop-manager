from __future__ import annotations

import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication

import activity_store
from activity_tracker import DEFAULT_INTERVAL, Tracker
from virtual_desktops_gui import ACTIVITY_INTERVAL, DesktopWindow


def _app() -> QApplication:
    existing = QApplication.instance()
    return existing if existing is not None else QApplication([])


def _window(tmp_path: Path) -> DesktopWindow:
    _app()
    return DesktopWindow(config_path=tmp_path / "config.json")


def test_the_test_run_never_writes_to_the_real_activity_folder(tmp_path: Path) -> None:
    # De offscreen-uitweg beschermt hier echte gewerkte uren: zonder die
    # controle zou elke testrun metingen in %APPDATA% bijschrijven.
    window = _window(tmp_path)
    assert window._activity_tracker is None
    assert window._activity_timer is None
    assert not activity_store.activity_dir().exists()


def test_stopping_tracking_is_safe_when_it_never_started(tmp_path: Path) -> None:
    window = _window(tmp_path)
    window._stop_activity_tracking()
    window._activity_tick()


def test_teardown_stops_the_tracking_timer(tmp_path: Path) -> None:
    window = _window(tmp_path)
    window._activity_timer = None
    window._teardown()
    assert window._activity_timer is None


def test_tracking_survives_a_tracker_that_measures_nothing(tmp_path: Path) -> None:
    window = _window(tmp_path)
    window._activity_tracker = Tracker(base=tmp_path, reader=lambda: None)
    window._activity_tick()


def test_the_gui_ticks_at_the_tracker_interval() -> None:
    # Één interval voor meten en rapporteren: de rapportage rekent met de
    # waarde die in elke regel staat, dus die moet uit dezelfde bron komen.
    assert ACTIVITY_INTERVAL == DEFAULT_INTERVAL
