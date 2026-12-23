"""De vraag "mag dit dicht?" bij geheugendruk.

Wanneer de commit boven 85 % van de limiet komt, zoekt dit hooguit drie dingen
die je waarschijnlijk niet mist: een desktop die al 2 uur niet vooraan stond,
of een app die 2 uur niet vooraan stond en bijna geen CPU gebruikt. De vraag
zelf staat in de GUI; hier zit alleen de keuze en het log.

Niets hier sluit iets op eigen houtje. Sluiten gebeurt pas na een klik, en dan
met WM_CLOSE zoals het kruisje (parking.close_windows), nooit hard.

Elke vraag en elk antwoord komt in activity/opruim-<datum>.jsonl. Zo
kan een ander programma geheugenpieken naast gebruik leggen.

Het zuivere deel (keuze, log) is zonder Windows te testen; het Windows-deel
onderaan meet alleen.
"""

from __future__ import annotations

import ctypes
import json
import os
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path

import activity_store
from process_info import program_name
from texts import t

THRESHOLD = 85.0
COOLDOWN = timedelta(minutes=30)
UNUSED_FOR = timedelta(hours=2)
MAX_CANDIDATES = 3
# Procent van de hele machine, zoals Taakbeheer het toont.
CPU_LIMIT = 1.0
# Kleiner dan dit is de moeite van de vraag niet waard.
MIN_BYTES = 300 * 1024 * 1024
CLAUDE_SESSION_LIMIT = 6
LOG_PREFIX = "opruim-"

# Nooit voorstellen. Op naam, in kleine letters.
PROTECTED_NAMES = frozenset(
    {
        "keepassxc.exe",
        # In een terminal kan een script of taak draaien die je niet ziet.
        "pwsh.exe",
        "powershell.exe",
        # Claude-sessies worden geteld, niet gesloten.
        "claude.exe",
    }
)
PROTECTED_PREFIXES = ("logioptionsplus", "logi_")

KEEP = "laat staan"
PARK = "parkeren"
CLOSE = "sluiten"
IGNORED = "genegeerd"
# KEEP, PARK, CLOSE, IGNORED en NAMELESS staan zo in het log, dat
# ook een ander programma kan lezen. Ze blijven in elke taal gelijk; de GUI toont er
# een eigen tekst voor.
NAMELESS = "Desktop zonder naam"


# ---------------------------------------------------------------- zuiver deel


@dataclass(frozen=True)
class AppGroup:
    """Eén programma met al zijn processen, zoals process_info het groepeert."""

    exe: str
    path: str
    bytes: int
    pids: tuple[int, ...]
    hwnds: tuple[int, ...]
    guids: tuple[str, ...]
    cpu: float | None = None
    # Per venster uit hwnds het proces, in dezelfde volgorde.
    owners: tuple[int, ...] = ()
    # Een beschermd programma ergens in de procesboom: Windows Terminal met
    # pwsh of een Claude-sessie erin, VS Code met een Claude-terminal...
    # WM_CLOSE op de host sluit alles wat erin draait.
    hosts_protected: bool = False
    # Herkenbare naam voor in de vraag; leeg = de bestandsnaam.
    name: str = ""


@dataclass(frozen=True)
class DesktopState:
    guid: str
    name: str
    bytes: int
    # Er staat een venster op van iets beschermds (of iets dat beschermds
    # draait): parkeren zou dat mee sluiten.
    hosts_protected: bool = False


@dataclass(frozen=True)
class Candidate:
    kind: str  # "desktop" of "app"
    label: str
    bytes: int
    last_seen: datetime | None
    guid: str = ""
    exe: str = ""
    hwnds: tuple[int, ...] = ()
    # Per venster uit hwnds het proces, in dezelfde volgorde.
    owners: tuple[int, ...] = ()
    # De naam voor in het log, als die niet gelijk is aan wat je ziet.
    log_label: str = ""

    @property
    def log_name(self) -> str:
        return self.exe or self.log_label or self.label

    @property
    def action(self) -> str:
        return PARK if self.kind == "desktop" else CLOSE


@dataclass
class Survey:
    """Alles wat de vraag nodig heeft, uit één meting."""

    moment: datetime
    used: int
    limit: int
    candidates: list[Candidate] = field(default_factory=list)
    claude_sessions: int = 0

    @property
    def percent(self) -> float:
        return round(100.0 * self.used / self.limit, 1) if self.limit else 0.0

    @property
    def claude_line(self) -> str:
        if self.claude_sessions <= CLAUDE_SESSION_LIMIT:
            return ""
        return t("question.claude", count=self.claude_sessions)

    @property
    def worth_asking(self) -> bool:
        return bool(self.candidates or self.claude_line)


def gigabytes(value: int) -> float:
    return round(value / 1024**3, 1)


def is_protected(exe: str, path: str = "", windows_dir: str = "") -> bool:
    """Logi Options+, KeePassXC, Windows zelf, pwsh en Claude: nooit voorstellen."""
    name = exe.lower()
    if not name or name in PROTECTED_NAMES or name.startswith(PROTECTED_PREFIXES):
        return True
    root = (windows_dir or os.environ.get("SystemRoot") or r"C:\Windows").lower()
    root = root.rstrip("\\") + "\\"
    return path.lower().startswith(root)


@dataclass
class Seen:
    """Wanneer stond elke desktop en elk programma voor het laatst vooraan?

    Met de oudste meting van elk: zonder 2 uur meetgeschiedenis valt er niets
    te zeggen over "2 uur niet gebruikt". Het venster vooraan wordt pas sinds
    21/12/2026 gemeten, dus voor apps telt alleen de geschiedenis met `exe`.
    """

    desktops: dict[str, datetime] = field(default_factory=dict)
    apps: dict[str, datetime] = field(default_factory=dict)
    earliest: datetime | None = None
    earliest_app: datetime | None = None


def guards_tree(names_and_paths: Iterable[tuple[str, str]]) -> bool:
    """Draait er in deze procesboom iets dat nooit dicht mag?

    Bewust zonder de Windows-map: een Verkenner-venster op een desktop mag het
    parkeren van die desktop niet tegenhouden.
    """
    for name, path in names_and_paths:
        lowered = name.lower()
        if lowered in PROTECTED_NAMES or lowered.startswith(PROTECTED_PREFIXES):
            return True
        if is_claude_session(path):
            return True
    return False


def last_seen(records: Iterable[Mapping]) -> Seen:
    seen = Seen()
    desktops, apps = seen.desktops, seen.apps
    earliest: datetime | None = None
    earliest_app: datetime | None = None
    for record in records:
        try:
            moment = datetime.fromisoformat(str(record["t"]))
        except (KeyError, TypeError, ValueError):
            continue
        if earliest is None or moment < earliest:
            earliest = moment
        guid = str(record.get("guid", "")).upper()
        if guid and (guid not in desktops or desktops[guid] < moment):
            desktops[guid] = moment
        exe = str(record.get("exe", "") or "").lower()
        if exe and (earliest_app is None or moment < earliest_app):
            earliest_app = moment
        if exe and (exe not in apps or apps[exe] < moment):
            apps[exe] = moment
    seen.earliest, seen.earliest_app = earliest, earliest_app
    return seen


def _unused(seen: datetime | None, now: datetime) -> bool:
    return seen is None or now - seen >= UNUSED_FOR


def pick_candidates(
    *,
    now: datetime,
    desktops: Sequence[DesktopState],
    apps: Sequence[AppGroup],
    seen: Seen,
    current_guid: str = "",
    windows_dir: str = "",
    limit: int = MAX_CANDIDATES,
) -> list[Candidate]:
    """Hooguit `limit` kandidaten, het zwaarste eerst."""
    def enough(since: datetime | None) -> bool:
        return since is not None and now - since >= UNUSED_FOR

    found: list[Candidate] = []
    parked_guids: set[str] = set()
    for desktop in desktops if enough(seen.earliest) else ():
        guid = desktop.guid.upper()
        if guid == current_guid.upper() or desktop.bytes < MIN_BYTES:
            continue
        if desktop.hosts_protected:
            continue
        visited = seen.desktops.get(guid)
        if not _unused(visited, now):
            continue
        parked_guids.add(guid)
        found.append(
            Candidate(
                kind="desktop",
                label=desktop.name or t("question.nameless"),
                log_label=desktop.name or NAMELESS,
                bytes=desktop.bytes,
                last_seen=visited,
                guid=guid,
            )
        )
    for app in apps if enough(seen.earliest_app) else ():
        exe = app.exe.lower()
        if app.bytes < MIN_BYTES or is_protected(exe, app.path, windows_dir):
            continue
        if app.hosts_protected:
            continue
        if app.cpu is None or app.cpu >= CPU_LIMIT:
            continue
        front = seen.apps.get(exe)
        if not _unused(front, now):
            continue
        # Staat alles van deze app op een desktop die al voorgesteld wordt,
        # dan zou het geheugen dubbel in de lijst staan.
        if app.guids and {g.upper() for g in app.guids} <= parked_guids:
            continue
        found.append(
            Candidate(
                kind="app",
                label=app.name or program_name(exe),
                bytes=app.bytes,
                last_seen=front,
                exe=exe,
                hwnds=tuple(app.hwnds),
                owners=tuple(app.owners),
            )
        )
    found.sort(key=lambda item: item.bytes, reverse=True)
    return found[:limit]


def should_ask(percent: float | None, last_asked: datetime | None, now: datetime) -> bool:
    if percent is None or percent < THRESHOLD:
        return False
    return last_asked is None or now - last_asked >= COOLDOWN


def cpu_percent(
    before: Mapping[int, int],
    after: Mapping[int, int],
    pids: Iterable[int],
    seconds: float,
    cpus: int,
) -> float | None:
    """Gemiddeld CPU-gebruik van een groep processen, in % van de hele machine.

    De tijden zijn in eenheden van 100 ns, zoals GetProcessTimes ze geeft. Een
    proces dat er bij de eerste meting nog niet was, telt niet mee.
    """
    if seconds <= 0 or cpus <= 0:
        return None
    used = 0
    for pid in pids:
        if pid in before and pid in after:
            used += max(after[pid] - before[pid], 0)
    return round(100.0 * (used / 10_000_000) / (seconds * cpus), 2)


def is_claude_session(path: str) -> bool:
    """Een Claude Code-sessie: claude.exe, maar niet de desktopapp zelf.

    De desktopapp staat onder WindowsApps\\Claude_...; elke sessie start een
    eigen claude.exe uit Roaming\\Claude\\claude-code of uit een CLI-installatie.
    """
    lowered = path.lower().replace("/", "\\")
    if not lowered.endswith("\\claude.exe"):
        return False
    return "\\windowsapps\\" not in lowered


# ---------------------------------------------------------------- het log


def log_file(day: date, base: Path | None = None) -> Path:
    root = activity_store.activity_dir() if base is None else base
    return root / f"{LOG_PREFIX}{day:%Y-%m-%d}.jsonl"


def append_log(record: Mapping[str, object], base: Path | None = None) -> Path | None:
    """Eén regel erbij. None als het niet lukt; loggen mag de app niet stoppen."""
    try:
        day = datetime.fromisoformat(str(record["t"])).date()
    except (KeyError, TypeError, ValueError):
        day = datetime.now().date()
    target = log_file(day, base)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    except OSError:
        return None
    return target


def question_record(survey: Survey) -> dict:
    return {
        "t": survey.moment.isoformat(timespec="seconds"),
        "soort": "vraag",
        "commit": survey.percent,
        "gebruikt_gb": gigabytes(survey.used),
        "limiet_gb": gigabytes(survey.limit),
        "claude_sessies": survey.claude_sessions,
        "kandidaten": [
            {
                "soort": item.kind,
                "app": item.log_name,
                "gb": gigabytes(item.bytes),
                "laatst_vooraan": item.last_seen.isoformat(timespec="seconds")
                if item.last_seen
                else None,
            }
            for item in survey.candidates
        ],
    }


def answer_record(moment: datetime, candidate: Candidate, choice: str) -> dict:
    return {
        "t": moment.isoformat(timespec="seconds"),
        "soort": "antwoord",
        "app": candidate.log_name,
        "desktop": candidate.guid or None,
        "gb": gigabytes(candidate.bytes),
        "keuze": choice,
    }


def result_record(moment: datetime, candidate: Candidate, still_open: int) -> dict:
    return {
        "t": moment.isoformat(timespec="seconds"),
        "soort": "resultaat",
        "app": candidate.log_name,
        "gesloten": len(candidate.hwnds) - still_open,
        "nog_open": still_open,
    }


def last_question(base: Path | None = None, today: date | None = None) -> datetime | None:
    """Wanneer kwam de laatste vraag? Zo overleeft de 30 minuten een herstart."""
    day = today or date.today()
    latest: datetime | None = None
    for current in (day - timedelta(days=1), day):
        target = log_file(current, base)
        try:
            lines = target.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        for line in lines:
            try:
                record = json.loads(line)
                if record.get("soort") not in ("vraag", "druk"):
                    continue
                moment = datetime.fromisoformat(str(record["t"]))
            except (ValueError, TypeError, KeyError, AttributeError):
                continue
            if latest is None or moment > latest:
                latest = moment
    return latest


# ---------------------------------------------------------------- Windows-deel


class FILETIME(ctypes.Structure):
    _fields_ = [("low", ctypes.c_uint32), ("high", ctypes.c_uint32)]


def _filetime(value: FILETIME) -> int:
    return (value.high << 32) | value.low


def process_cpu_times(pids: Iterable[int]) -> dict[int, int]:
    """Gebruikte CPU-tijd (kernel + gebruiker) per proces, in 100 ns."""
    from process_info import _get_api, _open

    kernel32, _ntdll = _get_api()
    times: dict[int, int] = {}
    for pid in pids:
        handle = _open(pid)
        if not handle:
            continue
        try:
            created, ended, kernel, user = FILETIME(), FILETIME(), FILETIME(), FILETIME()
            if kernel32.GetProcessTimes(
                handle,
                ctypes.byref(created),
                ctypes.byref(ended),
                ctypes.byref(kernel),
                ctypes.byref(user),
            ):
                times[pid] = _filetime(kernel) + _filetime(user)
        finally:
            kernel32.CloseHandle(handle)
    return times


def cpu_snapshot() -> dict[int, int]:
    from process_info import process_table

    return process_cpu_times(process_table())


def survey(
    *,
    own_pid: int,
    cpu_before: Mapping[int, int],
    cpu_seconds: float,
    now: datetime | None = None,
) -> Survey:
    """Meet alles wat de vraag nodig heeft. Draait in een achtergrondthread."""
    import activity_capture
    from parking import window_pid
    from process_info import (
        exe_path,
        file_description,
        group_root,
        memory_by_desktop,
        private_bytes,
        process_table,
    )
    from window_preview import list_open_windows

    moment = now or datetime.now().astimezone()
    commit = activity_capture.commit_bytes() or (0, 0)
    order = activity_capture.desktop_order()
    names = activity_capture.desktop_names()
    current = activity_capture.current_desktop_guid() or ""

    windows = [
        (window.desktop_guid.upper(), window_pid(window.hwnd), window.hwnd)
        for window in list_open_windows(exclude_pid=own_pid)
    ]
    table = process_table()
    private = {pid: private_bytes(pid) for pid in table}
    report = memory_by_desktop([(g, p) for g, p, _h in windows], table, private, order)
    cpu_after = process_cpu_times(table)

    # Programma's: per groep (zoals in het geheugenoverzicht), met al hun vensters.
    groups: dict[int, dict] = {}
    for guid, pid, hwnd in windows:
        if pid == own_pid:
            continue
        root = group_root(pid, table)
        group = groups.setdefault(root, {"hwnds": [], "owners": [], "guids": set(), "pid": pid})
        group["hwnds"].append(hwnd)
        group["owners"].append(pid)
        group["guids"].add(guid)
    children: dict[int, list[int]] = {}
    for entry in table.values():
        if entry.parent != entry.pid:
            children.setdefault(entry.parent, []).append(entry.pid)

    def tree(root: int) -> list[int]:
        found, stack, seen = [], [root], set()
        while stack:
            pid = stack.pop()
            if pid in seen:
                continue
            seen.add(pid)
            found.append(pid)
            stack.extend(children.get(pid, ()))
        return found

    cpus = os.cpu_count() or 1
    paths: dict[int, str] = {}

    def path_of(pid: int) -> str:
        if pid not in paths:
            paths[pid] = exe_path(pid)
        return paths[pid]

    apps: list[AppGroup] = []
    guarded_desktops: set[str] = set()
    for root, group in groups.items():
        entry = table.get(root)
        if entry is None:
            continue
        pids = tree(root) if entry.name.lower() != "explorer.exe" else [root]
        guarded = guards_tree(
            (table[pid].name, path_of(pid)) for pid in pids if pid in table
        )
        if guarded:
            guarded_desktops.update(group["guids"])
        apps.append(
            AppGroup(
                exe=entry.name.lower(),
                path=path_of(root),
                bytes=report.per_pid.get(group["pid"], 0),
                pids=tuple(pids),
                hwnds=tuple(group["hwnds"]),
                owners=tuple(group["owners"]),
                guids=tuple(sorted(group["guids"])),
                cpu=cpu_percent(cpu_before, cpu_after, pids, cpu_seconds, cpus),
                hosts_protected=guarded,
                name=program_name(entry.name, file_description(path_of(root))),
            )
        )

    desktops = [
        DesktopState(
            guid=guid.upper(),
            name=names.get(guid.upper(), ""),
            bytes=report.per_desktop.get(guid.upper(), 0),
            hosts_protected=guid.upper() in guarded_desktops,
        )
        for guid in order
    ]
    day = moment.date()
    records = activity_store.iter_records(day - timedelta(days=1), day)
    candidates = pick_candidates(
        now=moment,
        desktops=desktops,
        apps=apps,
        seen=last_seen(records),
        current_guid=current,
    )
    sessions = sum(
        1
        for pid, entry in table.items()
        if entry.name.lower() == "claude.exe" and is_claude_session(path_of(pid))
    )
    return Survey(
        moment=moment,
        used=commit[0],
        limit=commit[1],
        candidates=candidates,
        claude_sessions=sessions,
    )
