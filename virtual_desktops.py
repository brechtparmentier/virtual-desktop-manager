#!/usr/bin/env python3
"""Beheer Windows virtuele desktops via de VirtualDesktop-module."""

from __future__ import annotations

import argparse
import base64
import binascii
import json
import os
import queue
import re
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Protocol, Sequence

from texts import t

APP_VERSION = "1.5.0"
DEFAULT_DESKTOP_NAMES = [name.strip() for name in t("layout.defaults").split(",")]
CONFIG_DIR_NAME = "VirtualDesktopManager"
def build_sha() -> str:
    """De git-SHA die het bouwscript in deze build stempelde.

    Leeg bij een gewone broncheckout: build_info.py maakt de spec alleen bij
    het bouwen aan.
    """
    try:
        from build_info import GIT_SHA  # type: ignore[import-not-found]
    except ImportError:
        return ""
    return str(GIT_SHA).strip()


def version_label() -> str:
    """Versie zoals we ze tonen: 1.1.0+ab12cd3, of enkel 1.1.0 zonder stempel."""
    sha = build_sha()
    return f"{APP_VERSION}+{sha}" if sha else APP_VERSION


def version_tuple(text: str | None = None) -> tuple[int, int, int, int]:
    """APP_VERSION als de vier 16-bits getallen die een Windows-resource wil.

    Alleen de leidende cijfers van elk deel tellen, zodat een suffix als
    '1.0.0-rc1' niet als (1, 0, 1, 0) eindigt.
    """
    source = APP_VERSION if text is None else text
    parts: list[int] = []
    for chunk in source.split(".")[:4]:
        digits = ""
        for char in chunk:
            if not char.isdigit():
                break
            digits += char
        parts.append(min(int(digits), 65535) if digits else 0)
    while len(parts) < 4:
        parts.append(0)
    return (parts[0], parts[1], parts[2], parts[3])


POWERSHELL_EXECUTABLES = ("powershell.exe", "pwsh.exe")
MODULE_MISSING_MARKER = "VDM_MODULE_MISSING"
MODULE_MISSING_MESSAGE = t("powershell.module_missing")
PRELUDE = """\
$ErrorActionPreference = 'Stop'
$utf8 = New-Object System.Text.UTF8Encoding $false
[Console]::OutputEncoding = $utf8
$OutputEncoding = $utf8
# PowerShell 7 kleurt fouten met ANSI-codes; Windows PowerShell kent $PSStyle niet.
if ($PSStyle) { $PSStyle.OutputRendering = 'PlainText' }
# Geen Get-Module -ListAvailable vooraf: dat doorzocht bij elke aanroep alle
# modulemappen. Alleen "niet gevonden" wordt de marker; een module die
# wel bestaat maar niet laadt, houdt zijn eigen foutmelding.
try {
    Import-Module VirtualDesktop -WarningAction SilentlyContinue -ErrorAction Stop
} catch {
    if ($_.FullyQualifiedErrorId -like 'Modules_ModuleNotFound*') { throw 'VDM_MODULE_MISSING' }
    throw
}
"""


CLIXML_PREFIX = "#< CLIXML"
ANSI_ESCAPE = chr(27)
ANSI_PATTERN = re.compile(re.escape(ANSI_ESCAPE) + r"\[[0-9;?]*[ -/]*[@-~]")


def strip_ansi(text: str) -> str:
    """Haal de kleurcodes weg die PowerShell 7 door zijn foutstroom weeft."""
    return ANSI_PATTERN.sub("", text)


def strip_clixml(detail: str) -> str:
    """Haal de leesbare tekst uit PowerShells CLIXML-foutstroom.

    Draait powershell.exe met omgeleide stderr, dan komen fouten terug als een
    XML-document vol <S S="Error">-knopen in plaats van als tekst.
    """
    if CLIXML_PREFIX not in detail:
        return detail
    start = detail.index(CLIXML_PREFIX)
    head, payload = detail[:start].strip(), detail[start:]
    pieces: list[str] = []
    for chunk in payload.split('<S S="Error">')[1:]:
        stop = chunk.find("</S>")
        if stop == -1:
            continue
        pieces.append(chunk[:stop])
    if not pieces:
        return head or detail
    body = "".join(pieces)
    for escape, literal in (("_x000D_", ""), ("_x000A_", chr(10)), ("_x0009_", "	")):
        body = body.replace(escape, literal)
    body = strip_ansi(body.replace("_x001B_", ANSI_ESCAPE))
    body = body.replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&")
    lines = [line.rstrip() for line in body.split(chr(10))]
    cleaned = chr(10).join(line for line in lines if line.strip())
    return (head + chr(10) + cleaned).strip() if head else cleaned


def translate_powershell_error(detail: str) -> str:
    """Vervang de PowerShell-ruis door iets waar de gebruiker mee verder kan."""
    if MODULE_MISSING_MARKER in detail:
        return MODULE_MISSING_MESSAGE
    return strip_clixml(detail)


class VirtualDesktopError(Exception):
    """PowerShell of de VirtualDesktop-module gaf een fout."""


@dataclass(frozen=True)
class Desktop:
    number: int
    name: str
    visible: bool


@dataclass(frozen=True)
class WindowInfo:
    pid: int
    process_name: str
    title: str
    hwnd: int
    pinned: bool = False


class ScriptRunner(Protocol):
    def run(self, script: str) -> str: ...


class _EditionUnavailable(VirtualDesktopError):
    """Deze PowerShell-editie kan het script niet draaien; probeer de volgende."""


class PowerShellRunner:
    """Draait het script in Windows PowerShell, met PowerShell 7 als reserve.

    Install-Module zet de VirtualDesktop-module per editie in een andere map
    (de map WindowsPowerShell tegenover PowerShell, allebei onder Documents).
    Staat ze enkel bij pwsh, dan meldt powershell.exe ze als ontbrekend terwijl
    de module gewoon werkt; daarom vallen we in dat geval terug op de volgende
    editie en onthouden we welke het wel deed.
    """

    def __init__(
        self,
        executable: str | None = None,
        timeout: float = 45,
    ) -> None:
        self._candidates = (executable,) if executable else POWERSHELL_EXECUTABLES
        self.executable = self._candidates[0]
        self.timeout = timeout

    def run(self, script: str) -> str:
        encoded = base64.b64encode(script.encode("utf-16le")).decode("ascii")
        first_error: _EditionUnavailable | None = None
        for executable in self._ordered_candidates():
            try:
                output = self._run_once(executable, encoded)
            except _EditionUnavailable as error:
                # De eerste melding is de bruikbaarste: die gaat over de editie
                # die we bij voorkeur gebruiken.
                first_error = first_error or error
                continue
            self.executable = executable
            return output
        raise first_error  # type: ignore[misc]

    def _ordered_candidates(self) -> tuple[str, ...]:
        rest = tuple(item for item in self._candidates if item != self.executable)
        return (self.executable, *rest)

    def _run_once(self, executable: str, encoded: str) -> str:
        kwargs: dict = {
            "capture_output": True,
            "timeout": self.timeout,
            "check": False,
        }
        if os.name == "nt":
            # Without this, a console-less parent (pythonw / detached GUI)
            # causes every powershell.exe call to flash a new terminal window.
            kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
        try:
            completed = subprocess.run(
                [
                    executable,
                    "-NoProfile",
                    "-NonInteractive",
                    "-ExecutionPolicy",
                    "Bypass",
                    "-EncodedCommand",
                    encoded,
                ],
                **kwargs,
            )
        except FileNotFoundError as error:
            raise _EditionUnavailable(
                t("powershell.not_found", executable=executable)
            ) from error
        except subprocess.TimeoutExpired as error:
            raise VirtualDesktopError(
                t("powershell.timeout")
            ) from error
        stdout = _decode_console(completed.stdout)
        stderr = _decode_console(completed.stderr)
        if completed.returncode != 0:
            raw = (stderr or stdout).strip()
            detail = translate_powershell_error(raw)
            if MODULE_MISSING_MARKER in raw:
                raise _EditionUnavailable(detail)
            raise VirtualDesktopError(detail or t("powershell.exit", code=completed.returncode))
        return stdout


HOST_READY = "VDM_HOST_READY"
HOST_FAILED = "VDM_HOST_FAILED"
HOST_RESULT = "VDM_RESULT"
# Eén regel heen (nonce + script) en één regel terug (nonce + OK/ERR + tekst),
# allebei base64: zo maken codepagina's, regeleinden en markeringen in de
# uitvoer niets uit. Elke aanroep loopt in een eigen scope (&), zodat
# variabelen als $json niet van de ene aanroep in de volgende lekken.
HOST_SCRIPT = """\
$ErrorActionPreference = 'Stop'
$utf8 = New-Object System.Text.UTF8Encoding $false
[Console]::OutputEncoding = $utf8
$OutputEncoding = $utf8
if ($PSStyle) { $PSStyle.OutputRendering = 'PlainText' }
function Send-Line([string]$text) { [Console]::Out.WriteLine($text); [Console]::Out.Flush() }
function To-B64([string]$text) { [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($text)) }
try {
    Import-Module __MODULE__ -Global -WarningAction SilentlyContinue -ErrorAction Stop
} catch {
    if ($_.FullyQualifiedErrorId -like 'Modules_ModuleNotFound*') { Send-Line ('VDM_HOST_FAILED ' + (To-B64 'VDM_MODULE_MISSING')) }
    else { Send-Line ('VDM_HOST_FAILED ' + (To-B64 $_.Exception.Message)) }
    exit 3
}
Send-Line 'VDM_HOST_READY'
while ($true) {
    $line = [Console]::In.ReadLine()
    if ($null -eq $line) { break }
    $parts = $line.Split(' ', 2)
    if ($parts.Count -ne 2) { continue }
    $nonce = $parts[0]
    try {
        $source = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($parts[1]))
        $items = @(& ([scriptblock]::Create($source)))
        $text = ($items | ForEach-Object { "$_" }) -join "`n"
        Send-Line ('VDM_RESULT ' + $nonce + ' OK ' + (To-B64 $text))
    } catch {
        Send-Line ('VDM_RESULT ' + $nonce + ' ERR ' + (To-B64 $_.Exception.Message))
    }
}
"""


class PersistentPowerShellRunner:
    """Eén PowerShell-proces dat blijft draaien en de module één keer laadt.

    Een nieuw proces per aanroep kostte ~1,1 s: opstarten (~0,3 s) en
    Import-Module, dat de C# van de module telkens opnieuw compileert. Hier
    betaalt alleen de eerste aanroep dat.

    Het proces start pas bij de eerste aanroep. Na een fout, een time-out of
    een gestorven proces wordt het afgebroken en bij de volgende aanroep vers
    gestart: een sessie die na een herstart van Explorer met verouderde
    COM-objecten zit, herstelt zo vanzelf. Een aanroep wordt nooit herhaald
    nadat PowerShell hem kan hebben ontvangen; anders maakt een New-Desktop er
    twee.
    """

    needs_prelude = False

    def __init__(
        self,
        executable: str | None = None,
        timeout: float = 45,
        start_timeout: float = 60,
        module: str = "VirtualDesktop",
    ) -> None:
        self._candidates = (executable,) if executable else POWERSHELL_EXECUTABLES
        self.executable = self._candidates[0]
        self.timeout = timeout
        self.start_timeout = start_timeout
        # Instelbaar zodat tests een nepmodule kunnen laden, ook op een machine
        # zonder VirtualDesktop.
        self._module = module
        self._lock = threading.Lock()
        self._process: subprocess.Popen | None = None
        self._lines: queue.Queue[str | None] | None = None
        self._counter = 0
        self._closed = False

    def run(self, script: str) -> str:
        with self._lock:
            if self._closed:
                # Na close() geen nieuw proces meer starten: een worker die bij
                # het afsluiten nog een volgende aanroep doet (ensure_layout doet
                # er meerdere), liet anders een verse PowerShell achter.
                raise VirtualDesktopError(t("powershell.closed"))
            if self._process is None:
                self._start()
            self._counter += 1
            nonce = f"n{self._counter}"
            payload = base64.b64encode(script.encode("utf-8")).decode("ascii")
            try:
                self._send(f"{nonce} {payload}")
            except OSError:
                # De regel kwam niet aan: veilig om één keer opnieuw te starten.
                self._stop()
                self._start()
                try:
                    self._send(f"{nonce} {payload}")
                except OSError as error:
                    self._stop()
                    raise VirtualDesktopError(
                        t("powershell.refused", error=error)
                    ) from error
            status, text = self._await_result(nonce)
            if status == "OK":
                return text
            # Na een fout de sessie niet vertrouwen; de volgende aanroep start vers.
            self._stop()
            raise VirtualDesktopError(text or t("powershell.no_message"))

    def close(self) -> None:
        self._closed = True
        process = self._process
        if process is not None and self._lock.locked():
            # Een andere thread wacht op een antwoord: niet tot zijn time-out
            # blokkeren. Na het stoppen krijgt die meteen EOF en ruimt hij zelf op.
            process.kill()
        with self._lock:
            self._stop()

    def _start(self) -> None:
        first_error: _EditionUnavailable | None = None
        for executable in self._ordered_candidates():
            try:
                self._start_once(executable)
            except _EditionUnavailable as error:
                first_error = first_error or error
                continue
            self.executable = executable
            return
        raise first_error  # type: ignore[misc]

    def _ordered_candidates(self) -> tuple[str, ...]:
        rest = tuple(item for item in self._candidates if item != self.executable)
        return (self.executable, *rest)

    def _start_once(self, executable: str) -> None:
        host = HOST_SCRIPT.replace("__MODULE__", ps_quote(self._module))
        encoded = base64.b64encode(host.encode("utf-16le")).decode("ascii")
        kwargs: dict = {}
        if os.name == "nt":
            kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
        try:
            process = subprocess.Popen(
                [
                    executable,
                    "-NoProfile",
                    "-NonInteractive",
                    "-ExecutionPolicy",
                    "Bypass",
                    "-EncodedCommand",
                    encoded,
                ],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                # Samen met stdout uitlezen: een volgelopen stderr-pijp zou het
                # proces anders laten vastlopen.
                stderr=subprocess.STDOUT,
                **kwargs,
            )
        except FileNotFoundError as error:
            raise _EditionUnavailable(
                t("powershell.not_found", executable=executable)
            ) from error
        lines: queue.Queue[str | None] = queue.Queue()
        reader = threading.Thread(
            target=_pump_lines, args=(process.stdout, lines), daemon=True
        )
        reader.start()
        self._process = process
        self._lines = lines
        noise: list[str] = []
        deadline = time.monotonic() + self.start_timeout
        while True:
            line = self._next_line(deadline, starting=True)
            if line is None:
                self._stop()
                detail = translate_powershell_error("\n".join(noise[-20:]).strip())
                raise VirtualDesktopError(detail or t("powershell.no_start"))
            if line == HOST_READY:
                return
            if line.startswith(HOST_FAILED + " "):
                self._stop()
                detail = _b64_text(line[len(HOST_FAILED) + 1 :])
                if MODULE_MISSING_MARKER in detail:
                    raise _EditionUnavailable(MODULE_MISSING_MESSAGE)
                raise VirtualDesktopError(detail)
            noise.append(line)

    def _send(self, line: str) -> None:
        process = self._process
        if process is None or process.stdin is None:
            raise OSError(t("powershell.no_process"))
        process.stdin.write((line + "\n").encode("ascii"))
        process.stdin.flush()

    def _await_result(self, nonce: str) -> tuple[str, str]:
        prefix = f"{HOST_RESULT} {nonce} "
        deadline = time.monotonic() + self.timeout
        while True:
            line = self._next_line(deadline)
            if line is None:
                self._stop()
                raise VirtualDesktopError(t("powershell.stopped"))
            if not line.startswith(prefix):
                continue  # bv. Write-Host-uitvoer van de module
            status, _, payload = line[len(prefix) :].partition(" ")
            return status, _b64_text(payload)

    def _next_line(self, deadline: float, *, starting: bool = False) -> str | None:
        assert self._lines is not None
        remaining = deadline - time.monotonic()
        try:
            return self._lines.get(timeout=max(remaining, 0.01))
        except queue.Empty:
            self._stop()
            raise VirtualDesktopError(
                t("powershell.start_timeout")
                if starting
                else t("powershell.timeout")
            ) from None

    def _stop(self) -> None:
        process, self._process, self._lines = self._process, None, None
        if process is None:
            return
        try:
            if process.stdin is not None:
                process.stdin.close()  # de lus stopt bij EOF
            process.wait(timeout=2)
        except (OSError, subprocess.TimeoutExpired):
            process.kill()
            try:
                process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                pass


def _pump_lines(stream, lines: "queue.Queue[str | None]") -> None:
    try:
        for raw in iter(stream.readline, b""):
            lines.put(raw.decode("utf-8", errors="replace").rstrip("\r\n"))
    except (OSError, ValueError):
        pass
    finally:
        lines.put(None)


def _b64_text(payload: str) -> str:
    try:
        return base64.b64decode(payload.strip()).decode("utf-8", errors="replace")
    except (ValueError, binascii.Error):
        return payload


def _decode_console(data: bytes | None) -> str:
    if not data:
        return ""
    if data.startswith(b"\xff\xfe"):
        return data.decode("utf-16-le")
    if data.startswith(b"\xfe\xff"):
        return data.decode("utf-16-be")
    if data.startswith(b"\xef\xbb\xbf"):
        return data.decode("utf-8-sig")
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="replace")


JSON_BEGIN = "VDJSON_BEGIN"
JSON_END = "VDJSON_END"


def extract_json_payload(payload: str) -> str:
    text = payload.replace("\ufeff", "").strip()
    if not text:
        return ""
    start = text.find(JSON_BEGIN)
    stop = text.find(JSON_END)
    if start != -1 and stop != -1 and stop > start:
        return text[start + len(JSON_BEGIN) : stop].strip()
    for index, char in enumerate(text):
        if char in "[{":
            return text[index:].strip()
    return text


def config_path(base: Path | None = None) -> Path:
    if base is not None:
        return base
    appdata = os.environ.get("APPDATA")
    root = Path(appdata) if appdata else Path.home()
    return root / CONFIG_DIR_NAME / "config.json"


def normalize_layout_names(names: Sequence[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for raw in names:
        name = raw.strip()
        if not name or name in seen:
            continue
        seen.add(name)
        result.append(name)
    return result


def load_layout_names(path: Path | None = None) -> list[str]:
    file_path = path or config_path()
    if not file_path.is_file():
        return list(DEFAULT_DESKTOP_NAMES)
    try:
        data = json.loads(file_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise VirtualDesktopError(t("config.unreadable", error=error)) from error
    if not isinstance(data, dict) or "desktops" not in data:
        return list(DEFAULT_DESKTOP_NAMES)
    raw = data["desktops"]
    if not isinstance(raw, list):
        return list(DEFAULT_DESKTOP_NAMES)
    return normalize_layout_names(str(item) for item in raw)


def _read_config_dict(file_path: Path) -> dict:
    if not file_path.is_file():
        return {}
    try:
        data = json.loads(file_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def _write_config_dict(file_path: Path, data: dict) -> Path:
    file_path.parent.mkdir(parents=True, exist_ok=True)
    file_path.write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return file_path


def _coord(value: object) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return int(value)


def unpack_switcher_geometry(data: object) -> tuple[int, int] | None:
    if not isinstance(data, dict):
        return None
    x = _coord(data.get("switcher_x"))
    y = _coord(data.get("switcher_y"))
    if x is None or y is None:
        return None
    return x, y


def pack_switcher_geometry(data: dict, x: int, y: int) -> dict:
    packed = dict(data)
    packed["switcher_x"] = int(x)
    packed["switcher_y"] = int(y)
    return packed


def load_switcher_position(path: Path | None = None) -> tuple[int, int] | None:
    file_path = path or config_path()
    return unpack_switcher_geometry(_read_config_dict(file_path))


def save_switcher_position(x: int, y: int, path: Path | None = None) -> Path:
    file_path = path or config_path()
    payload = pack_switcher_geometry(_read_config_dict(file_path), x, y)
    return _write_config_dict(file_path, payload)


def save_language(language: str, path: Path | None = None) -> Path:
    """Onthoud de gekozen taal; leeg betekent: zoals Windows."""
    file_path = path or config_path()
    payload = _read_config_dict(file_path)
    payload.pop("language", None)
    if language:
        payload["language"] = language
    return _write_config_dict(file_path, payload)


def save_layout_names(names: Sequence[str], path: Path | None = None) -> Path:
    file_path = path or config_path()
    payload = _read_config_dict(file_path)
    payload["desktops"] = normalize_layout_names(names)
    return _write_config_dict(file_path, payload)


def names_to_create(existing: Sequence[Desktop], wanted: Sequence[str]) -> list[str]:
    have = {desktop.name for desktop in existing}
    return [name for name in wanted if name not in have]


def parse_desktop_name(raw: str) -> str | None:
    name = raw.strip()
    return name or None


def desktop_with_name(desktops: Sequence[Desktop], name: str) -> Desktop | None:
    for desktop in desktops:
        if desktop.name == name:
            return desktop
    return None


def resolve_move_target_name(
    raw: str, desktops: Sequence[Desktop]
) -> tuple[str, Desktop | None] | None:
    name = parse_desktop_name(raw)
    if name is None:
        return None
    return name, desktop_with_name(desktops, name)


def parse_json_list(payload: str) -> list[object]:
    text = extract_json_payload(payload)
    if not text:
        return []
    try:
        data = json.loads(text)
    except json.JSONDecodeError as error:
        raise VirtualDesktopError(t("powershell.bad_json", error=error)) from error
    if isinstance(data, list):
        return data
    return [data]


def parse_desktops(payload: str) -> list[Desktop]:
    desktops: list[Desktop] = []
    for item in parse_json_list(payload):
        if not isinstance(item, dict):
            continue
        desktops.append(
            Desktop(
                number=int(item.get("Number", 0)),
                name=str(item.get("Name") or ""),
                visible=bool(item.get("Visible", False)),
            )
        )
    return desktops


def default_desktop_name(number: int) -> str:
    """De naam die de VirtualDesktop-module een naamloze desktop geeft.

    Uit DesktopNameFromIndex in de module: "Desktop " + (index + 1), niet
    vertaald, ook niet op een Nederlandstalige Windows.
    """
    return f"Desktop {number + 1}"


def desktops_from_registry(
    order: Sequence[str], names: dict[str, str], current: str | None
) -> list[Desktop]:
    """Bouw dezelfde lijst als Get-DesktopList, maar uit de registerwaarden.

    `order` komt uit VirtualDesktopIDs en bepaalt welke desktops nog leven:
    `names` bevat ook verwijderde. Nummers beginnen bij 0, net als in
    Get-DesktopList, omdat Get-Desktop -Index ze later zo terugverwacht.
    """
    wanted = current.upper() if current else None
    desktops: list[Desktop] = []
    for number, guid in enumerate(order):
        key = guid.upper()
        desktops.append(
            Desktop(
                number=number,
                name=names.get(key) or default_desktop_name(number),
                visible=key == wanted,
            )
        )
    return desktops


def read_registry_desktops() -> list[Desktop]:
    """De desktops zoals Windows ze in het register bijhoudt; leeg als dat zwijgt.

    activity_capture pas hier importeren: die laadt winreg en user32, en de
    rest van deze module moet ook zonder Windows te importeren blijven.
    """
    from activity_capture import current_desktop_guid, desktop_names, desktop_order

    return desktops_from_registry(
        desktop_order(), desktop_names(), current_desktop_guid()
    )


def parse_windows(payload: str) -> list[WindowInfo]:
    windows: list[WindowInfo] = []
    for item in parse_json_list(payload):
        if not isinstance(item, dict):
            continue
        windows.append(
            WindowInfo(
                pid=int(item.get("Pid", 0)),
                process_name=str(item.get("ProcessName") or ""),
                title=str(item.get("Title") or ""),
                hwnd=int(item.get("Hwnd", 0)),
                pinned=bool(item.get("Pinned", False)),
            )
        )
    return windows


def filter_windows(
    windows: Sequence[WindowInfo], *, exclude_pid: int | None = None
) -> list[WindowInfo]:
    if exclude_pid is None:
        return list(windows)
    return [window for window in windows if window.pid != exclude_pid]


# PowerShell sluit een tekst ook af met een gekruld aanhalingsteken.
_PS_SINGLE_QUOTES = re.compile("(['\u2018\u2019\u201a\u201b])")


def ps_quote(value: str) -> str:
    """Een PowerShell-tekst waar niets uit kan ontsnappen."""
    return "'" + _PS_SINGLE_QUOTES.sub(r"\1\1", value) + "'"


def format_desktop_line(desktop: Desktop) -> str:
    if desktop.visible:
        return f"{desktop.number}  {desktop.name}  {t('desktop.visible')}"
    return f"{desktop.number}  {desktop.name}"


def format_window_line(window: WindowInfo) -> str:
    line = f"{window.title} · {window.process_name}"
    if window.pinned:
        return f"{line} · {t('window.pinned')}"
    return line


def _emit_json(assignment: str) -> str:
    return f"""
{assignment.strip()}
if (-not $json) {{ $json = '[]' }}
Write-Output '{JSON_BEGIN}'
Write-Output $json
Write-Output '{JSON_END}'
"""


def _script(body: str) -> str:
    return PRELUDE + body.strip() + "\n"


class DesktopManager:
    def __init__(
        self,
        runner: ScriptRunner | None = None,
        registry_reader: Callable[[], list[Desktop]] | None = None,
    ) -> None:
        self._runner = runner or PowerShellRunner()
        self._registry_reader = registry_reader or read_registry_desktops

    def _run(self, body: str) -> str:
        # Een blijvende runner heeft de module al geladen; de prelude per
        # aanroep zou dat werk net opnieuw doen.
        if getattr(self._runner, "needs_prelude", True):
            return self._runner.run(_script(body))
        return self._runner.run(body.strip() + "\n")

    def close(self) -> None:
        """Stop een blijvend PowerShell-proces, als de runner er een heeft."""
        close = getattr(self._runner, "close", None)
        if close is not None:
            close()

    def list_desktops(self) -> list[Desktop]:
        output = self._run(
            _emit_json(
                """
$items = @(Get-DesktopList | ForEach-Object {
    [pscustomobject]@{
        Number = $_.Number
        Name = $_.Name
        Visible = [bool]$_.Visible
    }
})
$json = ConvertTo-Json -InputObject $items -Compress -Depth 4
"""
            )
        )
        return parse_desktops(output)

    def poll_desktops(self) -> list[Desktop]:
        """Goedkope lijst voor de switcher-poll: uit het register, zonder PowerShell.

        list_desktops start per aanroep een PowerShell-proces; om de 2,5 s was
        dat ~2 CPU-kernen continu. Valt terug op list_desktops als het
        register niets oplevert.
        """
        try:
            desktops = self._registry_reader()
        except OSError:
            desktops = []
        return desktops or self.list_desktops()

    def create_named(self, name: str) -> None:
        quoted = ps_quote(name)
        self._run(
            f"""
$nieuw = New-Desktop
$nieuw | Set-DesktopName -Name {quoted}
"""
        )

    def ensure_layout(self, names: Sequence[str] | None = None) -> list[Desktop]:
        wanted = (
            normalize_layout_names(names)
            if names is not None
            else load_layout_names()
        )
        current = self.list_desktops()
        for name in names_to_create(current, wanted):
            self.create_named(name)
        return self.list_desktops()

    def switch_desktop(self, target: Desktop | str | int) -> None:
        if isinstance(target, Desktop):
            self._run(f"Switch-Desktop (Get-Desktop -Index {int(target.number)})")
        elif isinstance(target, int):
            self._run(f"Switch-Desktop (Get-Desktop -Index {int(target)})")
        else:
            self._run(f"Switch-Desktop -Desktop {ps_quote(target)}")

    def rename_desktop(self, desktop: Desktop, name: str) -> None:
        self._run(
            f"(Get-Desktop -Index {int(desktop.number)}) | "
            f"Set-DesktopName -Name {ps_quote(name)}"
        )

    def list_windows(self, *, exclude_pid: int | None = None) -> list[WindowInfo]:
        output = self._run(
            _emit_json(
                """
$windows = @(Get-Process | Where-Object {
    $_.MainWindowHandle -ne 0 -and $_.MainWindowTitle
} | ForEach-Object {
    [pscustomobject]@{
        Pid = $_.Id
        ProcessName = $_.ProcessName
        Title = $_.MainWindowTitle
        Hwnd = [int64]$_.MainWindowHandle
        Pinned = $false
    }
})
$json = ConvertTo-Json -InputObject $windows -Compress -Depth 4
"""
            )
        )
        return filter_windows(parse_windows(output), exclude_pid=exclude_pid)

    def move_window(self, hwnd: int, desktop: Desktop) -> None:
        self._run(
            f"Move-Window -Hwnd ([IntPtr]{int(hwnd)}) "
            f"-Desktop (Get-Desktop -Index {int(desktop.number)}) | Out-Null"
        )

    def bundle_windows(self, hwnds: Sequence[int], name: str) -> list[int]:
        """Zet de vensters samen op desktop `name`; geeft terug wat niet lukte.

        Alles in één script: een venster dat intussen dicht is, mag de rest niet
        tegenhouden, en na een fout start de blijvende runner opnieuw. Bestaat de
        naam al, dan gaan de vensters daarheen in plaats van naar een dubbele.
        """
        handles = ",".join(str(int(hwnd)) for hwnd in hwnds)
        output = self._run(
            _emit_json(
                f"""
$naam = {ps_quote(name)}
$bestaand = @(Get-DesktopList | Where-Object {{ $_.Name -ceq $naam }})
if ($bestaand.Count) {{
    $doel = Get-Desktop -Index $bestaand[0].Number
}} else {{
    $doel = New-Desktop
    $doel | Set-DesktopName -Name $naam | Out-Null
}}
$mislukt = @(foreach ($hwnd in @({handles})) {{
    try {{ Move-Window -Desktop $doel -Hwnd ([IntPtr]$hwnd) | Out-Null }}
    catch {{ [int64]$hwnd }}
}})
$json = ConvertTo-Json -InputObject $mislukt -Compress
"""
            )
        )
        return [int(item) for item in parse_json_list(output)]  # type: ignore[call-overload]

    def gather_windows(self, hwnds: Sequence[int]) -> list[int]:
        """Zet de vensters op de desktop die nu vooraan staat; geeft terug wat niet lukte.

        Eén script, zoals bij bundelen: een venster dat intussen dicht is, mag
        de rest niet tegenhouden. Er wordt niets gesloten, alleen verplaatst.
        """
        if not hwnds:
            return []
        handles = ",".join(str(int(hwnd)) for hwnd in hwnds)
        output = self._run(
            _emit_json(
                f"""
$doel = Get-CurrentDesktop
$mislukt = @(foreach ($hwnd in @({handles})) {{
    try {{ Move-Window -Desktop $doel -Hwnd ([IntPtr]$hwnd) | Out-Null }}
    catch {{ [int64]$hwnd }}
}})
$json = ConvertTo-Json -InputObject $mislukt -Compress
"""
            )
        )
        return [int(item) for item in parse_json_list(output)]  # type: ignore[call-overload]

    def remove_desktops(
        self, guids: Sequence[str], *, spare_current: bool = True
    ) -> list[str]:
        """Verwijder deze desktops; geeft terug wat niet lukte.

        De module kent alleen nummers, en die verschuiven. Daarom zoekt het
        script vlak voor het verwijderen het nummer bij elke GUID op. Spreken
        het register en de module elkaar tegen, dan gaat er niets weg.

        Van achter naar voor, zodat de nummers van de rest niet verschuiven.
        Windows zet wat er nog op een desktop staat op de buur; er gaat nooit
        een venster dicht.
        """
        wanted = list(dict.fromkeys(guid.upper() for guid in guids))
        if not wanted:
            return []
        quoted = ",".join(ps_quote(guid) for guid in wanted)
        spare = "$true" if spare_current else "$false"
        output = self._run(
            _emit_json(
                f"""
$gevraagd = @({quoted})
$register = Get-ItemProperty -Path 'HKCU:\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Explorer\\VirtualDesktops'
$ruw = [byte[]]$register.VirtualDesktopIDs
$orde = @(for ($i = 0; $i + 16 -le $ruw.Length; $i += 16) {{
    (New-Object Guid (,[byte[]]$ruw[$i..($i + 15)])).ToString('B').ToUpperInvariant()
}})
$hier = [int](Get-DesktopIndex (Get-CurrentDesktop))
$klopt = $orde.Count -eq [int](Get-DesktopCount)
if ($register.CurrentVirtualDesktop) {{
    $nu = (New-Object Guid (,[byte[]]$register.CurrentVirtualDesktop)).ToString('B').ToUpperInvariant()
    $klopt = $klopt -and ([Array]::IndexOf($orde, $nu) -eq $hier)
}}
$doelen = @(foreach ($guid in $gevraagd) {{
    [pscustomobject]@{{ Guid = $guid; Nummer = [Array]::IndexOf($orde, $guid) }}
}})
$mislukt = @(foreach ($doel in ($doelen | Sort-Object Nummer -Descending)) {{
    if (-not $klopt -or $doel.Nummer -lt 0 -or ({spare} -and $doel.Nummer -eq $hier)) {{
        $doel.Guid
        continue
    }}
    try {{ Remove-Desktop (Get-Desktop -Index $doel.Nummer) | Out-Null }}
    catch {{ $doel.Guid }}
}})
$json = ConvertTo-Json -InputObject $mislukt -Compress
"""
            )
        )
        return [str(item) for item in parse_json_list(output)]

    def pin_window(self, hwnd: int) -> None:
        self._run(f"Pin-Window -Hwnd ([IntPtr]{int(hwnd)})")

    def unpin_window(self, hwnd: int) -> None:
        self._run(f"Unpin-Window -Hwnd ([IntPtr]{int(hwnd)})")


def main(
    argv: list[str] | None = None, manager: DesktopManager | None = None
) -> int:
    parser = argparse.ArgumentParser(
        description=t("cli.description")
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--list", action="store_true", help=t("cli.list"))
    group.add_argument(
        "--ensure",
        action="store_true",
        help=t("cli.ensure"),
    )
    group.add_argument("--switch", metavar=t("cli.name"), help=t("cli.switch"))
    args = parser.parse_args(argv)
    mgr = manager or DesktopManager()
    try:
        if args.list:
            for desktop in mgr.list_desktops():
                print(format_desktop_line(desktop))
            return 0
        if args.ensure:
            for desktop in mgr.ensure_layout():
                print(format_desktop_line(desktop))
            return 0
        mgr.switch_desktop(args.switch)
        print(t("cli.switched", name=args.switch))
        return 0
    except VirtualDesktopError as error:
        print(t("log.error", message=error), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
