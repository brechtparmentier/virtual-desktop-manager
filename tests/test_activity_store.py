from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import activity_store
from activity_store import (
    activity_dir,
    append_record,
    available_days,
    day_file,
    iter_records,
    make_record,
)

BRUSSEL = timezone(timedelta(hours=2))


def meting(moment: datetime, **kwargs) -> dict:
    basis = dict(
        guid="{51EBD6E6-DE64-471E-B7FC-E80E1E634A75}",
        name="Boekhouding",
        idle=3.0,
        awake=1234.0,
        interval=60,
        run="abc12345",
    )
    basis.update(kwargs)
    return make_record(moment=moment, **basis)


def test_activity_dir_sits_next_to_the_config(tmp_path: Path) -> None:
    import virtual_desktops

    assert activity_dir({"APPDATA": str(tmp_path)}) == (
        tmp_path / "VirtualDesktopManager" / "activity"
    )
    assert activity_dir().parent == virtual_desktops.config_path().parent


def test_records_land_in_a_file_per_day(tmp_path: Path) -> None:
    maandag = datetime(2026, 9, 7, 9, 0, tzinfo=BRUSSEL)
    dinsdag = datetime(2026, 9, 8, 9, 0, tzinfo=BRUSSEL)
    assert append_record(meting(maandag), tmp_path) == tmp_path / "2026-09-07.jsonl"
    assert append_record(meting(dinsdag), tmp_path) == tmp_path / "2026-09-08.jsonl"
    assert available_days(tmp_path) == [maandag.date(), dinsdag.date()]


def test_the_utc_offset_survives_the_roundtrip(tmp_path: Path) -> None:
    # Twee keer per jaar verspringt de klok. Zonder offset in de regel zouden
    # gewerkte uren daarmee mee verschuiven.
    moment = datetime(2026, 9, 7, 9, 0, tzinfo=BRUSSEL)
    append_record(meting(moment), tmp_path)
    (terug,) = iter_records(moment.date(), moment.date(), tmp_path)
    assert datetime.fromisoformat(terug["t"]) == moment
    assert terug["t"].endswith("+02:00")


def test_iter_records_spans_the_whole_range_in_order(tmp_path: Path) -> None:
    start = datetime(2026, 9, 7, 9, 0, tzinfo=BRUSSEL)
    for dag in range(3):
        append_record(meting(start + timedelta(days=dag)), tmp_path)
    gelezen = list(iter_records(start.date(), (start + timedelta(days=2)).date(), tmp_path))
    assert [regel["t"][:10] for regel in gelezen] == [
        "2026-09-07",
        "2026-09-08",
        "2026-09-09",
    ]


def test_iter_records_skips_a_torn_last_line(tmp_path: Path) -> None:
    # Een halve regel is normaal na een harde afsluiting. Die mag de rest van
    # de dag niet onbruikbaar maken.
    moment = datetime(2026, 9, 7, 9, 0, tzinfo=BRUSSEL)
    doel = day_file(moment.date(), tmp_path)
    append_record(meting(moment), tmp_path)
    with doel.open("a", encoding="utf-8") as handle:
        handle.write('{"t": "2026-09-07T09:01:00+0')
    gelezen = list(iter_records(moment.date(), moment.date(), tmp_path))
    assert len(gelezen) == 1


def test_appending_never_discards_earlier_measurements(tmp_path: Path) -> None:
    # Nadrukkelijk anders dan app_log.py, dat het bestand boven de limiet
    # weggooit. Dat zou hier gewerkte uren wissen.
    moment = datetime(2026, 9, 7, 9, 0, tzinfo=BRUSSEL)
    doel = day_file(moment.date(), tmp_path)
    for minuut in range(400):
        append_record(meting(moment + timedelta(minutes=minuut)), tmp_path)
    assert doel.stat().st_size > 40_000
    assert len(list(iter_records(moment.date(), moment.date(), tmp_path))) == 400


def test_append_record_never_raises_when_unwritable(tmp_path: Path) -> None:
    blokkade = tmp_path / "blokkade"
    blokkade.write_text("geen map", encoding="utf-8")
    moment = datetime(2026, 9, 7, 9, 0, tzinfo=BRUSSEL)
    assert append_record(meting(moment), blokkade / "activity") is None


def test_iter_records_is_empty_when_nothing_was_measured(tmp_path: Path) -> None:
    dag = datetime(2026, 9, 7, tzinfo=BRUSSEL).date()
    assert list(iter_records(dag, dag, tmp_path)) == []
    assert available_days(tmp_path) == []


def test_every_record_carries_its_own_interval() -> None:
    # Zelfbeschrijvende regels: een herstart met een ander interval mag de
    # rapportage over dezelfde dag niet scheeftrekken.
    moment = datetime(2026, 9, 7, 9, 0, tzinfo=BRUSSEL)
    assert meting(moment, interval=30)["iv"] == 30
    assert meting(moment)["iv"] == 60


def test_the_store_never_reuses_the_app_log_rotation() -> None:
    assert not hasattr(activity_store, "APP_LOG_MAX_BYTES")
    assert not hasattr(activity_store, "max_bytes")


def test_extra_fields_are_added_when_given() -> None:
    record = meting(
        datetime(2026, 12, 21, 9, 0, tzinfo=BRUSSEL),
        extra={"exe": "chrome.exe", "title": "Inbox", "commit": 87.1},
    )
    assert (record["exe"], record["title"], record["commit"]) == ("chrome.exe", "Inbox", 87.1)


def test_empty_extra_fields_are_left_out() -> None:
    record = meting(
        datetime(2026, 12, 21, 9, 0, tzinfo=BRUSSEL), extra={"exe": "", "commit": None}
    )
    assert "exe" not in record and "commit" not in record
