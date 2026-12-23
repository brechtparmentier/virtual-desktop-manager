"""Processen achter vensters: exe-pad, opdrachtregel en privégeheugen.

Bewust met ctypes en zonder WMI of PowerShell: Win32_Process vragen kost
seconden, deze aanroepen samen enkele tientallen milliseconden.

Het geheugen per desktop telt per procesboom. Chrome en VS Code houden het
meeste geheugen in kindprocessen zonder venster; enkel het vensterproces tellen
maakte ze bijna gratis. Een boom met vensters op meer dan één desktop wordt
niet verdeeld maar apart getoond als "gedeeld", zodat niets dubbel telt.
"""

from __future__ import annotations

import ctypes
from collections.abc import Iterable, Mapping, Sequence
from ctypes import wintypes
from dataclasses import dataclass, field

from texts import t

PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
TH32CS_SNAPPROCESS = 0x00000002
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value
PROCESS_COMMAND_LINE_INFORMATION = 60
STATUS_INFO_LENGTH_MISMATCH = 0xC0000004
MAX_PATH_CHARS = 32768
# Programma's die andere apps starten zonder dat die bij hun venster horen.
# Alles wat je via het Startmenu opent, is een kind van explorer.exe; een
# Verkenner-venster sluiten laat die apps gewoon draaien.
LAUNCHERS = {"explorer.exe"}
# Programma's die zichzelf in hun bestand onherkenbaar omschrijven.
PROGRAM_NAMES = {
    "whatsapp.root.exe": "WhatsApp",
    "windowsterminal.exe": "Windows Terminal",
}


# ---------------------------------------------------------------- zuiver deel


@dataclass(frozen=True)
class ProcessEntry:
    pid: int
    parent: int
    name: str


@dataclass(frozen=True)
class SharedGroup:
    name: str
    bytes: int
    desktops: tuple[str, ...]


@dataclass
class MemoryReport:
    per_desktop: dict[str, int] = field(default_factory=dict)
    shared: list[SharedGroup] = field(default_factory=list)
    # Per vensterproces: het geheugen van zijn groep, en hoeveel vensters die
    # groep samen heeft. Vijf Chrome-vensters delen één groep van 3 GB.
    per_pid: dict[int, int] = field(default_factory=dict)
    windows_per_pid: dict[int, int] = field(default_factory=dict)


def _same_program(a: ProcessEntry, b: ProcessEntry) -> bool:
    return a.name.lower() == b.name.lower()


def group_root(pid: int, table: Mapping[int, ProcessEntry]) -> int:
    """Klim omhoog zolang de ouder hetzelfde programma is.

    Zo komen alle chrome.exe's onder het hoofdproces, maar hangt een app die
    je vanuit de Verkenner startte niet onder explorer.exe.
    """
    seen = {pid}
    current = table.get(pid)
    while current is not None:
        parent = table.get(current.parent)
        if parent is None or parent.pid in seen or not _same_program(parent, current):
            return current.pid
        seen.add(parent.pid)
        current = parent
    return pid


def memory_by_desktop(
    windows: Iterable[tuple[str, int]],
    table: Mapping[int, ProcessEntry],
    private: Mapping[int, int],
    order: Sequence[str] = (),
) -> MemoryReport:
    """Privégeheugen per desktop uit (desktop-GUID, pid) per venster.

    Een groep is een procesboom vanaf zijn wortel, inclusief alle
    nakomelingen. Een nakomeling die zelf een venster heeft en een ander
    programma is, vormt zijn eigen groep: een app die je vanuit een terminal
    startte, telt niet bij die terminal. Bij een starter als explorer.exe
    telt enkel het programma zelf: zie LAUNCHERS.
    """
    windows = list(windows)
    owners = {pid for _guid, pid in windows}
    roots = {pid: group_root(pid, table) for pid in owners}
    group_roots = set(roots.values())

    children: dict[int, list[int]] = {}
    for entry in table.values():
        if entry.parent != entry.pid:
            children.setdefault(entry.parent, []).append(entry.pid)

    claimed: set[int] = set()
    members: dict[int, list[int]] = {}
    for root in sorted(group_roots):
        stack = [root]
        root_entry = table.get(root)
        found: list[int] = []
        while stack:
            pid = stack.pop()
            if pid in claimed:
                continue
            if pid != root and (pid in group_roots or pid in owners and roots[pid] != root):
                continue
            entry = table.get(pid)
            if (
                pid != root
                and root_entry is not None
                and root_entry.name.lower() in LAUNCHERS
                and (entry is None or not _same_program(entry, root_entry))
            ):
                continue
            claimed.add(pid)
            found.append(pid)
            stack.extend(children.get(pid, ()))
        members[root] = found

    desktops: dict[int, set[str]] = {}
    window_count: dict[int, int] = {}
    for guid, pid in windows:
        desktops.setdefault(roots[pid], set()).add(guid.upper())
        window_count[roots[pid]] = window_count.get(roots[pid], 0) + 1

    rank = {guid.upper(): index for index, guid in enumerate(order)}
    report = MemoryReport()
    totals = {
        root: sum(private.get(pid, 0) for pid in members.get(root, [root]))
        for root in desktops
    }
    for pid, root in roots.items():
        report.per_pid[pid] = totals[root]
        report.windows_per_pid[pid] = window_count[root]
    for root, guids in desktops.items():
        total = totals[root]
        if len(guids) == 1:
            guid = next(iter(guids))
            report.per_desktop[guid] = report.per_desktop.get(guid, 0) + total
            continue
        entry = table.get(root)
        name = entry.name if entry else str(root)
        if name.lower().endswith(".exe"):
            name = name[:-4]
        report.shared.append(
            SharedGroup(
                name=name,
                bytes=total,
                desktops=tuple(sorted(guids, key=lambda g: (rank.get(g, len(rank)), g))),
            )
        )
    report.shared.sort(key=lambda group: group.bytes, reverse=True)
    return report


def format_bytes(value: int) -> str:
    """Kort, met het decimaalteken van de taal: 850 MB, 1,2 GB."""
    megabytes = value / (1024 * 1024)
    if megabytes < 1000:
        return t("size.mb", value=f"{max(megabytes, 0):.0f}")
    value = f"{megabytes / 1024:.1f}".replace(".", t("number.decimal"))
    return t("size.gb", value=value)


def format_window_memory(report: MemoryReport | None, pid: int) -> str:
    """'1,2 GB', of '3,0 GB voor 5 vensters' bij een gedeeld proces. Leeg als onbekend."""
    if report is None or pid not in report.per_pid:
        return ""
    text = format_bytes(report.per_pid[pid])
    count = report.windows_per_pid.get(pid, 1)
    return t("memory.shared_process", size=text, count=count) if count > 1 else text


def format_shared(report: MemoryReport, names: Mapping[str, str]) -> str:
    """'Gedeeld: chrome 2,1 GB (Werk, Thuis) · Code 900 MB (Werk, Mail)'."""
    if not report.shared:
        return ""
    parts = []
    for group in report.shared:
        where = ", ".join(names.get(guid, "?") for guid in group.desktops)
        parts.append(f"{group.name} {format_bytes(group.bytes)} ({where})")
    return t("memory.shared", programs=" · ".join(parts))


def program_name(exe: str, description: str = "") -> str:
    """De naam zoals je het programma kent: 'Outlook' in plaats van 'olk'.

    Zonder bruikbare omschrijving blijft de bestandsnaam over, zonder .exe.
    """
    key = exe.lower()
    stem = exe[:-4] if key.endswith(".exe") else exe
    if key in PROGRAM_NAMES:
        return PROGRAM_NAMES[key]
    name = " ".join(description.split())
    if name.lower().startswith("microsoft "):
        name = name[len("microsoft ") :]
    if name.lower().endswith(".exe"):
        name = name[:-4]
    return name or stem


# ---------------------------------------------------------------- Windows-deel


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", wintypes.DWORD),
        ("cntUsage", wintypes.DWORD),
        ("th32ProcessID", wintypes.DWORD),
        ("th32DefaultHeapID", ctypes.c_size_t),
        ("th32ModuleID", wintypes.DWORD),
        ("cntThreads", wintypes.DWORD),
        ("th32ParentProcessID", wintypes.DWORD),
        ("pcPriClassBase", ctypes.c_long),
        ("dwFlags", wintypes.DWORD),
        ("szExeFile", wintypes.WCHAR * 260),
    ]


class PROCESS_MEMORY_COUNTERS_EX(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD),
        ("PageFaultCount", wintypes.DWORD),
        ("PeakWorkingSetSize", ctypes.c_size_t),
        ("WorkingSetSize", ctypes.c_size_t),
        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
        ("PagefileUsage", ctypes.c_size_t),
        ("PeakPagefileUsage", ctypes.c_size_t),
        ("PrivateUsage", ctypes.c_size_t),
    ]


class UNICODE_STRING(ctypes.Structure):
    _fields_ = [
        ("Length", wintypes.USHORT),
        ("MaximumLength", wintypes.USHORT),
        ("Buffer", ctypes.c_void_p),
    ]


def _api():
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    ntdll = ctypes.WinDLL("ntdll")
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
    kernel32.QueryFullProcessImageNameW.argtypes = (
        wintypes.HANDLE,
        wintypes.DWORD,
        wintypes.LPWSTR,
        ctypes.POINTER(wintypes.DWORD),
    )
    kernel32.K32GetProcessMemoryInfo.argtypes = (
        wintypes.HANDLE,
        ctypes.c_void_p,
        wintypes.DWORD,
    )
    kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    kernel32.CreateToolhelp32Snapshot.argtypes = (wintypes.DWORD, wintypes.DWORD)
    kernel32.Process32FirstW.argtypes = (wintypes.HANDLE, ctypes.c_void_p)
    kernel32.Process32NextW.argtypes = (wintypes.HANDLE, ctypes.c_void_p)
    ntdll.NtQueryInformationProcess.restype = ctypes.c_ulong
    ntdll.NtQueryInformationProcess.argtypes = (
        wintypes.HANDLE,
        ctypes.c_int,
        ctypes.c_void_p,
        wintypes.ULONG,
        ctypes.POINTER(wintypes.ULONG),
    )
    return kernel32, ntdll


_API = None


def _get_api():
    global _API
    if _API is None:
        _API = _api()
    return _API


def _open(pid: int):
    kernel32, _ntdll = _get_api()
    return kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)


def exe_path(pid: int) -> str:
    """Volledig pad van het programma; leeg als Windows het niet geeft."""
    kernel32, _ntdll = _get_api()
    handle = _open(pid)
    if not handle:
        return ""
    try:
        size = wintypes.DWORD(MAX_PATH_CHARS)
        buffer = ctypes.create_unicode_buffer(size.value)
        if not kernel32.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size)):
            return ""
        return buffer.value
    finally:
        kernel32.CloseHandle(handle)


def _version_api():
    version = ctypes.WinDLL("version", use_last_error=True)
    version.GetFileVersionInfoSizeW.restype = wintypes.DWORD
    version.GetFileVersionInfoSizeW.argtypes = (
        wintypes.LPCWSTR,
        ctypes.POINTER(wintypes.DWORD),
    )
    version.GetFileVersionInfoW.restype = wintypes.BOOL
    version.GetFileVersionInfoW.argtypes = (
        wintypes.LPCWSTR,
        wintypes.DWORD,
        wintypes.DWORD,
        ctypes.c_void_p,
    )
    version.VerQueryValueW.restype = wintypes.BOOL
    version.VerQueryValueW.argtypes = (
        ctypes.c_void_p,
        wintypes.LPCWSTR,
        ctypes.POINTER(ctypes.c_void_p),
        ctypes.POINTER(wintypes.UINT),
    )
    return version


def file_description(path: str) -> str:
    """De omschrijving in het programmabestand; leeg als die er niet is."""
    if not path:
        return ""
    version = _version_api()
    size = version.GetFileVersionInfoSizeW(path, None)
    if not size:
        return ""
    data = ctypes.create_string_buffer(size)
    if not version.GetFileVersionInfoW(path, 0, size, data):
        return ""

    def query(key: str) -> tuple[int, int]:
        value, length = ctypes.c_void_p(), wintypes.UINT(0)
        if not version.VerQueryValueW(data, key, ctypes.byref(value), ctypes.byref(length)):
            return 0, 0
        return value.value or 0, length.value

    address, length = query("\\VarFileInfo\\Translation")
    if not address:
        return ""
    words = (wintypes.WORD * (length // 2)).from_address(address)
    for language, codepage in zip(words[::2], words[1::2]):
        text, count = query(
            f"\\StringFileInfo\\{language:04x}{codepage:04x}\\FileDescription"
        )
        if text and count:
            found = ctypes.wstring_at(text, count).split("\0", 1)[0].strip()
            if found:
                return found
    return ""


def command_line(pid: int) -> str:
    """De opdrachtregel waarmee het proces startte; leeg als dat niet lukt."""
    kernel32, ntdll = _get_api()
    handle = _open(pid)
    if not handle:
        return ""
    try:
        needed = wintypes.ULONG(0)
        ntdll.NtQueryInformationProcess(
            handle, PROCESS_COMMAND_LINE_INFORMATION, None, 0, ctypes.byref(needed)
        )
        if not needed.value:
            return ""
        buffer = ctypes.create_string_buffer(needed.value)
        status = ntdll.NtQueryInformationProcess(
            handle,
            PROCESS_COMMAND_LINE_INFORMATION,
            buffer,
            needed.value,
            ctypes.byref(needed),
        )
        if status != 0:
            return ""
        text = UNICODE_STRING.from_buffer(buffer)
        if not text.Buffer or not text.Length:
            return ""
        return ctypes.wstring_at(text.Buffer, text.Length // 2)
    finally:
        kernel32.CloseHandle(handle)


def private_bytes(pid: int) -> int:
    kernel32, _ntdll = _get_api()
    handle = _open(pid)
    if not handle:
        return 0
    try:
        counters = PROCESS_MEMORY_COUNTERS_EX()
        counters.cb = ctypes.sizeof(counters)
        if not kernel32.K32GetProcessMemoryInfo(
            handle, ctypes.byref(counters), counters.cb
        ):
            return 0
        return int(counters.PrivateUsage)
    finally:
        kernel32.CloseHandle(handle)


def process_table() -> dict[int, ProcessEntry]:
    """Alle processen met hun ouder, uit één momentopname."""
    kernel32, _ntdll = _get_api()
    snapshot = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if not snapshot or snapshot == INVALID_HANDLE_VALUE:
        return {}
    table: dict[int, ProcessEntry] = {}
    try:
        entry = PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(entry)
        ok = kernel32.Process32FirstW(snapshot, ctypes.byref(entry))
        while ok:
            pid = int(entry.th32ProcessID)
            table[pid] = ProcessEntry(
                pid=pid, parent=int(entry.th32ParentProcessID), name=entry.szExeFile
            )
            ok = kernel32.Process32NextW(snapshot, ctypes.byref(entry))
    finally:
        kernel32.CloseHandle(snapshot)
    return table


def measure_desktops(
    windows: Iterable[tuple[str, int]], order: Sequence[str] = ()
) -> MemoryReport:
    """Het echte meetwerk: momentopname van de processen en hun geheugen."""
    windows = list(windows)
    table = process_table()
    private = {pid: private_bytes(pid) for pid in table}
    return memory_by_desktop(windows, table, private, order)
