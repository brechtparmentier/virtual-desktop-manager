from __future__ import annotations

from pathlib import Path

from app_log import APP_LOG_MAX_BYTES, app_log_path, append_line


def test_app_log_path_next_to_the_config(tmp_path: Path) -> None:
    import virtual_desktops

    assert app_log_path({"APPDATA": str(tmp_path)}) == (
        tmp_path / "VirtualDesktopManager" / "app.log"
    )
    assert app_log_path().parent == virtual_desktops.config_path().parent


def test_append_line_stamps_every_line(tmp_path: Path) -> None:
    target = tmp_path / "app.log"
    append_line("eerste", path=target, stamp="STAMP")
    append_line("tweede", path=target, stamp="STAMP")
    regels = target.read_text(encoding="utf-8").splitlines()
    assert regels == ["STAMP  eerste", "STAMP  tweede"]


def test_append_line_stamps_each_line_of_a_multiline_message(tmp_path: Path) -> None:
    target = tmp_path / "app.log"
    append_line("regel een\nregel twee", path=target, stamp="STAMP")
    regels = target.read_text(encoding="utf-8").splitlines()
    assert regels == ["STAMP  regel een", "STAMP  regel twee"]


def test_append_line_creates_the_parent_directory(tmp_path: Path) -> None:
    target = tmp_path / "diep" / "app.log"
    assert append_line("hallo", path=target, stamp="STAMP") == target
    assert target.exists()


def test_append_line_discards_the_file_past_the_cap(tmp_path: Path) -> None:
    target = tmp_path / "app.log"
    target.write_text("x" * 4096, encoding="utf-8")
    append_line("na cap", path=target, max_bytes=1024, stamp="STAMP")
    inhoud = target.read_text(encoding="utf-8")
    assert "x" * 100 not in inhoud
    assert inhoud.strip() == "STAMP  na cap"


def test_append_line_keeps_the_file_under_the_cap(tmp_path: Path) -> None:
    target = tmp_path / "app.log"
    target.write_text("oude regel\n", encoding="utf-8")
    append_line("nieuwe regel", path=target, max_bytes=1024, stamp="STAMP")
    assert "oude regel" in target.read_text(encoding="utf-8")


def test_append_line_never_raises_when_unwritable(tmp_path: Path) -> None:
    blokkade = tmp_path / "blokkade"
    blokkade.write_text("geen map", encoding="utf-8")
    # Mag de GUI niet onderuithalen: stil falen, None terug.
    assert append_line("hallo", path=blokkade / "app.log", stamp="STAMP") is None


def test_default_cap_is_generous_enough_for_a_session() -> None:
    assert APP_LOG_MAX_BYTES >= 128 * 1024
