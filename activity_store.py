"""Dagbestanden met ruwe metingen: append-only, want dit zijn gewerkte uren.

Nadrukkelijk niet de rotatie van app_log.py: die gooit het bestand weg boven de
limiet. Prima voor een logvenster, dataverlies voor tijdregistratie. Hier krijgt
elke dag zijn eigen bestand en wordt er nooit iets verwijderd.

Elke regel beschrijft zichzelf volledig, inclusief het meetinterval. Twee
instanties of een herstart met andere instellingen kunnen dan door elkaar in
hetzelfde bestand staan zonder dat de rapportage ernaast zit.
"""

from __future__ import annotations

import json
import os
from collections.abc import Iterator, Mapping
from datetime import date, datetime, timedelta
from pathlib import Path

CONFIG_DIR_NAME = "VirtualDesktopManager"
ACTIVITY_DIR_NAME = "activity"


def activity_dir(env: Mapping[str, str] | None = None) -> Path:
    env_map = os.environ if env is None else env
    appdata = env_map.get("APPDATA")
    root = Path(appdata) if appdata else Path.home()
    return root / CONFIG_DIR_NAME / ACTIVITY_DIR_NAME


def day_file(day: date, base: Path | None = None) -> Path:
    root = activity_dir() if base is None else base
    return root / f"{day:%Y-%m-%d}.jsonl"


def make_record(
    *,
    moment: datetime,
    guid: str,
    name: str,
    idle: float,
    awake: float,
    interval: int,
    run: str,
    extra: Mapping[str, object] | None = None,
) -> dict:
    """Eén meting. Kort gehouden, want er komt er elke minuut een.

    `extra` voegt optionele velden toe: `exe` en `title` van het venster
    vooraan en `commit` (procent van de commitlimiet). Oudere regels hebben ze
    niet; wie leest, moet dus altijd zonder kunnen.
    """
    record = {
        "t": moment.isoformat(timespec="seconds"),
        "run": run,
        "iv": int(interval),
        "guid": guid,
        "name": name,
        "idle": round(float(idle), 1),
        "awake": round(float(awake), 1),
    }
    for key, value in (extra or {}).items():
        if value is not None and value != "":
            record[key] = value
    return record


def append_record(record: Mapping[str, object], base: Path | None = None) -> Path | None:
    """Schrijf een meting weg. None als het niet lukt; meten mag nooit crashen."""
    moment = record.get("t")
    try:
        day = datetime.fromisoformat(str(moment)).date()
    except (TypeError, ValueError):
        day = datetime.now().date()
    target = day_file(day, base)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    except OSError:
        return None
    return target


def iter_records(
    start: date, end: date, base: Path | None = None
) -> Iterator[dict]:
    """Alle metingen van start tot en met end. Kapotte regels worden overgeslagen.

    Een halve regel achteraan is normaal na een harde afsluiting; die mag de
    rest van de dag niet onbruikbaar maken.
    """
    day = start
    while day <= end:
        target = day_file(day, base)
        day += timedelta(days=1)
        if not target.is_file():
            continue
        try:
            text = target.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for line in text.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(record, dict) and "t" in record:
                yield record


def available_days(base: Path | None = None) -> list[date]:
    """Welke dagen er al gemeten zijn, oplopend."""
    root = activity_dir() if base is None else base
    days: list[date] = []
    try:
        entries = sorted(root.glob("*.jsonl"))
    except OSError:
        return days
    for entry in entries:
        try:
            days.append(date.fromisoformat(entry.stem))
        except ValueError:
            continue
    return days
