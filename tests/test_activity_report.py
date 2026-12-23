from __future__ import annotations

from datetime import datetime, timedelta, timezone

from activity_report import (
    DEFAULT_IDLE_LIMIT,
    SWEEP_LIMITS,
    Sample,
    Session,
    build_sessions,
    credited_seconds,
    find_gaps,
    format_duration,
    group_by_run,
    load_samples,
    merge_sessions,
    parse_sample,
    render_gaps,
    render_sweep,
    render_totals,
    sweep,
    totals,
)

BRUSSEL = timezone(timedelta(hours=2))
START = datetime(2026, 9, 7, 9, 0, tzinfo=BRUSSEL)
KLIK = "{4752DAE6-A078-4BB2-BDC9-1D3BC912B417}"
ALLERLEI = "{51EBD6E6-DE64-471E-B7FC-E80E1E634A75}"


def meting(
    minuut: float,
    *,
    guid: str = KLIK,
    name: str = "Boekhouding",
    idle: float = 5.0,
    run: str = "run1",
    awake: float | None = None,
    interval: int = 60,
) -> Sample:
    return Sample(
        moment=START + timedelta(minutes=minuut),
        run=run,
        interval=interval,
        guid=guid,
        name=name,
        idle=idle,
        awake=minuut * 60.0 if awake is None else awake,
    )


def reeks(minuten: int, **kwargs) -> list[Sample]:
    return [meting(m, **kwargs) for m in range(minuten + 1)]


def uren(sessions) -> float:
    return sum(item.seconds for item in sessions)


# --- doorlopend werk -------------------------------------------------------


def test_continuous_work_counts_every_interval() -> None:
    assert uren(build_sessions(reeks(5))) == 300


def test_continuous_work_is_one_session() -> None:
    sessies = build_sessions(reeks(5))
    assert len(sessies) == 1
    assert sessies[0].start == START
    assert sessies[0].end == START + timedelta(minutes=5)


def test_switching_desktops_splits_the_session() -> None:
    samples = [meting(m) for m in range(3)] + [
        meting(m, guid=ALLERLEI, name="Allerlei") for m in range(3, 6)
    ]
    per_project = {name: value for _guid, name, value in totals(build_sessions(samples))}
    assert per_project["Boekhouding"] == 180
    assert per_project["Allerlei"] == 120


# --- de val die pas na de eerste slaapstand zichtbaar wordt -----------------


def test_a_sleep_gap_is_not_billed() -> None:
    # Machine slaapt om 09:01 op Boekhouding en wordt 12 uur later gewekt.
    # Alleen naar overgangen kijken zou hier 12 uur boeken.
    samples = [meting(0), meting(1), meting(721, awake=120.0)]
    assert uren(build_sessions(samples)) == 60


def test_a_sleep_gap_is_recognised_as_sleep() -> None:
    samples = [meting(0), meting(1), meting(721, awake=120.0)]
    (gat,) = find_gaps(samples)
    assert gat.slept is True
    assert gat.restarted is False
    assert gat.seconds == 720 * 60


def test_a_tracker_restart_is_not_billed_either() -> None:
    samples = [meting(0), meting(1), meting(180, run="run2", awake=0.0)]
    assert uren(build_sessions(samples)) == 60


def test_a_tracker_restart_is_told_apart_from_sleep() -> None:
    # Het verschil telt: alleen een uitgevallen tracker is iets om op te lossen.
    (gat,) = find_gaps([meting(0), meting(180, run="run2", awake=0.0)])
    assert gat.restarted is True
    assert gat.slept is False


def test_a_single_missed_tick_is_still_counted() -> None:
    # Eén gemiste tik is een haperende timer, geen pauze.
    assert uren(build_sessions([meting(0), meting(2)])) == 120


def test_a_long_silence_between_ticks_is_a_gap() -> None:
    assert build_sessions([meting(0), meting(10)]) == []


# --- twee instanties tegelijk ----------------------------------------------


def test_two_trackers_at_once_do_not_zero_out_the_day() -> None:
    # De val: metingen van twee processen staan verweven in hetzelfde
    # dagbestand. Wie gewoon opeenvolgende metingen paart, ziet bij elke stap
    # een ander run-nummer, dus overal een gat, en rapporteert een volle dag
    # als nul uur. Zonder foutmelding, wat het erger maakt.
    verweven = []
    for m in range(6):
        verweven.append(meting(m, run="run1"))
        verweven.append(meting(m + 1 / 3, run="run2", awake=m * 60.0 + 20))
    assert uren(build_sessions(sorted(verweven, key=lambda s: s.moment))) > 0


def test_two_trackers_at_once_do_not_double_the_day() -> None:
    # En andersom: ze hebben dezelfde werkelijkheid gemeten, dus optellen zou
    # de dag verdubbelen. De vereniging van de blokken houdt hem kloppend.
    verweven = []
    for m in range(6):
        verweven.append(meting(m, run="run1"))
        verweven.append(meting(m + 1 / 3, run="run2", awake=m * 60.0 + 20))
    gemeten = uren(build_sessions(sorted(verweven, key=lambda s: s.moment)))
    assert 300 <= gemeten <= 320


def test_two_trackers_at_once_report_no_gaps() -> None:
    verweven = []
    for m in range(6):
        verweven.append(meting(m, run="run1"))
        verweven.append(meting(m + 1 / 3, run="run2", awake=m * 60.0 + 20))
    assert find_gaps(sorted(verweven, key=lambda s: s.moment)) == []


def test_one_tracker_covering_the_others_gap_is_no_gap() -> None:
    # run2 draait door terwijl run1 een tik mist: dan is er niets gemist.
    samples = sorted(
        [meting(0, run="run1"), meting(10, run="run1")]
        + [meting(m + 0.5, run="run2", awake=m * 60.0 + 30) for m in range(11)],
        key=lambda item: item.moment,
    )
    # Er blijft hooguit het halve minuutje voor run2's eerste meting over: dat
    # is écht niet gemeten, maar het is de gemiste tik van tien minuten niet.
    assert all(gat.seconds <= 60 for gat in find_gaps(samples))
    assert "geen" in render_gaps(find_gaps(samples))
    assert uren(build_sessions(samples)) >= 600


def test_sequential_runs_still_report_the_gap_between_them() -> None:
    samples = [meting(0), meting(1), meting(180, run="run2", awake=0.0)]
    (gat,) = find_gaps(samples)
    assert gat.restarted is True
    assert gat.start == START + timedelta(minutes=1)
    assert gat.end == START + timedelta(minutes=180)


def test_group_by_run_keeps_the_order_within_a_run() -> None:
    verweven = [meting(0, run="a"), meting(1, run="b"), meting(2, run="a")]
    groepen = {tuple(item.moment for item in groep) for groep in group_by_run(verweven)}
    assert (START, START + timedelta(minutes=2)) in groepen


def test_merge_sessions_leaves_separate_blocks_alone() -> None:
    los = [
        Session(KLIK, "Boekhouding", START, START + timedelta(minutes=5)),
        Session(KLIK, "Boekhouding", START + timedelta(hours=2), START + timedelta(hours=3)),
    ]
    assert merge_sessions(los) == los


def test_merge_sessions_keeps_different_desktops_apart() -> None:
    gelijktijdig = [
        Session(KLIK, "Boekhouding", START, START + timedelta(minutes=5)),
        Session(ALLERLEI, "Allerlei", START, START + timedelta(minutes=5)),
    ]
    assert len(merge_sessions(gelijktijdig)) == 2


# --- de stiltedrempel ------------------------------------------------------


def test_a_short_pause_still_counts_as_work() -> None:
    assert credited_seconds(meting(0), meting(1, idle=90.0), 300) == 60


def test_a_long_silence_stops_the_clock() -> None:
    assert credited_seconds(meting(0), meting(1, idle=600.0), 300) == 0


def test_the_clock_stops_at_the_last_keystroke() -> None:
    # Laatste invoer 90 s voor de tweede meting, die 120 s later valt: dan telt
    # alleen het stuk tot die laatste aanslag.
    assert credited_seconds(meting(0), meting(2, idle=90.0), 60) == 30


def test_going_idle_ends_the_working_day() -> None:
    samples = [meting(m, idle=m * 60.0) for m in range(11)]
    assert uren(build_sessions(samples, 300)) == 240
    assert uren(build_sessions(samples, 600)) == 540


def test_a_lower_threshold_never_credits_more() -> None:
    # Waarop --sweep steunt: de kolommen mogen elkaar niet kruisen, anders is
    # de vergelijking geen bijsturing maar ruis.
    samples = [meting(m, idle=(m % 7) * 120.0) for m in range(60)]
    gemeten = [uren(build_sessions(samples, limit)) for limit in sorted(SWEEP_LIMITS)]
    assert gemeten == sorted(gemeten)


def test_sweep_reports_every_threshold() -> None:
    tabel = sweep(reeks(5))
    assert sorted(tabel) == sorted(SWEEP_LIMITS)
    assert all(rows for rows in tabel.values())


# --- identiteit ------------------------------------------------------------


def test_renaming_a_desktop_keeps_one_project() -> None:
    # Op GUID gesleuteld: hernoemen mag de historiek niet splitsen, en de
    # nieuwste naam wint als label.
    samples = [meting(m, name="Boekhouding") for m in range(3)] + [
        meting(m, name="Boekhouding v2") for m in range(3, 6)
    ]
    rijen = totals(build_sessions(samples))
    assert len(rijen) == 1
    assert rijen[0][0] == KLIK
    assert rijen[0][1] == "Boekhouding v2"
    assert rijen[0][2] == 300


def test_two_desktops_with_the_same_name_stay_apart() -> None:
    samples = [meting(m, guid=KLIK, name="Zelfde naam") for m in range(3)] + [
        meting(m, guid=ALLERLEI, name="Zelfde naam") for m in range(3, 6)
    ]
    assert len(totals(build_sessions(samples))) == 2


def test_totals_are_sorted_by_time_spent() -> None:
    samples = [meting(m, guid=ALLERLEI, name="Allerlei") for m in range(2)] + [
        meting(m, guid=KLIK, name="Boekhouding") for m in range(2, 10)
    ]
    assert [naam for _guid, naam, _v in totals(build_sessions(samples))][0] == (
        "Boekhouding"
    )


# --- inlezen ---------------------------------------------------------------


def test_parse_sample_reads_a_written_record() -> None:
    import activity_store

    record = activity_store.make_record(
        moment=START,
        guid=KLIK,
        name="Boekhouding",
        idle=12.4,
        awake=99.0,
        interval=60,
        run="abc12345",
    )
    sample = parse_sample(record)
    assert sample is not None
    assert sample.moment == START
    assert sample.guid == KLIK
    assert sample.idle == 12.4


def test_parse_sample_rejects_junk() -> None:
    assert parse_sample({}) is None
    assert parse_sample({"t": "geen datum", "guid": KLIK}) is None
    assert parse_sample({"t": START.isoformat(), "guid": ""}) is None


def test_load_samples_sorts_and_drops_junk() -> None:
    records = [
        {"t": (START + timedelta(minutes=5)).isoformat(), "guid": KLIK},
        {"t": "kapot", "guid": KLIK},
        {"t": START.isoformat(), "guid": KLIK},
    ]
    samples = load_samples(records)
    assert [item.moment for item in samples] == [START, START + timedelta(minutes=5)]


# --- weergave --------------------------------------------------------------


def test_format_duration_reads_as_hours_and_minutes() -> None:
    assert format_duration(0) == "0u 00m"
    assert format_duration(3600) == "1u 00m"
    assert format_duration(3 * 3600 + 24 * 60) == "3u 24m"


def test_render_totals_names_the_project_and_the_total() -> None:
    tekst = render_totals(totals(build_sessions(reeks(5))))
    assert "Boekhouding" in tekst
    assert "totaal" in tekst


def test_render_totals_handles_an_empty_day() -> None:
    assert "niets gemeten" in render_totals([])


def test_render_sweep_has_a_column_per_threshold() -> None:
    kop = render_sweep(sweep(reeks(5))).splitlines()[0]
    for limit in SWEEP_LIMITS:
        assert f"{limit // 60}m" in kop


def test_the_default_threshold_is_five_minutes() -> None:
    assert DEFAULT_IDLE_LIMIT == 300
    assert DEFAULT_IDLE_LIMIT in SWEEP_LIMITS


# --- per app en per venster --------------------------------------------------

from dataclasses import replace as _replace

from activity_report import UNKNOWN_APP, app_totals, as_payload, render_apps


def met_venster(sample: Sample, exe: str, title: str) -> Sample:
    return _replace(sample, exe=exe, title=title)


def test_parse_sample_reads_the_foreground_window() -> None:
    sample = parse_sample(
        {"t": START.isoformat(), "guid": KLIK, "exe": "chrome.exe", "title": "Inbox"}
    )
    assert sample is not None
    assert (sample.exe, sample.title) == ("chrome.exe", "Inbox")


def test_old_records_without_a_window_still_parse() -> None:
    sample = parse_sample({"t": START.isoformat(), "guid": KLIK})
    assert sample is not None
    assert (sample.exe, sample.title) == ("", "")


def test_time_per_app_and_per_window() -> None:
    samples = [met_venster(s, "chrome.exe", "Inbox") for s in reeks(10)]
    samples += [
        met_venster(meting(m), "code.exe", "opruimen.py")
        for m in range(11, 31)
    ]
    rows = {item.exe: item for item in app_totals(samples)}
    assert rows["chrome.exe"].seconds == 11 * 60
    assert rows["code.exe"].seconds == 19 * 60
    assert rows["code.exe"].windows == [("opruimen.py", 19 * 60)]


def test_time_per_app_uses_the_same_idle_threshold() -> None:
    samples = [met_venster(s, "chrome.exe", "Inbox") for s in reeks(10)]
    samples.append(met_venster(meting(11, idle=3600), "chrome.exe", "Inbox"))
    assert app_totals(samples)[0].seconds == 10 * 60


def test_sleep_is_not_counted_per_app_either() -> None:
    samples = [met_venster(s, "chrome.exe", "Inbox") for s in reeks(10)]
    samples += [
        met_venster(meting(m, awake=600 + (m - 70) * 60), "chrome.exe", "Inbox")
        for m in range(70, 76)
    ]
    assert app_totals(samples)[0].seconds == 15 * 60


def test_records_without_a_window_land_under_unknown() -> None:
    rows = app_totals(reeks(10))
    assert [(item.exe, item.seconds) for item in rows] == [(UNKNOWN_APP, 600)]


def test_render_apps_shows_apps_with_their_windows() -> None:
    samples = [met_venster(s, "chrome.exe", "Inbox") for s in reeks(10)]
    text = render_apps(app_totals(samples))
    assert "chrome.exe" in text
    assert "Inbox" in text
    assert "totaal" in text


def test_the_payload_carries_apps_too() -> None:
    samples = [met_venster(s, "chrome.exe", "Inbox") for s in reeks(10)]
    payload = as_payload(samples, START.date(), START.date(), DEFAULT_IDLE_LIMIT)
    assert payload["apps"] == [
        {"exe": "chrome.exe", "seconds": 600, "windows": [{"title": "Inbox", "seconds": 600}]}
    ]
