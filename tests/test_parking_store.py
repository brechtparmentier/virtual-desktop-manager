from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from parking_store import (
    ParkedDesktop,
    ParkedWindow,
    Reopen,
    file_name,
    list_parked,
    load_parked,
    mark_restored,
    parked_dir,
    safe_file_part,
    save_parked,
)

BRUSSEL = timezone(timedelta(hours=1))
MOMENT = datetime(2026, 12, 6, 9, 45, 12, tzinfo=BRUSSEL)


def voorbeeld(**kwargs) -> ParkedDesktop:
    basis = dict(
        desktop_name="Voorbeeld",
        note="Handleiding hoofdstuk 3 nalezen, daarna PR openen.",
        parked_at=MOMENT,
        desktop_guid="{51EBD6E6-DE64-471E-B7FC-E80E1E634A75}",
        windows=(
            ParkedWindow(
                title="x.py - Voorbeeld (Workspace) - Visual Studio Code",
                exe_path=r"C:\Programs\Code\Code.exe",
                process_name="Code.exe",
                reopen=Reopen(
                    command=(r"C:\Programs\Code\Code.exe", r"D:\repos\ws.code-workspace"),
                    label=r"VS Code: D:\repos\ws.code-workspace",
                ),
                closed=True,
            ),
            ParkedWindow(
                title="Nieuwsbrief - Google Chrome",
                exe_path=r"C:\Chrome\chrome.exe",
                process_name="chrome.exe",
                reopen=Reopen(reason="Tabbladen kan ik niet terugzetten."),
                closed=False,
            ),
        ),
    )
    basis.update(kwargs)
    return ParkedDesktop(**basis)


def test_parked_dir_sits_next_to_the_activity_dir(tmp_path: Path) -> None:
    assert parked_dir({"APPDATA": str(tmp_path)}) == (
        tmp_path / "VirtualDesktopManager" / "geparkeerd"
    )


def test_file_name_has_desktop_and_moment() -> None:
    assert file_name("Voorbeeld", MOMENT) == "Voorbeeld-2026-12-06_094512.json"


def test_unsafe_desktop_names_become_safe() -> None:
    assert safe_file_part('Werk: "nu"/later?') == "Werk_ _nu_later"
    assert safe_file_part("...") == "desktop"
    assert len(safe_file_part("x" * 200)) <= 60


def test_round_trip_keeps_everything(tmp_path: Path) -> None:
    original = voorbeeld()
    path = save_parked(original, tmp_path)

    loaded = load_parked(path)

    assert loaded is not None
    assert loaded.path == path
    assert loaded.note == original.note
    assert loaded.parked_at == MOMENT
    assert loaded.windows == original.windows
    assert loaded.desktop_guid == original.desktop_guid
    assert [w.title for w in loaded.reopenable] == [original.windows[0].title]
    assert [w.title for w in loaded.manual] == ["Nieuwsbrief - Google Chrome"]


def test_file_is_readable_dutch_json(tmp_path: Path) -> None:
    path = save_parked(voorbeeld(), tmp_path)
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["versie"] == 1
    assert data["zin"].startswith("Handleiding")
    assert data["vensters"][0]["heropenen"]["opdracht"][1].endswith(".code-workspace")


def test_saving_twice_never_overwrites(tmp_path: Path) -> None:
    first = save_parked(voorbeeld(), tmp_path)
    second = save_parked(voorbeeld(note="Andere zin"), tmp_path)
    assert first != second
    assert load_parked(first).note.startswith("Handleiding")
    assert load_parked(second).note == "Andere zin"


def test_list_is_newest_first_and_skips_broken_files(tmp_path: Path) -> None:
    save_parked(voorbeeld(desktop_name="Oud", parked_at=MOMENT), tmp_path)
    save_parked(
        voorbeeld(desktop_name="Nieuw", parked_at=MOMENT + timedelta(hours=1)),
        tmp_path,
    )
    (tmp_path / "kapot-2026.json").write_text("{half", encoding="utf-8")
    (tmp_path / "geen-parkeerbeurt.json").write_text("[1, 2]", encoding="utf-8")

    found = list_parked(tmp_path)

    assert [item.desktop_name for item in found] == ["Nieuw", "Oud"]


def test_missing_folder_gives_empty_list(tmp_path: Path) -> None:
    assert list_parked(tmp_path / "bestaat-niet") == []


def test_missing_fields_get_empty_values(tmp_path: Path) -> None:
    path = tmp_path / "minimaal.json"
    path.write_text(
        json.dumps(
            {
                "geparkeerd_op": "2026-12-06T09:45:12",
                "vensters": [{"titel": "Iets"}, "rommel", {"heropenen": {"opdracht": [1]}}],
            }
        ),
        encoding="utf-8",
    )

    loaded = load_parked(path)

    assert loaded is not None
    assert loaded.note == ""
    assert [w.title for w in loaded.windows] == ["Iets", ""]
    assert all(not w.reopen.possible for w in loaded.windows)
    assert loaded.windows[0].closed is None


def test_mark_restored_keeps_the_file_and_adds_a_moment(tmp_path: Path) -> None:
    path = save_parked(voorbeeld(), tmp_path)
    loaded = load_parked(path)

    mark_restored(loaded, MOMENT + timedelta(days=2))
    again = load_parked(path)
    mark_restored(again, MOMENT + timedelta(days=3))

    final = load_parked(path)
    assert path.exists()
    assert final.restored_at == (MOMENT + timedelta(days=2), MOMENT + timedelta(days=3))
    assert final.windows == voorbeeld().windows
    assert list(tmp_path.glob("*.tmp")) == []
