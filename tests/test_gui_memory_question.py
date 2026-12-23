"""Het venster "mag dit dicht?" en de weg van de minuuttik ernaartoe."""

from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication

import activity_store
import opruimen
from opruimen import Candidate, Survey
from qt_hulp import pomp_tot
from virtual_desktops_gui import DesktopWindow, MemoryQuestion, candidate_line

NU = datetime(2026, 12, 21, 15, 0, tzinfo=timezone(timedelta(hours=1)))
GB = 1024**3
MAIL = "{AAAAAAAA-0000-0000-0000-000000000001}"


def _app() -> QApplication:
    return QApplication.instance() or QApplication([])


def _window(tmp_path: Path) -> DesktopWindow:
    _app()
    return DesktopWindow(config_path=tmp_path / "config.json")


def desktop() -> Candidate:
    return Candidate("desktop", "Mail", 3 * GB, NU - timedelta(hours=3), guid=MAIL)


def teams() -> Candidate:
    return Candidate("app", "ms-teams", 2 * GB, None, exe="ms-teams.exe", hwnds=(11, 12), owners=(5, 6))


def survey(**kwargs) -> Survey:
    basis = dict(moment=NU, used=61 * GB, limit=70 * GB, candidates=[desktop(), teams()])
    basis.update(kwargs)
    return Survey(**basis)


def opruimlog() -> list[dict]:
    path = opruimen.log_file(datetime.now().date())
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


# ---------------------------------------------------------------- het venster


def test_candidate_line_names_weight_and_absence() -> None:
    assert candidate_line(desktop(), NU) == "Mail (desktop)  ·  3,0 GB  ·  3 u niet vooraan"
    assert candidate_line(teams(), NU) == "ms-teams  ·  2,0 GB  ·  meer dan 2 u niet vooraan"


def test_each_row_has_its_action_and_leave_it() -> None:
    _app()
    popup = MemoryQuestion(survey())
    assert [b.text() for b in popup.buttons_for(0)] == ["Parkeren", "Laat staan"]
    assert [b.text() for b in popup.buttons_for(1)] == ["Sluiten", "Laat staan", "Toon app"]


def test_the_question_does_not_take_the_focus() -> None:
    from PySide6.QtCore import Qt

    _app()
    popup = MemoryQuestion(survey())
    assert popup.testAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)


def test_a_click_answers_once_and_disables_the_row() -> None:
    _app()
    popup = MemoryQuestion(survey())
    antwoorden: list[tuple[str, str]] = []
    popup.answered.connect(lambda c, keuze: antwoorden.append((c.label, keuze)))
    popup.show()
    popup.buttons_for(1)[1].click()
    assert antwoorden == [("ms-teams", "laat staan")]
    assert not any(b.isEnabled() for b in popup.buttons_for(1))
    assert popup.isVisible()
    assert [c.label for c in popup.unanswered] == ["Mail"]


def test_closing_reports_what_was_left_unanswered() -> None:
    _app()
    popup = MemoryQuestion(survey())
    over: list[list] = []
    popup.dismissed.connect(over.append)
    popup.show()
    popup.buttons_for(0)[1].click()
    popup.close()
    assert [[c.label for c in groep] for groep in over] == [["ms-teams"]]


def test_the_claude_line_has_no_close_button() -> None:
    _app()
    popup = MemoryQuestion(survey(candidates=[], claude_sessions=9))
    assert popup.claude_label.text() == "9 Claude-sessies open: archiveer er een paar"


# ---------------------------------------------------------------- de weg vanaf de tik


def test_below_85_percent_nothing_happens(tmp_path: Path) -> None:
    window = _window(tmp_path)
    window._check_memory_pressure(84.0, now=NU, snapshot=lambda: pytest.fail("gemeten"))
    assert window._cpu_snapshot is None
    assert window._memory_question_worker is None


def test_the_first_tick_above_85_only_measures_cpu(tmp_path: Path) -> None:
    window = _window(tmp_path)
    window._check_memory_pressure(90.0, now=NU, clock=lambda: 100.0, snapshot=lambda: {1: 5})
    assert window._cpu_snapshot == (100.0, {1: 5})
    assert window._memory_question_worker is None


def test_the_next_tick_starts_the_search(tmp_path: Path, monkeypatch) -> None:
    window = _window(tmp_path)
    gezocht: list[dict] = []

    def nep_survey(**kwargs):
        gezocht.append(kwargs)
        return survey(candidates=[])

    monkeypatch.setattr(opruimen, "survey", nep_survey)
    window._cpu_snapshot = (100.0, {1: 5})
    window._check_memory_pressure(90.0, now=NU, clock=lambda: 160.0)
    assert pomp_tot(_app(), lambda: window._memory_question_worker is None)
    assert gezocht[0]["cpu_before"] == {1: 5}
    assert gezocht[0]["cpu_seconds"] == 60.0
    assert window._memory_question_last == NU


def test_no_second_question_within_30_minutes(tmp_path: Path) -> None:
    window = _window(tmp_path)
    window._memory_question_last = NU - timedelta(minutes=10)
    window._check_memory_pressure(99.0, now=NU, snapshot=lambda: pytest.fail("gemeten"))
    assert window._cpu_snapshot is None


def test_pressure_without_candidates_is_logged_but_not_shown(tmp_path: Path) -> None:
    window = _window(tmp_path)
    window._on_memory_question_ok(survey(moment=datetime.now().astimezone(), candidates=[]))
    assert window._memory_question is None
    assert [r["soort"] for r in opruimlog()] == ["druk"]


def test_a_survey_with_candidates_shows_the_question_and_logs_it(tmp_path: Path) -> None:
    window = _window(tmp_path)
    window._on_memory_question_ok(survey(moment=datetime.now().astimezone()))
    assert window._memory_question is not None and window._memory_question.isVisible()
    assert [r["soort"] for r in opruimlog()] == ["vraag"]
    window._memory_question.close()


def test_leave_it_and_ignore_are_logged(tmp_path: Path) -> None:
    window = _window(tmp_path)
    window._on_memory_question_ok(survey(moment=datetime.now().astimezone()))
    popup = window._memory_question
    popup.buttons_for(1)[1].click()
    popup.close()
    log = opruimlog()
    assert [(r["soort"], r.get("keuze")) for r in log] == [
        ("vraag", None),
        ("antwoord", "laat staan"),
        ("antwoord", "genegeerd"),
    ]
    assert window._memory_question is None


def test_closing_an_app_posts_wm_close_and_logs_the_result(tmp_path: Path) -> None:
    window = _window(tmp_path)
    gesloten: list[dict[int, int]] = []

    def nep_sluiten(hwnds):
        gesloten.append(hwnds)
        return [12]

    window._close_from_question(teams(), close=nep_sluiten)
    assert pomp_tot(_app(), lambda: any(r["soort"] == "resultaat" for r in opruimlog()))
    assert gesloten == [{11: 5, 12: 6}]
    resultaat = opruimlog()[-1]
    assert (resultaat["gesloten"], resultaat["nog_open"]) == (1, 1)


def test_show_app_brings_it_forward_and_leaves_the_question_open(tmp_path: Path, monkeypatch) -> None:
    import parking

    getoond: list[dict[int, int]] = []
    monkeypatch.setattr(parking, "show_window", lambda w: getoond.append(w) or True)
    window = _window(tmp_path)
    window._on_memory_question_ok(survey(moment=datetime.now().astimezone()))
    popup = window._memory_question
    popup.buttons_for(1)[2].click()
    assert getoond == [{11: 5, 12: 6}]
    assert popup.isVisible() and all(b.isEnabled() for b in popup.buttons_for(1))
    assert [c.label for c in popup.unanswered] == ["Mail", "ms-teams"]
    # Tonen is geen antwoord: het opruimlog verandert niet.
    assert [r["soort"] for r in opruimlog()] == ["vraag"]
    popup.close()


def test_a_window_that_cannot_be_shown_is_reported_in_its_row(tmp_path: Path) -> None:
    window = _window(tmp_path)
    window._on_memory_question_ok(survey(moment=datetime.now().astimezone()))
    popup = window._memory_question
    window._show_from_question(teams(), show=lambda _w: False)
    assert popup._rows[1][0].text().endswith("kon niet getoond worden")
    popup.close()


def test_parking_goes_through_the_usual_park_dialog(tmp_path: Path, monkeypatch) -> None:
    import activity_capture

    window = _window(tmp_path)
    geopend: list = []
    monkeypatch.setattr(activity_capture, "desktop_order", lambda: ["{X}", MAIL])
    monkeypatch.setattr(window, "_on_park_clicked", geopend.append)
    window._park_from_question(desktop())
    assert [(d.number, d.name) for d in geopend] == [(1, "Mail")]


def test_the_test_run_writes_no_cleanup_log_in_the_real_folder(tmp_path: Path) -> None:
    # Zelfde afscherming als de tijdregistratie: alles onder de test-APPDATA.
    assert str(activity_store.activity_dir()).startswith(os.environ["APPDATA"])
