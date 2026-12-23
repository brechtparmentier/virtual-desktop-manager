from __future__ import annotations

from virtual_desktops import Desktop, WindowInfo, format_desktop_line, format_window_line


def test_format_desktop_line_marks_visible() -> None:
    assert (
        format_desktop_line(Desktop(0, "Allerlei", True)) == "0  Allerlei  zichtbaar"
    )


def test_format_desktop_line_hides_flag_when_not_visible() -> None:
    assert format_desktop_line(Desktop(1, "SharePoint", False)) == "1  SharePoint"


def test_format_window_line() -> None:
    window = WindowInfo(10, "outlook", "Inbox", 1, pinned=True)
    assert format_window_line(window) == "Inbox · outlook · vastgepind"
