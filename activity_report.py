#!/usr/bin/env python3
"""Van ruwe metingen naar uren per project.

De stiltedrempel zit hier, niet in de meting. Elke meting bewaart hoe lang het
op dat moment stil was, dus je kan achteraf elke drempel over dezelfde dag
loslaten. Bijsturen kost dus geen week opnieuw meten: draai --sweep over
gisteren en kijk welke kolom overeenkomt met hoe je dag echt was.

Alles hier is rekenwerk op woordenboeken: geen Windows-API, geen bestanden, dus
volledig testbaar zonder te meten.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta

import activity_store
from texts import t

DEFAULT_IDLE_LIMIT = 300
SWEEP_LIMITS = (120, 300, 600, 900)
GAP_TOLERANCE = 2.5
MIN_REPORTED_SECONDS = 30
MIN_REPORTED_GAP = 120
# Metingen van voor 21/12/2026 kennen het venster vooraan niet.
# Ook in de --json-uitvoer: daarom geen vertaalbare tekst, alleen bij het tonen.
UNKNOWN_APP = "(onbekend)"
WINDOWS_PER_APP = 5
KEY_SEPARATOR = "\x1f"


@dataclass(frozen=True)
class Sample:
    moment: datetime
    run: str
    interval: int
    guid: str
    name: str
    idle: float
    awake: float
    exe: str = ""
    title: str = ""


@dataclass(frozen=True)
class Session:
    guid: str
    name: str
    start: datetime
    end: datetime

    @property
    def seconds(self) -> float:
        return (self.end - self.start).total_seconds()


@dataclass(frozen=True)
class Gap:
    start: datetime
    end: datetime
    slept: bool
    restarted: bool

    @property
    def seconds(self) -> float:
        return (self.end - self.start).total_seconds()


def parse_sample(record: dict) -> Sample | None:
    """Eén regel uit een dagbestand. None als hij onbruikbaar is."""
    try:
        moment = datetime.fromisoformat(str(record["t"]))
        guid = str(record["guid"])
    except (KeyError, TypeError, ValueError):
        return None
    if not guid:
        return None
    try:
        interval = int(record.get("iv", 60))
        idle = float(record.get("idle", 0.0))
        awake = float(record.get("awake", 0.0))
    except (TypeError, ValueError):
        return None
    return Sample(
        moment=moment,
        run=str(record.get("run", "")),
        interval=max(interval, 1),
        guid=guid,
        name=str(record.get("name", "")),
        idle=max(idle, 0.0),
        awake=awake,
        exe=str(record.get("exe", "") or ""),
        title=str(record.get("title", "") or ""),
    )


def load_samples(records) -> list[Sample]:
    samples = [parse_sample(item) for item in records]
    return sorted(
        (item for item in samples if item is not None), key=lambda item: item.moment
    )


def credited_seconds(prev: Sample, cur: Sample, idle_limit: float) -> float:
    """Hoeveel van het stuk tussen twee metingen telt als gewerkt.

    Was het bij de tweede meting nog geen idle_limit stil, dan telt het hele
    stuk mee: korte pauzes zijn werk. Was het langer stil, dan telt het tot de
    laatste invoer, en dus meestal niets meer.
    """
    span = (cur.moment - prev.moment).total_seconds()
    if span <= 0:
        return 0.0
    if cur.idle < idle_limit:
        return span
    last_input = cur.moment - timedelta(seconds=cur.idle)
    return max(0.0, min(span, (last_input - prev.moment).total_seconds()))


def is_gap(prev: Sample, cur: Sample) -> bool:
    """Zat er tussen twee metingen een stuk waarin niet gemeten is?"""
    if prev.run != cur.run:
        return True
    span = (cur.moment - prev.moment).total_seconds()
    return span > prev.interval * GAP_TOLERANCE


def group_by_run(samples: list[Sample]) -> list[list[Sample]]:
    """Metingen uit elkaar halen per meetproces, met de volgorde intact.

    Twee instanties tegelijk is geen theorie: er zijn twee startroutes, de
    installer kan autostart zetten, en de app verstopt zich in het systeemvak
    zodat een tweede start op een eerste lijkt. Hun metingen staan dan door
    elkaar in hetzelfde dagbestand. Wie dan gewoon opeenvolgende metingen paart,
    ziet bij elke stap een ander run-nummer, dus overal een gat, en rapporteert
    een volle werkdag als nul uur.
    """
    groups: dict[str, list[Sample]] = {}
    for sample in samples:
        groups.setdefault(sample.run, []).append(sample)
    return list(groups.values())


def merge_sessions(sessions: list[Session]) -> list[Session]:
    """Overlappende blokken van dezelfde desktop samenvoegen tot één.

    Draaiden er twee trackers tegelijk, dan hebben ze dezelfde werkelijkheid
    gemeten. Optellen zou de dag verdubbelen; de vereniging van de blokken
    houdt hem kloppend. Liepen ze na elkaar, dan overlapt er niets en verandert
    dit niets.
    """
    per_guid: dict[str, list[Session]] = {}
    for session in sessions:
        per_guid.setdefault(session.guid, []).append(session)
    merged: list[Session] = []
    for guid, items in per_guid.items():
        blok: Session | None = None
        for item in sorted(items, key=lambda entry: entry.start):
            if blok is not None and item.start <= blok.end:
                blok = Session(
                    guid=guid,
                    name=item.name or blok.name,
                    start=blok.start,
                    end=max(blok.end, item.end),
                )
                continue
            if blok is not None:
                merged.append(blok)
            blok = item
        if blok is not None:
            merged.append(blok)
    return sorted(merged, key=lambda entry: entry.start)


def build_sessions(
    samples: list[Sample], idle_limit: float = DEFAULT_IDLE_LIMIT
) -> list[Session]:
    """Aaneengesloten gewerkte blokken per desktop."""
    sessions: list[Session] = []
    for group in group_by_run(samples):
        sessions.extend(sessions_for_run(group, idle_limit))
    return merge_sessions(sessions)


def sessions_for_run(
    samples: list[Sample], idle_limit: float = DEFAULT_IDLE_LIMIT
) -> list[Session]:
    """De blokken binnen één meetproces, op volgorde."""
    sessions: list[Session] = []
    current: dict | None = None

    def close() -> None:
        nonlocal current
        if current is not None and current["end"] > current["start"]:
            sessions.append(
                Session(
                    guid=current["guid"],
                    name=current["name"],
                    start=current["start"],
                    end=current["end"],
                )
            )
        current = None

    for prev, cur in zip(samples, samples[1:]):
        if is_gap(prev, cur):
            close()
            continue
        span = (cur.moment - prev.moment).total_seconds()
        earned = credited_seconds(prev, cur, idle_limit)
        if earned <= 0:
            close()
            continue
        end = prev.moment + timedelta(seconds=earned)
        doorlopend = (
            current is not None
            and current["guid"] == prev.guid
            and current["end"] == prev.moment
        )
        if doorlopend:
            current["end"] = end  # type: ignore[index]
            current["name"] = prev.name  # type: ignore[index]
        else:
            close()
            current = {
                "guid": prev.guid,
                "name": prev.name,
                "start": prev.moment,
                "end": end,
            }
        if earned < span:
            close()
    close()
    return sessions


def covered_spans(samples: list[Sample]) -> list[tuple[datetime, datetime]]:
    """De stukken waarover werkelijk gemeten is, samengevoegd over alle runs.

    Twee trackers naast elkaar dekken hetzelfde stuk; dat mag geen gat heten
    alleen omdat het run-nummer verschilt.
    """
    spans: list[tuple[datetime, datetime]] = []
    for group in group_by_run(samples):
        for prev, cur in zip(group, group[1:]):
            if not is_gap(prev, cur):
                spans.append((prev.moment, cur.moment))
    merged: list[tuple[datetime, datetime]] = []
    for start, end in sorted(spans):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def classify_gap(samples: list[Sample], start: datetime, end: datetime) -> Gap:
    """Sliep de machine, of lag de tracker eruit?

    Liep de wandklok door terwijl de wakker-teller stilstond, dan sliep de
    machine. Kwam de meting terug onder een ander run-nummer, dan is het proces
    herstart. Beide tellen niet mee als werk, maar alleen het tweede is iets om
    op te lossen.
    """
    before = [item for item in samples if item.moment <= start]
    after = [item for item in samples if item.moment >= end]
    span = (end - start).total_seconds()
    if not before or not after:
        return Gap(start=start, end=end, slept=False, restarted=False)
    davor, danach = before[-1], after[0]
    zelfde_run = davor.run == danach.run
    return Gap(
        start=start,
        end=end,
        slept=zelfde_run and (danach.awake - davor.awake) < span / 2,
        restarted=not zelfde_run,
    )


def find_gaps(samples: list[Sample]) -> list[Gap]:
    """Stukken tussen de eerste en de laatste meting waarin niet gemeten is."""
    if len(samples) < 2:
        return []
    holes: list[tuple[datetime, datetime]] = []
    cursor = samples[0].moment
    for start, end in covered_spans(samples):
        if start > cursor:
            holes.append((cursor, start))
        cursor = max(cursor, end)
    if samples[-1].moment > cursor:
        holes.append((cursor, samples[-1].moment))
    return [classify_gap(samples, start, end) for start, end in holes]


def totals(sessions: list[Session]) -> list[tuple[str, str, float]]:
    """Seconden per desktop-GUID, met de laatst gebruikte naam, aflopend.

    Op GUID gesleuteld en niet op naam of nummer: hernoemen mag de historiek
    niet met terugwerkende kracht herschrijven, en een verwijderde desktop mag
    de rest niet doen opschuiven.
    """
    seconds: dict[str, float] = {}
    names: dict[str, str] = {}
    for session in sessions:
        seconds[session.guid] = seconds.get(session.guid, 0.0) + session.seconds
        if session.name:
            names[session.guid] = session.name
    ordered = sorted(seconds.items(), key=lambda item: item[1], reverse=True)
    return [(guid, names.get(guid, ""), value) for guid, value in ordered]


def sweep(
    samples: list[Sample], limits: tuple[int, ...] = SWEEP_LIMITS
) -> dict[int, list[tuple[str, str, float]]]:
    """Dezelfde dag onder verschillende stiltedrempels."""
    return {int(limit): totals(build_sessions(samples, limit)) for limit in limits}


@dataclass
class AppTotal:
    exe: str
    seconds: float
    windows: list[tuple[str, float]] = field(default_factory=list)


def rekeyed(samples: list[Sample], key) -> list[Sample]:
    """Dezelfde metingen, maar gegroepeerd op iets anders dan de desktop.

    Zo telt het overzicht per app met exact dezelfde regels als dat per
    desktop: dezelfde stiltedrempel, dezelfde gaten voor slaapstand en een
    herstarte tracker, dezelfde ontdubbeling van twee trackers tegelijk.
    """
    return [replace(item, guid=key(item), name=key(item)) for item in samples]


def app_key(sample: Sample) -> str:
    return sample.exe or UNKNOWN_APP


def window_key(sample: Sample) -> str:
    return app_key(sample) + KEY_SEPARATOR + sample.title


def app_totals(
    samples: list[Sample], idle_limit: float = DEFAULT_IDLE_LIMIT
) -> list[AppTotal]:
    """Tijd per app, het meeste eerst, met per app de vensters het meeste eerst."""
    apps = totals(build_sessions(rekeyed(samples, app_key), idle_limit))
    windows = totals(build_sessions(rekeyed(samples, window_key), idle_limit))
    result = [AppTotal(exe=key, seconds=value) for key, _name, value in apps]
    lookup = {item.exe: item for item in result}
    for key, _name, value in windows:
        exe, _sep, title = key.partition(KEY_SEPARATOR)
        if exe in lookup:
            lookup[exe].windows.append((title, value))
    return result


def render_apps(rows: list[AppTotal], per_app: int = WINDOWS_PER_APP) -> str:
    shown = [item for item in rows if item.seconds >= MIN_REPORTED_SECONDS]
    if not shown:
        return "  " + t("report.nothing")
    lines: list[str] = []
    for item in shown:
        name = t("report.unknown") if item.exe == UNKNOWN_APP else item.exe
        lines.append(f"  {name:<40}  {format_duration(item.seconds):>8}")
        if item.exe == UNKNOWN_APP:
            continue
        top = [entry for entry in item.windows if entry[1] >= MIN_REPORTED_SECONDS]
        for title, value in top[:per_app]:
            lines.append(f"      {(title or t('report.no_title'))[:36]:<36}  {format_duration(value):>8}")
        rest = sum(value for _title, value in item.windows[len(top[:per_app]):])
        if rest >= MIN_REPORTED_SECONDS:
            lines.append(f"      {t('report.other_windows'):<36}  {format_duration(rest):>8}")
    total = sum(item.seconds for item in rows)
    lines.append(f"  {t('report.total'):<40}  {format_duration(total):>8}")
    return "\n".join(lines)


def format_duration(seconds: float) -> str:
    minutes = int(round(seconds / 60.0))
    return t("report.duration", hours=minutes // 60, minutes=minutes % 60)


def label(guid: str, name: str) -> str:
    return name or t("report.desktop", id=guid[1:9])


def render_totals(rows: list[tuple[str, str, float]]) -> str:
    if not rows:
        return "  " + t("report.nothing")
    width = max([len(label(guid, name)) for guid, name, _value in rows] + [8])
    lines = [
        f"  {label(guid, name):<{width}}  {format_duration(value):>8}"
        for guid, name, value in rows
        if value >= MIN_REPORTED_SECONDS
    ]
    # Wat wegvalt krijgt een eigen regel: de getoonde regels moeten optellen
    # tot het totaal, anders lijkt er tijd te verdwijnen.
    rest = sum(
        value for _guid, _name, value in rows if value < MIN_REPORTED_SECONDS
    )
    if rest:
        lines.append(f"  {t('report.crumbs'):<{width}}  {format_duration(rest):>8}")
    total = sum(value for _guid, _name, value in rows)
    lines.append(f"  {t('report.total'):<{width}}  {format_duration(total):>8}")
    return "\n".join(lines)


def render_sweep(table: dict[int, list[tuple[str, str, float]]]) -> str:
    limits = sorted(table)
    if not limits:
        return "  " + t("report.nothing")
    names: dict[str, str] = {}
    for limit in limits:
        for guid, name, _value in table[limit]:
            if name or guid not in names:
                names[guid] = name
    lookup = {
        limit: {guid: value for guid, _name, value in rows}
        for limit, rows in table.items()
    }
    order = sorted(
        names,
        key=lambda guid: max(lookup[limit].get(guid, 0.0) for limit in limits),
        reverse=True,
    )
    width = max([len(label(guid, names[guid])) for guid in order] + [6])
    lines = ["  " + " " * width + "".join(f"  {limit // 60:>4}m" for limit in limits)]
    for guid in order:
        cells = "".join(
            f"  {format_duration(lookup[limit].get(guid, 0.0)):>5}" for limit in limits
        )
        lines.append(f"  {label(guid, names[guid]):<{width}}{cells}")
    slot = "".join(
        f"  {format_duration(sum(lookup[limit].values())):>5}" for limit in limits
    )
    lines.append(f"  {t('report.total'):<{width}}{slot}")
    return "\n".join(lines)


def gap_reason(gap: Gap) -> str:
    if gap.slept:
        return t("report.gap.sleep")
    if gap.restarted:
        return t("report.gap.restarted")
    return t("report.gap.none")


def render_gaps(gaps: list[Gap]) -> str:
    lines = [
        f"  {gap.start:%H:%M} - {gap.end:%H:%M}"
        f"  {format_duration(gap.seconds):>8}  {gap_reason(gap)}"
        for gap in gaps
        if gap.seconds >= MIN_REPORTED_GAP
    ]
    return "\n".join(lines) if lines else "  " + t("report.none")


def day_range(
    since: str | None, until: str | None, days: int | None, today: date | None = None
) -> tuple[date, date]:
    end_of_today = date.today() if today is None else today
    if days:
        return end_of_today - timedelta(days=max(days, 1) - 1), end_of_today
    start = date.fromisoformat(since) if since else end_of_today
    end = date.fromisoformat(until) if until else end_of_today
    return (start, end) if start <= end else (end, start)


def as_payload(
    samples: list[Sample], start: date, end: date, idle_limit: int
) -> dict:
    """De machineleesbare vorm, voor verwerking in een ander programma."""
    sessions = build_sessions(samples, idle_limit)
    return {
        "since": start.isoformat(),
        "until": end.isoformat(),
        "idle_limit": idle_limit,
        "projects": [
            {"guid": guid, "name": name, "seconds": round(value)}
            for guid, name, value in totals(sessions)
        ],
        "sessions": [
            {
                "id": f"{item.guid}:{item.start.isoformat(timespec='seconds')}",
                "guid": item.guid,
                "name": item.name,
                "start": item.start.isoformat(timespec="seconds"),
                "end": item.end.isoformat(timespec="seconds"),
                "seconds": round(item.seconds),
            }
            for item in sessions
        ],
        "apps": [
            {
                "exe": item.exe,
                "seconds": round(item.seconds),
                "windows": [
                    {"title": title, "seconds": round(value)}
                    for title, value in item.windows
                ],
            }
            for item in app_totals(samples, idle_limit)
        ],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=t("report.cli.description")
    )
    parser.add_argument("--since", metavar=t("report.cli.date"), help=t("report.cli.since"))
    parser.add_argument("--until", metavar=t("report.cli.date"), help=t("report.cli.until"))
    parser.add_argument("--days", type=int, help=t("report.cli.days"))
    parser.add_argument(
        "--idle",
        type=int,
        default=DEFAULT_IDLE_LIMIT,
        metavar=t("report.cli.seconds"),
        help=t("report.cli.idle", default=DEFAULT_IDLE_LIMIT),
    )
    parser.add_argument(
        "--sweep",
        action="store_true",
        help=t("report.cli.sweep"),
    )
    parser.add_argument(
        "--apps",
        action="store_true",
        help=t("report.cli.apps"),
    )
    parser.add_argument("--json", action="store_true", help=t("report.cli.json"))
    args = parser.parse_args(argv)

    start, end = day_range(args.since, args.until, args.days)
    samples = load_samples(activity_store.iter_records(start, end))
    if not samples:
        print(
            t("report.no_samples", start=start, end=end, folder=activity_store.activity_dir()),
            file=sys.stderr,
        )
        return 1

    if args.json:
        print(
            json.dumps(
                as_payload(samples, start, end, args.idle),
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0

    bereik = f"{start}" if start == end else t("report.range", start=start, end=end)
    print(t("report.measured", range=bereik, count=len(samples)))
    print()
    if args.apps:
        print(t("report.title.apps", minutes=args.idle // 60))
        print(render_apps(app_totals(samples, args.idle)))
    elif args.sweep:
        print(t("report.title.sweep"))
        print(render_sweep(sweep(samples)))
        print()
        print(t("report.sweep.question"))
        print(t("report.sweep.hint"))
    else:
        print(t("report.title.projects", minutes=args.idle // 60))
        print(render_totals(totals(build_sessions(samples, args.idle))))
    print()
    print(t("report.title.gaps"))
    print(render_gaps(find_gaps(samples)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
