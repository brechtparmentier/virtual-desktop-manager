"""Alles verzamelen: vensters naar één desktop en één scherm, lege desktops dicht."""

from __future__ import annotations

import os
import shutil
import uuid
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("PySide6")

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox

import gather
import screens
import virtual_desktops_gui as gui
from qt_hulp import pomp_tot
from screens import Monitor
from virtual_desktops import Desktop, DesktopManager, PowerShellRunner
from virtual_desktops_gui import DesktopWindow, GatherDialog
from window_preview import OpenWindow

HIER = "{51EBD6E6-DE64-471E-B7FC-E80E1E634A75}"
DAAR = "{61EBD6E6-DE64-471E-B7FC-E80E1E634A75}"
LEEG = "{71EBD6E6-DE64-471E-B7FC-E80E1E634A75}"
LINKS = Monitor("\\\\.\\DISPLAY1", (0, 0, 1920, 1080), (0, 0, 1920, 1040), True)
RECHTS = Monitor(
    "\\\\.\\DISPLAY2", (1920, -200, 4480, 1240), (1920, -200, 4480, 1200), False
)


def _app() -> QApplication:
    return QApplication.instance() or QApplication([])


class Runner:
    def __init__(self, output: str) -> None:
        self.output = output
        self.scripts: list[str] = []

    def run(self, script: str) -> str:
        self.scripts.append(script)
        return self.output


# --- DesktopManager -------------------------------------------------------


def test_gather_windows_moves_to_current_desktop_in_one_script() -> None:
    runner = Runner("VDJSON_BEGIN\n[22]\nVDJSON_END")
    assert DesktopManager(runner).gather_windows([11, 22]) == [22]
    assert len(runner.scripts) == 1
    assert "Get-CurrentDesktop" in runner.scripts[0]
    assert "@(11,22)" in runner.scripts[0]


def test_gather_windows_without_windows_runs_nothing() -> None:
    runner = Runner("")
    assert DesktopManager(runner).gather_windows([]) == []
    assert runner.scripts == []


class NepWindows:
    """Draait het echte script, met nepversies van alles wat Windows raakt."""

    needs_prelude = False

    def __init__(self, editie: str, *, orde, huidig, aantal=None, hier=None) -> None:
        self._runner = PowerShellRunner(editie)
        ids = b"".join(uuid.UUID(guid).bytes_le for guid in orde)
        nu = uuid.UUID(huidig).bytes_le
        aantal = len(orde) if aantal is None else aantal
        hier = orde.index(huidig) if hier is None else hier
        self._nep = f"""
$ErrorActionPreference = 'Stop'
$global:weg = @()
function Get-ItemProperty {{ [pscustomobject]@{{
    VirtualDesktopIDs = [byte[]]@({",".join(map(str, ids))})
    CurrentVirtualDesktop = [byte[]]@({",".join(map(str, nu))}) }} }}
function Get-DesktopCount {{ {aantal} }}
function Get-CurrentDesktop {{ 'hier' }}
function Get-DesktopIndex($Desktop) {{ {hier} }}
function Get-Desktop($Index) {{ $Index }}
function Remove-Desktop($Desktop) {{ $global:weg += $Desktop }}
"""
        self.verwijderd: list[int] = []

    def run(self, script: str) -> str:
        uitvoer = self._runner.run(
            self._nep + script + "\nWrite-Output ('WEG:' + ($global:weg -join ','))\n"
        )
        weg = uitvoer.split("WEG:")[1].strip()
        self.verwijderd = [int(nummer) for nummer in weg.split(",") if nummer]
        return uitvoer


@pytest.fixture(params=["powershell.exe", "pwsh.exe"])
def editie(request) -> str:
    if shutil.which(request.param) is None:
        pytest.skip(f"{request.param} staat hier niet")
    return request.param


def test_remove_desktops_looks_up_numbers_and_goes_from_back_to_front(editie) -> None:
    nep = NepWindows(editie, orde=[HIER, DAAR, LEEG], huidig=HIER)
    onbekend = "{DDDDDDDD-0000-0000-0000-000000000009}"
    mislukt = DesktopManager(nep).remove_desktops([DAAR, LEEG.lower(), onbekend])
    assert nep.verwijderd == [2, 1]
    assert mislukt == [onbekend]


def test_remove_desktops_spares_the_current_one_unless_asked(editie) -> None:
    nep = NepWindows(editie, orde=[HIER, DAAR], huidig=DAAR)
    assert DesktopManager(nep).remove_desktops([DAAR]) == [DAAR]
    assert nep.verwijderd == []
    assert DesktopManager(nep).remove_desktops([DAAR], spare_current=False) == []
    assert nep.verwijderd == [1]


@pytest.mark.parametrize("afwijking", [{"aantal": 4}, {"hier": 1}])
def test_remove_desktops_does_nothing_when_windows_contradicts_itself(
    editie, afwijking
) -> None:
    nep = NepWindows(editie, orde=[HIER, DAAR, LEEG], huidig=HIER, **afwijking)
    assert DesktopManager(nep).remove_desktops([LEEG]) == [LEEG]
    assert nep.verwijderd == []


def test_remove_desktops_without_desktops_runs_nothing() -> None:
    runner = Runner("")
    assert DesktopManager(runner).remove_desktops([]) == []
    assert runner.scripts == []


# --- schermen -------------------------------------------------------------


def test_fit_rect_keeps_place_relative_to_work_area() -> None:
    assert screens.fit_rect((100, 50, 900, 650), LINKS.work, RECHTS.work) == (
        2020,
        -150,
        2820,
        450,
    )


def test_fit_rect_shrinks_and_pushes_back_inside() -> None:
    klein = (0, 0, 1280, 720)
    assert screens.fit_rect((1000, 500, 3000, 1500), LINKS.work, klein) == (
        0,
        0,
        1280,
        720,
    )
    assert screens.fit_rect((1500, 800, 1900, 1000), LINKS.work, klein) == (
        880,
        520,
        1280,
        720,
    )


def test_monitor_at_uses_centre_then_nearest() -> None:
    monitors = [LINKS, RECHTS]
    assert screens.monitor_at(monitors, (2000, 0, 2400, 400)) == RECHTS
    assert screens.monitor_at(monitors, (-900, 100, -100, 500)) == LINKS


def test_workspace_offset_follows_taskbar_left() -> None:
    assert screens.workspace_offset((48, 0, 1920, 1080), (0, 0, 1920, 1080)) == (
        48,
        0,
    )


def test_show_command_keeps_state_without_activating() -> None:
    assert screens.placement_show_command(screens.SW_SHOWMAXIMIZED) == 3
    assert (
        screens.placement_show_command(screens.SW_SHOWMINIMIZED)
        == screens.SW_SHOWMINNOACTIVE
    )
    assert (
        screens.placement_show_command(screens.SW_SHOWNORMAL)
        == screens.SW_SHOWNOACTIVATE
    )


def test_default_monitor_is_where_the_app_is_else_primary() -> None:
    monitors = screens.sort_monitors([RECHTS, LINKS])
    assert monitors == [LINKS, RECHTS]
    assert screens.default_monitor_index(monitors, RECHTS) == 1
    assert screens.default_monitor_index(monitors, None) == 0


def test_describe_monitor() -> None:
    assert (
        screens.describe_monitor(2, RECHTS, here=True)
        == "Scherm 2 · 2560 × 1440 · hier staat de app"
    )
    assert screens.describe_monitor(1, LINKS) == "Scherm 1 · 1920 × 1080 · hoofdscherm"


def test_same_monitor_uses_device_not_coordinates() -> None:
    geschaald = Monitor(LINKS.device, (0, 0, 1280, 720), (0, 0, 1280, 693), True)
    assert screens.same_monitor(LINKS, geschaald)
    assert not screens.same_monitor(LINKS, RECHTS)
    assert not screens.same_monitor(LINKS, None)


def test_list_monitors_finds_at_least_one_screen() -> None:
    assert screens.list_monitors()


# --- het verzamelen zelf --------------------------------------------------


class Wereld:
    """Nepversie van Windows: wie staat waar, en wat er gebeurde."""

    def __init__(
        self, weigert_desktop=(), weigert_scherm=(), springt_terug=(), beheerder=()
    ) -> None:
        self.vensters = [
            OpenWindow(11, "Brief", HIER),
            OpenWindow(22, "Mail", DAAR),
            OpenWindow(33, "Beheer", DAAR),
            OpenWindow(44, "Al goed", HIER),
        ]
        self.order = [HIER, DAAR, LEEG]
        self.weigert_desktop = set(weigert_desktop)
        self.weigert_scherm = set(weigert_scherm)
        self.springt_terug = set(springt_terug)
        self.beheerder = set(beheerder)
        self.op_doel = {44}
        self.pogingen: list[int] = []
        self.verwijderd: list[str] = []
        self.huidig: str | None = HIER
        self.gewacht = 0

    def naar_huidige(self, hwnds: list[int]) -> list[int]:
        mislukt = [hwnd for hwnd in hwnds if hwnd in self.weigert_desktop]
        self.vensters = [
            OpenWindow(item.hwnd, item.title, HIER)
            if item.hwnd in hwnds and item.hwnd not in mislukt
            else item
            for item in self.vensters
        ]
        return mislukt

    def naar_scherm(self, hwnd: int, _doel, _alle) -> str:
        self.pogingen.append(hwnd)
        if hwnd in self.beheerder:
            return "draait als beheerder"
        if hwnd in self.op_doel:
            return screens.ALREADY
        if hwnd in self.weigert_scherm:
            return "Windows weigert (fout 5)"
        if hwnd not in self.springt_terug:
            self.op_doel.add(hwnd)
        return screens.MOVED

    def verwijder(self, guids: list[str]) -> list[str]:
        self.verwijderd.extend(guids)
        return []

    def verzamel(self, sluiten: bool) -> gather.GatherResult:
        return gather.gather_all(
            target=RECHTS,
            close_empty=sluiten,
            list_windows=lambda: list(self.vensters),
            desktop_order=lambda: list(self.order),
            current_desktop=lambda: self.huidig,
            move_to_current=self.naar_huidige,
            monitors=[LINKS, RECHTS],
            move_to_monitor=self.naar_scherm,
            on_target=lambda hwnd, _doel: hwnd in self.op_doel,
            remove_desktops=self.verwijder,
            sleep=self._wacht,
        )

    def _wacht(self, _seconden: float) -> None:
        self.gewacht += 1


def test_everything_comes_here_and_on_the_screen() -> None:
    wereld = Wereld()
    resultaat = wereld.verzamel(sluiten=False)
    assert {item.desktop_guid for item in wereld.vensters} == {HIER}
    assert wereld.op_doel == {11, 22, 33, 44}
    assert wereld.verwijderd == []
    assert wereld.gewacht >= 1
    assert gather.summary_lines(resultaat, "Scherm 2") == [
        "Verzameld op Scherm 2: 3 verplaatst, 1 stonden er al, 0 niet"
    ]


def test_only_empty_desktops_are_closed() -> None:
    wereld = Wereld(weigert_desktop={33})
    resultaat = wereld.verzamel(sluiten=True)
    # DAAR heeft nog Beheer: die blijft. Alleen LEEG gaat dicht.
    assert wereld.verwijderd == [LEEG]
    assert 33 not in wereld.pogingen
    lijnen = gather.summary_lines(resultaat, "Scherm 2")
    assert "FOUT: niet naar deze desktop: Beheer" in lijnen
    assert "Lege desktops gesloten: 1" in lijnen
    assert "1 desktops blijven open: daar staat nog een venster" in lijnen


def test_refusal_gets_one_retry_and_a_reason() -> None:
    wereld = Wereld(weigert_scherm={22})
    resultaat = wereld.verzamel(sluiten=True)
    assert wereld.pogingen.count(22) == 2
    assert wereld.verwijderd == [DAAR, LEEG]
    assert [(item.title, reden) for item, reden in resultaat.screen_failed] == [
        ("Mail", "Windows weigert (fout 5)")
    ]


def test_window_that_jumps_back_is_not_counted_as_moved() -> None:
    wereld = Wereld(springt_terug={11})
    resultaat = wereld.verzamel(sluiten=False)
    assert resultaat.moved == 2
    assert [(item.title, reden) for item, reden in resultaat.screen_failed] == [
        ("Brief", "sprong terug naar zijn oude scherm")
    ]
    assert (
        "FOUT: niet naar het scherm: Brief (sprong terug naar zijn oude scherm)"
        in gather.summary_lines(resultaat, "Scherm 2")
    )


def test_admin_window_is_reported_without_retry() -> None:
    wereld = Wereld(beheerder={11})
    resultaat = wereld.verzamel(sluiten=False)
    assert wereld.pogingen.count(11) == 1
    assert [reden for _item, reden in resultaat.screen_failed] == [
        "draait als beheerder"
    ]


def test_empty_desktops_skips_current() -> None:
    assert gather.empty_desktops([HIER, DAAR, LEEG], HIER.lower(), {DAAR}) == [LEEG]


@pytest.mark.parametrize("huidig", [None, "{DDDDDDDD-0000-0000-0000-000000000009}"])
def test_no_desktop_closes_when_the_current_one_is_unknown(huidig) -> None:
    wereld = Wereld()
    wereld.huidig = huidig
    resultaat = wereld.verzamel(sluiten=True)
    assert wereld.verwijderd == []
    assert resultaat.close_skipped
    assert any("niet zeker" in lijn for lijn in gather.summary_lines(resultaat, "Scherm 2"))
    assert "niet zeker" in gather.explanation(resultaat)


# --- het venster ----------------------------------------------------------


def test_dialog_defaults_and_emits_choice(monkeypatch: pytest.MonkeyPatch) -> None:
    _app()
    dialog = GatherDialog(["Scherm 1", "Scherm 2"], 1, 2)
    assert dialog.screen_buttons[1].isChecked()
    assert not dialog.close_check.isChecked()
    gekozen: list[tuple] = []
    dialog.gather_requested.connect(lambda i, c: gekozen.append((i, c)))
    dialog.gather_button.click()
    assert gekozen == [(1, False)]


def test_closing_desktops_asks_first(monkeypatch: pytest.MonkeyPatch) -> None:
    _app()
    vragen: list[str] = []

    def antwoord(_parent, _title, text, *args, **kwargs):
        vragen.append(text)
        return QMessageBox.StandardButton.No

    monkeypatch.setattr(QMessageBox, "question", antwoord)
    dialog = GatherDialog(["Scherm 1"], 0, 4)
    gekozen: list[tuple] = []
    dialog.gather_requested.connect(lambda i, c: gekozen.append((i, c)))
    dialog.close_check.setChecked(True)
    dialog.gather_button.click()
    assert gekozen == []
    assert "4 extra desktops" in vragen[0]

    monkeypatch.setattr(
        QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.Yes
    )
    dialog.gather_button.click()
    assert gekozen == [(0, True)]


def test_single_desktop_cannot_close_anything() -> None:
    _app()
    dialog = GatherDialog(["Scherm 1"], 0, 0)
    assert not dialog.close_check.isEnabled()


class NepManager:
    def __init__(self) -> None:
        self.verzameld: list[list[int]] = []

    def poll_desktops(self) -> list[Desktop]:
        return [Desktop(0, "Allerlei", True), Desktop(1, "Mail", False)]

    list_desktops = poll_desktops

    def list_windows(self, **_kwargs) -> list:
        return []

    def gather_windows(self, hwnds) -> list[int]:
        self.verzameld.append(list(hwnds))
        return []

    def remove_desktops(self, guids, **_kwargs) -> list[str]:
        return []

    def close(self) -> None:
        pass


def test_whole_flow_from_button_to_log(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = _app()
    import activity_capture

    monkeypatch.setattr(activity_capture, "current_desktop_guid", lambda: HIER)
    monkeypatch.setattr(activity_capture, "desktop_order", lambda: [HIER, DAAR])
    monkeypatch.setattr(
        gui,
        "list_open_windows",
        lambda **_k: [OpenWindow(11, "Brief", HIER), OpenWindow(22, "Mail", DAAR)],
    )
    monkeypatch.setattr(screens, "list_monitors", lambda: [LINKS, RECHTS])
    monkeypatch.setattr(screens, "monitor_of_window", lambda _hwnd: LINKS)
    geplaatst: list[tuple] = []
    monkeypatch.setattr(
        screens,
        "move_to_monitor",
        lambda hwnd, doel, _alle: geplaatst.append((hwnd, doel)) or screens.MOVED,
    )
    monkeypatch.setattr(screens, "on_monitor", lambda _hwnd, _doel: True)
    monkeypatch.setattr(gui.time, "sleep", lambda _s: None)
    manager = NepManager()
    window = DesktopWindow(manager=manager, config_path=tmp_path / "config.json")  # type: ignore[arg-type]
    monkeypatch.setattr(window, "_closable", lambda: [])
    window._desktops = manager.poll_desktops()

    window.gather_button.click()
    dialog = window._gather_dialog
    assert dialog is not None
    assert dialog.screen_buttons[0].isChecked()
    dialog.screen_buttons[1].setChecked(True)
    dialog.gather_button.click()

    assert pomp_tot(app, lambda: "2 verplaatst" in window.log.toPlainText())
    assert manager.verzameld == [[22]]
    # Beide vensters, en daarna het hoofdvenster van de app zelf.
    assert geplaatst[:2] == [(11, RECHTS), (22, RECHTS)]
    assert geplaatst[2] == (int(window.winId()), RECHTS)
    assert window._gather_dialog is None


# --- uitleg en opruimen ---------------------------------------------------

import cleanup
from process_info import ProcessEntry
from virtual_desktops_gui import CleanupDialog


def test_explanation_names_admin_windows_and_what_to_do() -> None:
    resultaat = gather.GatherResult(
        total=3,
        screen_failed=[
            (OpenWindow(1, "PowerShell (Admin)", HIER), screens.ADMIN_REASON),
            (OpenWindow(2, "Brief", HIER), gather.JUMPED_REASON),
        ],
        desktop_failed=[OpenWindow(3, "Mail", DAAR)],
    )
    uitleg = gather.explanation(resultaat)
    assert "Draait als beheerder: PowerShell (Admin)." in uitleg
    assert "Sleep het zelf" in uitleg
    assert "Sprong terug: Brief." in uitleg
    assert "Niet naar deze desktop: Mail." in uitleg


TABEL = {
    10: ProcessEntry(10, 1, "chrome.exe"),
    20: ProcessEntry(20, 1, "WindowsTerminal.exe"),
    21: ProcessEntry(21, 20, "pwsh.exe"),
    30: ProcessEntry(30, 1, "KeePassXC.exe"),
    40: ProcessEntry(40, 1, "explorer.exe"),
    50: ProcessEntry(50, 1, "VirtueleDesktops.exe"),
}
PADEN = {40: r"C:\Windows\explorer.exe"}


def test_closable_skips_protected_hosts_windows_parts_and_self() -> None:
    vensters = [
        OpenWindow(1, "Chrome", HIER),
        OpenWindow(2, "Terminal", HIER),
        OpenWindow(3, "KeePassXC", HIER),
        OpenWindow(4, "Verkenner", HIER),
        OpenWindow(5, "Wij zelf", HIER),
        OpenWindow(6, "Onbekend", HIER),
    ]
    pids = {1: 10, 2: 20, 3: 30, 4: 40, 5: 50, 6: 0}
    gevonden = cleanup.closable_windows(
        vensters,
        pid_of=pids.__getitem__,
        table=TABEL,
        path_of=lambda pid: PADEN.get(pid, rf"C:\Programma's\{pid}.exe"),
        own_pid=50,
    )
    assert [(item.window.title, item.app, item.pid) for item in gevonden] == [
        ("Chrome", "chrome", 10)
    ]


def test_cleanup_dialog_emits_chosen_windows() -> None:
    _app()
    dialog = CleanupDialog(
        [
            cleanup.ClosableWindow(OpenWindow(1, "Chrome", HIER), "chrome", 10),
            cleanup.ClosableWindow(OpenWindow(2, "Word", HIER), "winword", 20),
        ]
    )
    assert not dialog.close_button.isEnabled()
    gekozen: list = []
    dialog.close_requested.connect(gekozen.append)
    dialog.tiles[1].click()
    assert dialog.close_button.text() == "Sluiten (1)"
    dialog.close_button.click()
    assert gekozen == [{2: 20}]


def test_enter_in_the_cleanup_dialog_never_closes() -> None:
    app = _app()
    dialog = CleanupDialog(
        [cleanup.ClosableWindow(OpenWindow(1, "Chrome", HIER), "chrome", 10)]
    )
    gekozen: list = []
    dialog.close_requested.connect(gekozen.append)
    dialog.show()
    app.processEvents()
    dialog.tiles[0].click()
    dialog.tiles[0].setFocus()
    QTest.keyClick(dialog.tiles[0], Qt.Key.Key_Return)
    app.processEvents()
    assert gekozen == []
    assert dialog.isVisible()


def test_removing_one_desktop_uses_its_guid_not_a_stale_number(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = _app()
    import activity_capture

    orde = [HIER, DAAR]
    monkeypatch.setattr(activity_capture, "desktop_order", lambda: list(orde))
    monkeypatch.setattr(activity_capture, "desktop_names", lambda: {DAAR: "Mail"})

    def ja(*_a, **_k):
        orde.insert(0, LEEG)  # terwijl de vraag openstaat, schuiven de nummers op
        return QMessageBox.StandardButton.Yes

    monkeypatch.setattr(QMessageBox, "question", ja)
    manager = NepManager()
    weg: list = []
    monkeypatch.setattr(
        manager, "remove_desktops", lambda guids, **k: weg.append((guids, k)) or []
    )
    window = DesktopWindow(manager=manager, config_path=tmp_path / "c.json")  # type: ignore[arg-type]
    window._remove_desktop(Desktop(1, "Mail", False))
    assert pomp_tot(app, lambda: bool(weg) and not window._busy)
    assert weg == [([DAAR], {"spare_current": False})]

    # Nu staat op nummer 1 een andere desktop: dan vragen we zelfs niets.
    window._remove_desktop(Desktop(1, "Mail", False))
    assert len(weg) == 1
    assert "de lijst klopt niet meer" in window.log.toPlainText()


def test_chip_with_detail_opens_explanation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _app()
    getoond: list[str] = []
    monkeypatch.setattr(
        QMessageBox, "information", lambda _p, _t, tekst, *a, **k: getoond.append(tekst)
    )
    window = DesktopWindow(manager=NepManager(), config_path=tmp_path / "c.json")  # type: ignore[arg-type]
    window._set_chip("niet alles verplaatst", warn=True, detail="Uitleg hier")
    window.status_chip.clicked.emit()
    assert getoond == ["Uitleg hier"]
    window._set_chip("Allerlei")
    assert window.status_chip.detail == ""


def test_after_gathering_the_cleanup_cards_open_and_close_like_the_cross(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = _app()
    import activity_capture

    monkeypatch.setattr(activity_capture, "current_desktop_guid", lambda: HIER)
    monkeypatch.setattr(activity_capture, "desktop_order", lambda: [HIER])
    monkeypatch.setattr(
        gui, "list_open_windows", lambda **_k: [OpenWindow(11, "Brief", HIER)]
    )
    monkeypatch.setattr(gui, "capture_window", lambda *_a: None)
    monkeypatch.setattr(gui, "window_icon", lambda *_a: None)
    monkeypatch.setattr(screens, "list_monitors", lambda: [LINKS, RECHTS])
    monkeypatch.setattr(screens, "monitor_of_window", lambda _hwnd: LINKS)
    monkeypatch.setattr(screens, "move_to_monitor", lambda *_a: screens.ALREADY)
    monkeypatch.setattr(screens, "on_monitor", lambda *_a: True)
    monkeypatch.setattr(gui.time, "sleep", lambda _s: None)
    gesloten: list = []
    monkeypatch.setattr(gui, "close_windows", lambda windows: gesloten.append(windows) or [])
    window = DesktopWindow(manager=NepManager(), config_path=tmp_path / "c.json")  # type: ignore[arg-type]
    monkeypatch.setattr(
        window,
        "_closable",
        lambda: [cleanup.ClosableWindow(OpenWindow(11, "Brief", HIER), "winword", 7)],
    )

    window.gather_button.click()
    assert window._gather_dialog is not None
    window._gather_dialog.gather_button.click()
    assert pomp_tot(app, lambda: window._cleanup_dialog is not None)
    window._cleanup_dialog.tiles[0].click()
    window._cleanup_dialog.close_button.click()
    assert pomp_tot(app, lambda: "Opruimen: 1 van 1 vensters dicht" in window.log.toPlainText())
    assert gesloten == [{11: 7}]
    assert window._cleanup_dialog is None
