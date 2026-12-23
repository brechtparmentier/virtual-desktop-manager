from __future__ import annotations

from window_chrome import (
    HTMAXBUTTON,
    default_switcher_origin,
    is_max_restore_hit,
    is_restore_segment,
    place_popup,
    restore_segment_rect,
    scale_physical_rect_to_logical,
    scale_physical_to_logical,
)


def test_max_restore_hit_is_htmaxbutton() -> None:
    assert is_max_restore_hit(HTMAXBUTTON)
    assert not is_max_restore_hit(0)
    assert not is_max_restore_hit(2)


def test_restore_is_middle_third_of_caption_buttons() -> None:
    width = 138
    assert not is_restore_segment(10, width)
    assert is_restore_segment(70, width)
    assert not is_restore_segment(120, width)


def test_restore_segment_rejects_empty_bounds() -> None:
    assert not is_restore_segment(0, 0)


def test_restore_segment_rect_is_middle_third() -> None:
    assert restore_segment_rect(0, 10, 138, 40) == (46, 10, 92, 40)


def test_restore_segment_rect_keeps_empty_bounds() -> None:
    assert restore_segment_rect(20, 4, 20, 18) == (20, 4, 20, 18)


def test_physical_to_logical_unchanged_at_100_percent() -> None:
    assert scale_physical_to_logical(1500, 300, 1.0) == (1500, 300)


def test_physical_to_logical_divides_by_device_pixel_ratio() -> None:
    assert scale_physical_to_logical(1500, 300, 1.5) == (1000, 200)
    assert scale_physical_to_logical(1920, 1080, 2.0) == (960, 540)


def test_physical_to_logical_ignores_non_positive_ratio() -> None:
    assert scale_physical_to_logical(100, 50, 0) == (100, 50)
    assert scale_physical_to_logical(100, 50, -1.0) == (100, 50)


def test_physical_rect_to_logical_scales_both_corners() -> None:
    assert scale_physical_rect_to_logical((150, 30, 300, 90), 1.5) == (100, 20, 200, 60)


def test_place_popup_right_aligns_below_restore_button() -> None:
    origin = place_popup(
        240,
        180,
        screen=(0, 0, 1920, 1080),
        anchor=(1600, 8, 1680, 40),
        cursor=(1640, 24),
    )
    assert origin == (1440, 44)


def test_place_popup_clamps_to_available_screen() -> None:
    origin = place_popup(
        240,
        180,
        screen=(0, 0, 1920, 1080),
        anchor=(40, 8, 100, 40),
        cursor=(70, 20),
    )
    assert origin == (0, 44)


def test_place_popup_flips_above_when_near_bottom() -> None:
    origin = place_popup(
        240,
        180,
        screen=(0, 0, 1920, 1080),
        anchor=(1600, 1020, 1680, 1050),
        cursor=(1640, 1030),
    )
    assert origin == (1440, 836)


def test_place_popup_uses_cursor_when_no_anchor() -> None:
    origin = place_popup(
        240,
        180,
        screen=(0, 0, 1920, 1080),
        cursor=(100, 200),
    )
    assert origin == (100, 200)


def test_default_switcher_origin_is_top_center() -> None:
    assert default_switcher_origin(200, 40, screen=(0, 0, 1920, 1080)) == (860, 10)


def test_default_switcher_origin_clamps_wide_bar() -> None:
    assert default_switcher_origin(2000, 40, screen=(0, 0, 1920, 1080)) == (0, 10)


def test_place_popup_clamps_cursor_near_bottom_right() -> None:
    origin = place_popup(
        240,
        180,
        screen=(0, 0, 1920, 1080),
        cursor=(1900, 1050),
    )
    assert origin == (1680, 900)
