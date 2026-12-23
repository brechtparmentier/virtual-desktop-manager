from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

from activity_report import build_sessions, load_samples
from activity_store import iter_records
from activity_tracker import DEFAULT_INTERVAL, Tracker

BRUSSEL = timezone(timedelta(hours=2))
START = datetime(2026, 9, 7, 9, 0, tzinfo=BRUSSEL)
KLIK = "{4752DAE6-A078-4BB2-BDC9-1D3BC912B417}"


class Klok:
    def __init__(self) -> None:
        self.minuut = 0

    def __call__(self) -> datetime:
        moment = START + timedelta(minutes=self.minuut)
        self.minuut += 1
        return moment


def test_sample_writes_one_record(tmp_path: Path) -> None:
    tracker = Tracker(
        base=tmp_path,
        reader=lambda: (KLIK, "Boekhouding", 4.0, 900.0),
        clock=Klok(),
        run="run1",
    )
    record = tracker.sample()
    assert record is not None
    assert record["guid"] == KLIK
    assert record["name"] == "Boekhouding"
    assert list(iter_records(START.date(), START.date(), tmp_path)) == [record]


def test_a_run_of_samples_reads_back_as_worked_time(tmp_path: Path) -> None:
    tracker = Tracker(
        base=tmp_path,
        reader=lambda: (KLIK, "Boekhouding", 4.0, 900.0),
        clock=Klok(),
        run="run1",
    )
    for _ in range(6):
        tracker.sample()
    samples = load_samples(iter_records(START.date(), START.date(), tmp_path))
    assert sum(item.seconds for item in build_sessions(samples)) == 300


def test_sample_skips_when_windows_says_nothing(tmp_path: Path) -> None:
    tracker = Tracker(base=tmp_path, reader=lambda: None, clock=Klok())
    assert tracker.sample() is None
    assert list(iter_records(START.date(), START.date(), tmp_path)) == []


def test_sample_never_raises_when_the_registry_refuses(tmp_path: Path) -> None:
    def stuk() -> tuple[str, str, float, float]:
        raise OSError("register dicht")

    tracker = Tracker(base=tmp_path, reader=stuk, clock=Klok())
    assert tracker.sample() is None


def test_each_tracker_gets_its_own_run_id(tmp_path: Path) -> None:
    # Zonder eigen run-nummer per proces valt een herstart niet te scheiden van
    # een slaapstand, en die tellen anders mee.
    eerste = Tracker(base=tmp_path, reader=lambda: None)
    tweede = Tracker(base=tmp_path, reader=lambda: None)
    assert eerste.run != tweede.run


def test_the_interval_lands_in_every_record(tmp_path: Path) -> None:
    tracker = Tracker(
        base=tmp_path,
        interval=30,
        reader=lambda: (KLIK, "Boekhouding", 4.0, 900.0),
        clock=Klok(),
    )
    record = tracker.sample()
    assert record is not None
    assert record["iv"] == 30


def test_the_default_interval_is_a_minute() -> None:
    assert DEFAULT_INTERVAL == 60


def test_sample_writes_the_foreground_window_and_commit(tmp_path: Path) -> None:
    tracker = Tracker(
        base=tmp_path,
        reader=lambda: (
            KLIK,
            "Boekhouding",
            4.0,
            900.0,
            {"exe": "chrome.exe", "title": "Inbox", "commit": 86.0},
        ),
        clock=Klok(),
        run="run1",
    )
    record = tracker.sample()
    assert record is not None
    assert (record["exe"], record["title"], record["commit"]) == ("chrome.exe", "Inbox", 86.0)


def test_read_extras_survives_a_failing_foreground_read(monkeypatch) -> None:
    import activity_capture
    from activity_tracker import read_extras

    def stuk():
        raise OSError("geen venster")

    monkeypatch.setattr(activity_capture, "foreground_window", stuk)
    monkeypatch.setattr(activity_capture, "commit_bytes", lambda: (85, 100))
    assert read_extras() == {"commit": 85.0}
