from __future__ import annotations

import os

import pytest

import process_info
from process_info import (
    MemoryReport,
    ProcessEntry,
    SharedGroup,
    file_description,
    format_bytes,
    format_shared,
    group_root,
    memory_by_desktop,
    program_name,
)

MB = 1024 * 1024
WERK = "{AAAAAAAA-0000-0000-0000-000000000001}"
THUIS = "{AAAAAAAA-0000-0000-0000-000000000002}"


def tabel(*rijen: tuple[int, int, str]) -> dict[int, ProcessEntry]:
    return {pid: ProcessEntry(pid, parent, name) for pid, parent, name in rijen}


# explorer (10) startte chrome (20) en een terminal (40); de terminal startte
# python met een eigen venster (50). Chrome heeft twee kindprocessen.
TABEL = tabel(
    (10, 1, "explorer.exe"),
    (20, 10, "chrome.exe"),
    (21, 20, "chrome.exe"),
    (22, 20, "chrome.exe"),
    (40, 10, "WindowsTerminal.exe"),
    (41, 40, "pwsh.exe"),
    (50, 41, "python.exe"),
)
GEHEUGEN = {10: 100 * MB, 20: 200 * MB, 21: 300 * MB, 22: 400 * MB, 40: 50 * MB, 41: 30 * MB, 50: 70 * MB}


@pytest.mark.parametrize(
    ("exe", "omschrijving", "naam"),
    [
        ("olk.exe", "Microsoft Outlook", "Outlook"),
        ("chrome.exe", "Google Chrome", "Google Chrome"),
        ("WhatsApp.Root.exe", "WhatsApp.Root", "WhatsApp"),
        ("WindowsTerminal.exe", "Windows Terminal Host", "Windows Terminal"),
        ("tool.exe", "tool.exe", "tool"),
        ("tool.exe", "  ", "tool"),
    ],
)
def test_program_name_is_the_name_you_know(exe: str, omschrijving: str, naam: str) -> None:
    assert program_name(exe, omschrijving) == naam


def test_file_description_reads_a_real_program_and_survives_a_missing_one() -> None:
    windows = os.environ["SystemRoot"]
    assert file_description(rf"{windows}\explorer.exe")
    assert file_description(r"C:\bestaat\niet.exe") == ""
    assert file_description("") == ""


def test_group_root_climbs_only_within_the_same_program() -> None:
    assert group_root(22, TABEL) == 20
    assert group_root(20, TABEL) == 20
    assert group_root(50, TABEL) == 50


def test_group_root_survives_a_loop() -> None:
    lus = tabel((1, 2, "a.exe"), (2, 1, "a.exe"))
    assert group_root(1, lus) in {1, 2}


def test_whole_tree_counts_for_its_desktop() -> None:
    report = memory_by_desktop([(WERK, 20)], TABEL, GEHEUGEN)
    assert report.per_desktop == {WERK: 900 * MB}
    assert report.shared == []


def test_app_started_from_explorer_does_not_count_for_explorer() -> None:
    report = memory_by_desktop([(WERK, 10), (THUIS, 20)], TABEL, GEHEUGEN)
    # Ook de terminal zonder eigen venster hier niet: een Verkenner-venster
    # sluiten, stopt geen apps die je via het Startmenu opende.
    assert report.per_desktop[WERK] == 100 * MB
    assert report.per_desktop[THUIS] == 900 * MB


def test_window_owner_inside_another_tree_gets_its_own_count() -> None:
    report = memory_by_desktop([(WERK, 40), (THUIS, 50)], TABEL, GEHEUGEN)
    assert report.per_desktop == {WERK: 80 * MB, THUIS: 70 * MB}


def test_shared_tree_is_listed_once_and_not_per_desktop() -> None:
    report = memory_by_desktop(
        [(WERK, 20), (THUIS, 20), (WERK, 40)], TABEL, GEHEUGEN, order=[WERK, THUIS]
    )
    assert report.per_desktop == {WERK: 150 * MB}
    assert report.shared == [SharedGroup("chrome", 900 * MB, (WERK, THUIS))]


def test_two_windows_of_same_tree_on_one_desktop_count_once() -> None:
    report = memory_by_desktop([(WERK, 20), (WERK, 21)], TABEL, GEHEUGEN)
    assert report.per_desktop == {WERK: 900 * MB}


def test_unknown_process_counts_only_what_is_known() -> None:
    report = memory_by_desktop([(WERK, 999)], TABEL, GEHEUGEN)
    assert report.per_desktop == {WERK: 0}


def test_format_bytes() -> None:
    assert format_bytes(850 * MB) == "850 MB"
    assert format_bytes(int(1.25 * 1024 * MB)) == "1,2 GB"


def test_format_shared() -> None:
    report = MemoryReport(shared=[SharedGroup("chrome", 2 * 1024 * MB, (WERK, THUIS))])
    assert format_shared(report, {WERK: "Werk", THUIS: "Thuis"}) == (
        "Gedeeld: chrome 2,0 GB (Werk, Thuis)"
    )
    assert format_shared(MemoryReport(), {}) == ""


def test_own_process_can_be_measured() -> None:
    pid = os.getpid()
    assert process_info.exe_path(pid).lower().endswith(".exe")
    assert "pytest" in process_info.command_line(pid) or "python" in process_info.command_line(pid).lower()
    assert process_info.private_bytes(pid) > 0
    assert pid in process_info.process_table()


def test_each_window_process_gets_its_group_memory() -> None:
    from process_info import format_window_memory

    report = memory_by_desktop(
        [(WERK, 20), (WERK, 21), (THUIS, 20), (WERK, 40)], TABEL, GEHEUGEN
    )
    assert report.per_pid[20] == 900 * MB
    assert report.per_pid[21] == 900 * MB
    assert report.per_pid[40] == 150 * MB
    assert format_window_memory(report, 40) == "150 MB"
    assert format_window_memory(report, 20) == "900 MB voor 3 vensters"
    assert format_window_memory(report, 999) == ""
    assert format_window_memory(None, 20) == ""
