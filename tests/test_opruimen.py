"""De keuze achter "mag dit dicht?": wie komt in de lijst, en wat komt in het log."""

from __future__ import annotations

import json
from dataclasses import replace as _replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

import opruimen
from opruimen import AppGroup, Candidate, DesktopState, Survey

BRUSSEL = timezone(timedelta(hours=1))
NU = datetime(2026, 12, 21, 15, 0, tzinfo=BRUSSEL)
GB = 1024**3
MAIL = "{AAAAAAAA-0000-0000-0000-000000000001}"
WERK = "{AAAAAAAA-0000-0000-0000-000000000002}"
OUD = "{AAAAAAAA-0000-0000-0000-000000000003}"
WINDOWS = r"C:\Windows"


def meting(minuten_geleden: int, guid: str, exe: str = "") -> dict:
    record = {"t": (NU - timedelta(minutes=minuten_geleden)).isoformat(), "guid": guid}
    if exe:
        record["exe"] = exe
    return record


def geschiedenis() -> opruimen.Seen:
    """Vier uur gemeten. Werk en Code staan nu vooraan; Mail en Teams 3 uur geleden."""
    records = [meting(240, MAIL, "ms-teams.exe"), meting(180, MAIL, "ms-teams.exe")]
    records += [meting(m, WERK, "code.exe") for m in range(170, -1, -10)]
    return opruimen.last_seen(records)


def app(exe: str, gb: float, *, cpu: float | None = 0.1, path: str = "", guids=(WERK,)) -> AppGroup:
    return AppGroup(
        exe=exe,
        path=path or rf"C:\Program Files\{exe}",
        bytes=int(gb * GB),
        pids=(1,),
        hwnds=(11, 12),
        owners=(5, 6),
        guids=tuple(guids),
        cpu=cpu,
    )


def kies(*, desktops=(), apps=(), seen=None, current=WERK) -> list[Candidate]:
    return opruimen.pick_candidates(
        now=NU,
        desktops=list(desktops),
        apps=list(apps),
        seen=seen or geschiedenis(),
        current_guid=current,
        windows_dir=WINDOWS,
    )


# ---------------------------------------------------------------- desktops


def test_a_desktop_unvisited_for_two_hours_is_offered_for_parking() -> None:
    gekozen = kies(desktops=[DesktopState(MAIL, "Mail", 2 * GB)])
    assert [(c.kind, c.label, c.action) for c in gekozen] == [("desktop", "Mail", "parkeren")]
    assert gekozen[0].last_seen == NU - timedelta(minutes=180)


def test_the_current_desktop_is_never_offered() -> None:
    assert kies(desktops=[DesktopState(WERK, "Werk", 5 * GB)], current=WERK) == []


def test_a_recently_visited_desktop_is_not_offered() -> None:
    seen = opruimen.last_seen([meting(240, WERK), meting(60, MAIL), meting(0, WERK)])
    assert kies(desktops=[DesktopState(MAIL, "Mail", 2 * GB)], seen=seen) == []


def test_a_desktop_never_seen_in_two_days_counts_as_unused() -> None:
    gekozen = kies(desktops=[DesktopState(OUD, "Oud", 1 * GB)])
    assert [c.label for c in gekozen] == ["Oud"]
    assert gekozen[0].last_seen is None


def test_nothing_is_offered_without_two_hours_of_history() -> None:
    seen = opruimen.last_seen([meting(30, WERK, "code.exe"), meting(0, WERK, "code.exe")])
    assert kies(desktops=[DesktopState(OUD, "Oud", 3 * GB)], apps=[app("teams.exe", 3)], seen=seen) == []


def test_a_light_desktop_is_not_worth_the_question() -> None:
    assert kies(desktops=[DesktopState(MAIL, "Mail", 100 * 1024 * 1024)]) == []


# ---------------------------------------------------------------- apps


def test_an_idle_app_out_of_sight_for_two_hours_is_offered_for_closing() -> None:
    gekozen = kies(apps=[app("ms-teams.exe", 1.9)])
    assert [(c.kind, c.label, c.action, c.hwnds, c.owners) for c in gekozen] == [
        ("app", "ms-teams", "sluiten", (11, 12), (5, 6))
    ]


def test_the_question_shows_the_known_name_and_the_log_keeps_the_exe() -> None:
    [gekozen] = kies(apps=[_replace(app("olk.exe", 1), name="Outlook")])
    assert gekozen.label == "Outlook"
    assert opruimen.answer_record(NU, gekozen, opruimen.KEEP)["app"] == "olk.exe"


def test_an_app_in_front_recently_is_not_offered() -> None:
    assert kies(apps=[app("code.exe", 3)]) == []


def test_an_app_still_using_cpu_is_not_offered() -> None:
    assert kies(apps=[app("ms-teams.exe", 3, cpu=4.0)]) == []


def test_an_app_without_cpu_measurement_is_not_offered() -> None:
    assert kies(apps=[app("ms-teams.exe", 3, cpu=None)]) == []


def test_app_history_only_counts_from_the_first_foreground_measurement() -> None:
    # Desktopmetingen van gisteren zeggen niets over welke app vooraan stond.
    records = [meting(600, WERK)] + [meting(m, WERK, "code.exe") for m in (30, 0)]
    assert kies(apps=[app("ms-teams.exe", 3)], seen=opruimen.last_seen(records)) == []


def test_protected_programs_are_never_offered() -> None:
    beschermd = [
        app("LogiOptionsPlus.exe", 2),
        app("logioptionsplus_agent.exe", 2),
        app("logi_crashpad_handler.exe", 2),
        app("KeePassXC.exe", 2),
        app("pwsh.exe", 2),
        app("powershell.exe", 2),
        app("claude.exe", 9),
        app("explorer.exe", 2, path=r"C:\Windows\explorer.exe"),
        app("systemsettings.exe", 2, path=r"C:\Windows\ImmersiveControlPanel\SystemSettings.exe"),
    ]
    assert kies(apps=beschermd) == []


def test_is_protected_matches_names_case_insensitively() -> None:
    assert opruimen.is_protected("KEEPASSXC.EXE", windows_dir=WINDOWS)
    assert not opruimen.is_protected("chrome.exe", r"C:\Program Files\Google\chrome.exe", WINDOWS)


def test_an_app_living_only_on_an_offered_desktop_is_not_listed_twice() -> None:
    gekozen = kies(
        desktops=[DesktopState(MAIL, "Mail", 2 * GB)],
        apps=[app("outlook.exe", 1.5, guids=(MAIL,)), app("ms-teams.exe", 1, guids=(MAIL, WERK))],
    )
    assert [c.label for c in gekozen] == ["Mail", "ms-teams"]


def test_at_most_three_candidates_heaviest_first() -> None:
    gekozen = kies(
        desktops=[DesktopState(MAIL, "Mail", 1 * GB), DesktopState(OUD, "Oud", 4 * GB)],
        apps=[app("ms-teams.exe", 2), app("whatsapp.exe", 0.5), app("spotify.exe", 3)],
    )
    assert [c.label for c in gekozen] == ["Oud", "spotify", "ms-teams"]


# ---------------------------------------------------------------- wanneer vragen


def test_ask_only_above_85_percent() -> None:
    assert not opruimen.should_ask(84.9, None, NU)
    assert opruimen.should_ask(85.0, None, NU)
    assert not opruimen.should_ask(None, None, NU)


def test_ask_at_most_once_every_30_minutes() -> None:
    assert not opruimen.should_ask(95, NU - timedelta(minutes=29), NU)
    assert opruimen.should_ask(95, NU - timedelta(minutes=30), NU)


def test_cpu_percent_is_a_share_of_the_whole_machine() -> None:
    # 2 s CPU in 10 s op 4 kernen = 5 %.
    voor = {1: 0, 2: 10_000_000}
    na = {1: 10_000_000, 2: 20_000_000, 3: 99_000_000}
    assert opruimen.cpu_percent(voor, na, [1, 2, 3], 10, 4) == 5.0


def test_cpu_percent_needs_a_time_span() -> None:
    assert opruimen.cpu_percent({}, {}, [1], 0, 4) is None


def test_claude_sessions_are_told_apart_from_the_desktop_app() -> None:
    assert opruimen.is_claude_session(
        r"C:\Users\b\AppData\Roaming\Claude\claude-code\2.1.353\f5\claude.exe"
    )
    assert opruimen.is_claude_session(r"C:\Users\b\.local\bin\claude.exe")
    assert not opruimen.is_claude_session(
        r"C:\Program Files\WindowsApps\Claude_19.3_x64__pzs\app\Claude.exe"
    )
    assert not opruimen.is_claude_session(r"C:\Program Files\nodejs\node.exe")


def test_more_than_six_claude_sessions_gives_one_line() -> None:
    assert Survey(NU, 1, 2, claude_sessions=6).claude_line == ""
    survey = Survey(NU, 1, 2, claude_sessions=8)
    assert survey.claude_line == "8 Claude-sessies open: archiveer er een paar"
    assert survey.worth_asking


def test_no_candidates_and_few_sessions_is_not_worth_asking() -> None:
    assert not Survey(NU, 1, 2, claude_sessions=3).worth_asking


# ---------------------------------------------------------------- het log


def kandidaat() -> Candidate:
    return Candidate(
        kind="app",
        label="ms-teams",
        bytes=int(1.9 * GB),
        last_seen=NU - timedelta(hours=3),
        exe="ms-teams.exe",
        hwnds=(11, 12),
    )


def regels(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_question_and_answer_land_in_the_activity_folder(tmp_path: Path) -> None:
    survey = Survey(NU, used=int(61.2 * GB), limit=int(70 * GB), candidates=[kandidaat()])
    opruimen.append_log(opruimen.question_record(survey), tmp_path)
    opruimen.append_log(opruimen.answer_record(NU, kandidaat(), opruimen.CLOSE), tmp_path)
    opruimen.append_log(opruimen.result_record(NU, kandidaat(), 1), tmp_path)

    vraag, antwoord, resultaat = regels(tmp_path / "opruim-2026-12-21.jsonl")
    assert vraag["soort"] == "vraag"
    assert vraag["commit"] == 87.4
    assert vraag["kandidaten"] == [
        {"soort": "app", "app": "ms-teams.exe", "gb": 1.9, "laatst_vooraan": "2026-12-21T12:00:00+01:00"}
    ]
    assert antwoord == {
        "t": "2026-12-21T15:00:00+01:00",
        "soort": "antwoord",
        "app": "ms-teams.exe",
        "desktop": None,
        "gb": 1.9,
        "keuze": "sluiten",
    }
    assert (resultaat["gesloten"], resultaat["nog_open"]) == (1, 1)


def test_the_log_does_not_disturb_the_daily_activity_files(tmp_path: Path) -> None:
    import activity_store

    opruimen.append_log(opruimen.answer_record(NU, kandidaat(), opruimen.KEEP), tmp_path)
    assert activity_store.available_days(tmp_path) == []
    assert list(activity_store.iter_records(NU.date(), NU.date(), tmp_path)) == []


def test_the_cooldown_survives_a_restart(tmp_path: Path) -> None:
    survey = Survey(NU, 1, 2, candidates=[kandidaat()])
    opruimen.append_log(opruimen.question_record(survey), tmp_path)
    opruimen.append_log(opruimen.answer_record(NU + timedelta(minutes=5), kandidaat(), "laat staan"), tmp_path)
    assert opruimen.last_question(tmp_path, NU.date()) == NU


def test_pressure_without_candidates_also_counts_for_the_cooldown(tmp_path: Path) -> None:
    record = opruimen.question_record(Survey(NU, 1, 2))
    record["soort"] = "druk"
    opruimen.append_log(record, tmp_path)
    assert opruimen.last_question(tmp_path, NU.date()) == NU


def test_no_log_means_never_asked(tmp_path: Path) -> None:
    assert opruimen.last_question(tmp_path, NU.date()) is None


# ---------------------------------------------------------------- beschermd in de boom


def test_a_terminal_hosting_pwsh_or_claude_is_never_offered() -> None:
    terminal = _replace(app("windowsterminal.exe", 2), hosts_protected=True)
    assert kies(apps=[terminal]) == []


def test_a_desktop_with_something_protected_on_it_is_never_offered() -> None:
    assert kies(desktops=[DesktopState(MAIL, "Mail", 5 * GB, hosts_protected=True)]) == []


def test_guards_tree_finds_protected_programs_deep_in_the_tree() -> None:
    boom = [
        ("WindowsTerminal.exe", r"C:\Program Files\WindowsApps\Microsoft.WindowsTerminal\wt.exe"),
        ("pwsh.exe", r"C:\Program Files\PowerShell\7\pwsh.exe"),
    ]
    assert opruimen.guards_tree(boom)
    assert opruimen.guards_tree(
        [("Code.exe", r"C:\x\Code.exe"), ("claude.exe", r"C:\Users\b\.local\bin\claude.exe")]
    )
    assert opruimen.guards_tree([("KeePassXC.exe", r"C:\Program Files\KeePassXC\KeePassXC.exe")])


def test_an_explorer_window_does_not_block_parking_a_desktop() -> None:
    assert not opruimen.guards_tree([("explorer.exe", r"C:\Windows\explorer.exe")])
