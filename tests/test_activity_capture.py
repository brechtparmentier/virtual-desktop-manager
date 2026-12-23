from __future__ import annotations

from activity_capture import TICK_WRAP, format_guid, split_guids, tick_gap

# De echte bytes uit HKCU\...\VirtualDesktops\CurrentVirtualDesktop, met de
# GUID zoals de Desktops-sleutel hem noteert. Windows schrijft de eerste drie
# velden omgekeerd weg; zonder die volgorde koppel je metingen aan de verkeerde
# desktopnaam.
RAUW = bytes.fromhex("E6D6EB5164DE1E47B7FCE80E1E634A75")
NET = "{51EBD6E6-DE64-471E-B7FC-E80E1E634A75}"


def test_format_guid_matches_the_registry_notation() -> None:
    assert format_guid(RAUW) == NET


def test_format_guid_rejects_a_wrong_length() -> None:
    assert format_guid(RAUW[:15]) is None
    assert format_guid(b"") is None


def test_split_guids_keeps_the_order() -> None:
    tweede = bytes.fromhex("D9B1E0E0CA60D44694E1B66D72C84374")
    assert split_guids(RAUW + tweede) == [
        NET,
        "{E0E0B1D9-60CA-46D4-94E1-B66D72C84374}",
    ]


def test_split_guids_ignores_a_trailing_half_guid() -> None:
    assert split_guids(RAUW + b"\x00\x00\x00") == [NET]
    assert split_guids(b"") == []


def test_tick_gap_is_plain_subtraction_in_the_normal_case() -> None:
    assert tick_gap(10_000, 4_000) == 6_000


def test_tick_gap_survives_the_49_day_wrap() -> None:
    # GetTickCount loopt na ~49,7 dagen uptime over naar nul. Zonder masker gaf
    # dat één absurde stiltemeting per twee maanden, en die vervuilt de dag.
    assert tick_gap(5, TICK_WRAP - 16) == 21
    assert tick_gap(0, TICK_WRAP - 1) == 1


# --- venster vooraan en geheugendruk ----------------------------------------

from activity_capture import TITLE_LIMIT, commit_percent, exe_name, shorten_title


def test_shorten_title_keeps_a_short_title() -> None:
    assert shorten_title("Inbox - Gmail") == "Inbox - Gmail"


def test_shorten_title_cuts_long_titles_to_the_limit() -> None:
    kort = shorten_title("x" * 200)
    assert len(kort) == TITLE_LIMIT
    assert kort.endswith("…")


def test_shorten_title_makes_one_line() -> None:
    assert shorten_title("eerste\nregel\t  tweede") == "eerste regel tweede"


def test_exe_name_is_the_lowercase_file_name() -> None:
    assert exe_name(r"C:\Program Files\Google\Chrome\Application\Chrome.exe") == "chrome.exe"


def test_commit_percent_rounds_to_one_decimal() -> None:
    assert commit_percent(61, 70) == 87.1
    assert commit_percent(1, 0) == 0.0
