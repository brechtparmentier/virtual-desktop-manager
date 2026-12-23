"""Bepalen of en hoe een venster terug te openen is.

Alles hier is zuiver: het werkt op het exe-pad, de venstertitel en de
opdrachtregel, en vraagt het bestandssysteem alleen via `exists`. Zo is elke
regel te testen met verzonnen titels.

Een regel geeft liever "zelf openen" dan een gok. Een verkeerd bestand openen
kost meer aandacht dan een titel in een lijstje.
"""

from __future__ import annotations

import json
import re
import shlex
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path, PureWindowsPath
from urllib.parse import unquote, urlparse

from parking_store import Reopen

Exists = Callable[[str], bool]

BROWSERS = {"chrome", "msedge", "firefox", "brave", "opera", "vivaldi", "arc"}
TERMINALS = {
    "windowsterminal",
    "wt",
    "pwsh",
    "powershell",
    "cmd",
    "conhost",
    "openconsole",
}
EDITORS = {"code": "VS Code", "code - insiders": "VS Code", "cursor": "Cursor"}
EXPLORER_SUFFIXES = (" - Verkenner", " - File Explorer")
# Titels krijgen bij niet-bewaarde wijzigingen een sterretje of bolletje vooraan.
_DIRTY = re.compile(r"^[*●•]\s*")


@dataclass(frozen=True)
class EditorWindow:
    """Een venster uit de storage.json van VS Code of Cursor."""

    label: str
    target: str
    workspace: bool
    remote: bool


def program_key(exe_path: str, process_name: str = "") -> str:
    name = PureWindowsPath(exe_path).stem if exe_path else process_name
    return name.strip().lower()


def _absolute(text: str) -> bool:
    path = PureWindowsPath(text)
    return bool(path.drive) and path.is_absolute() or text.startswith("\\\\")


def split_command_line(command_line: str) -> list[str]:
    """Een Windows-opdrachtregel in stukken; aanhalingstekens vallen weg."""
    try:
        return shlex.split(command_line, posix=False)
    except ValueError:
        return command_line.split()


def _unquote(part: str) -> str:
    return part.strip().strip('"').strip()


def file_from_command_line(
    command_line: str, title: str, exists: Exists
) -> str | None:
    """Het bestand uit de opdrachtregel, maar enkel als de titel het noemt.

    Word en Excel openen een tweede document in hetzelfde proces: de
    opdrachtregel noemt dan het eerste bestand, terwijl dit venster een ander
    toont. De naamtoets in de titel vangt dat op.
    """
    parts = [_unquote(part) for part in split_command_line(command_line)[1:]]
    lowered_title = title.lower()
    for part in reversed(parts):
        if not part or part.startswith(("/", "-")) or not _absolute(part):
            continue
        path = PureWindowsPath(part)
        if path.suffix.lower() in {".exe", ".dll", ""}:
            continue
        if path.name.lower() not in lowered_title and path.stem.lower() not in lowered_title:
            continue
        if exists(part):
            return part
    return None


def looks_unsaved(title: str) -> bool:
    """Een sterretje of bolletje vooraan: dit venster vraagt allicht om op te slaan."""
    return bool(_DIRTY.match(title.strip()))


def _strip_dirty(title: str) -> str:
    return _DIRTY.sub("", title.strip())


def notepadpp_file(title: str) -> str | None:
    """Notepad++: 'D:\\map\\bestand.txt - Notepad++'."""
    text = _strip_dirty(title)
    marker = " - Notepad++"
    if marker not in text:
        return None
    candidate = text.split(marker)[0].strip()
    return candidate if _absolute(candidate) else None


def notepad3_file(title: str) -> str | None:
    """Notepad3: 'bestand.txt [D:\\map] - Notepad3'."""
    match = re.match(r"^(.+?) \[(.+)\] - Notepad3", _strip_dirty(title))
    if not match:
        return None
    folder = match.group(2).strip()
    if not _absolute(folder):
        return None
    return str(PureWindowsPath(folder) / match.group(1).strip())


def explorer_folder(title: str) -> str | None:
    """Verkenner met het volledige pad in de titelbalk."""
    for suffix in EXPLORER_SUFFIXES:
        if title.endswith(suffix):
            candidate = title[: -len(suffix)].strip()
            return candidate if _absolute(candidate) else None
    return None


def _uri_to_target(uri: str) -> tuple[str, bool]:
    """file:///d%3A/map wordt D:\\map; een remote-URI blijft een URI."""
    parsed = urlparse(uri)
    if parsed.scheme != "file":
        return uri, True
    path = unquote(parsed.path)
    if re.match(r"^/[A-Za-z]:", path):
        # VS Code schrijft de schijfletter klein: d%3A wordt D:.
        path = path[1].upper() + path[2:]
    return str(PureWindowsPath(path)), False


def _editor_entry(window: object) -> EditorWindow | None:
    if not isinstance(window, dict):
        return None
    workspace = window.get("workspaceIdentifier")
    if isinstance(workspace, dict) and isinstance(workspace.get("configURIPath"), str):
        target, remote = _uri_to_target(workspace["configURIPath"])
        stem = PureWindowsPath(unquote(urlparse(workspace["configURIPath"]).path)).stem
        return EditorWindow(f"{stem} (Workspace)", target, True, remote)
    folder = window.get("folder")
    if isinstance(folder, str):
        target, remote = _uri_to_target(folder)
        name = PureWindowsPath(unquote(urlparse(folder).path)).name
        return EditorWindow(name, target, False, remote)
    return None


def editor_windows(storage: object) -> list[EditorWindow]:
    """De open vensters uit de inhoud van storage.json."""
    if not isinstance(storage, dict):
        return []
    state = storage.get("windowsState")
    if not isinstance(state, dict):
        return []
    raw = list(state.get("openedWindows") or [])
    raw.append(state.get("lastActiveWindow"))
    found: list[EditorWindow] = []
    for item in raw:
        entry = _editor_entry(item)
        if entry is not None and entry not in found:
            found.append(entry)
    return found


def read_editor_windows(storage_path: Path) -> list[EditorWindow]:
    try:
        return editor_windows(json.loads(storage_path.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return []


def match_editor_window(
    title: str, candidates: Iterable[EditorWindow]
) -> EditorWindow | None:
    """Zoek het VS Code-venster bij een titel.

    De titel is 'bestand - map - profiel - Visual Studio Code', met
    ' [SSH: host]' achter de map bij een remote venster. Een onderdeel moet
    exact het label zijn (of ermee beginnen, voor dat remote-achtervoegsel),
    zodat 'repo' niet 'repo-oud' vangt.
    """
    segments = [segment.strip() for segment in _strip_dirty(title).split(" - ")]
    matches = []
    for candidate in candidates:
        label = candidate.label
        for segment in segments:
            if segment == label or segment.startswith(label + " ["):
                matches.append(candidate)
                break
    unique = {(match.target, match.workspace) for match in matches}
    return matches[0] if len(unique) == 1 else None


def read_typora_recent(history_path: Path) -> list[str]:
    """Recent geopende bestanden uit Typora's history.data (hex-gecodeerde JSON)."""
    try:
        raw = bytes.fromhex(history_path.read_text(encoding="ascii").strip())
        data = json.loads(raw.decode("utf-8"))
    except (OSError, ValueError, UnicodeDecodeError):
        return []
    documents = data.get("recentDocument") if isinstance(data, dict) else None
    if not isinstance(documents, list):
        return []
    return [
        item["path"]
        for item in documents
        if isinstance(item, dict) and isinstance(item.get("path"), str)
    ]


def file_from_recent(
    title: str, recent: Iterable[str], exists: Exists
) -> str | None:
    """Het recente bestand waarvan de naam vooraan de titel staat.

    Typora toont alleen 'naam.md - Typora'. Twee recente bestanden met
    dezelfde naam in andere mappen: dan gokken we niet.
    """
    name = _strip_dirty(title).rsplit(" - ", 1)[0].strip().lower()
    if not name:
        return None
    matches = {
        path
        for path in recent
        if PureWindowsPath(path).name.lower() == name and exists(path)
    }
    return matches.pop() if len(matches) == 1 else None


def editor_command(exe_path: str, window: EditorWindow) -> tuple[str, ...]:
    if not window.remote:
        return (exe_path, window.target)
    flag = "--file-uri" if window.workspace else "--folder-uri"
    return (exe_path, flag, window.target)


def decide_reopen(
    *,
    exe_path: str,
    process_name: str,
    title: str,
    command_line: str = "",
    editor_candidates: Iterable[EditorWindow] = (),
    recent_documents: Iterable[str] = (),
    exists: Exists,
) -> Reopen:
    """De kern: wat doen we met dit venster bij het terughalen?"""
    key = program_key(exe_path, process_name)
    if key in BROWSERS:
        return Reopen(reason="Tabbladen kan ik niet terugzetten: open ze zelf.")
    if key in TERMINALS:
        return Reopen(reason="Een terminal start ik niet opnieuw.")
    if not exe_path:
        return Reopen(reason="Programma onbekend.")

    if key in EDITORS:
        window = match_editor_window(title, editor_candidates)
        if window is None:
            return Reopen(reason=f"Map van dit {EDITORS[key]}-venster niet gevonden.")
        if not window.remote and not exists(window.target):
            return Reopen(reason=f"{window.target} bestaat niet meer.")
        return Reopen(
            command=editor_command(exe_path, window),
            label=f"{EDITORS[key]}: {window.target}",
        )

    if key == "explorer":
        folder = explorer_folder(title)
        if folder and exists(folder):
            return Reopen(command=(exe_path, folder), label=f"Verkenner: {folder}")
        return Reopen(reason="Map niet uit de titel te halen.")

    path = None
    if key == "notepad++":
        path = notepadpp_file(title)
    elif key == "notepad3":
        path = notepad3_file(title)
    if path and exists(path):
        return Reopen(command=(exe_path, path), label=path)

    path = file_from_command_line(command_line, title, exists)
    if path:
        return Reopen(command=(exe_path, path), label=path)
    path = file_from_recent(title, recent_documents, exists)
    if path:
        return Reopen(command=(exe_path, path), label=path)
    return Reopen(reason="Geen bestand gevonden om mee te openen.")
