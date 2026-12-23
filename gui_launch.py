"""Windows launch helpers: detach the GUI from the calling console."""

from __future__ import annotations

import os
import subprocess
import sys
import traceback
from collections.abc import Callable, Mapping
from datetime import datetime
from pathlib import Path
from typing import IO

CONSOLE_FLAGS = frozenset({"--console", "--attached"})
DETACHED_FLAG = "--vdm-detached"
LAUNCH_FLAGS = frozenset({*CONSOLE_FLAGS, DETACHED_FLAG})
CONSOLE_ENV = "VIRTUAL_DESKTOPS_CONSOLE"
DETACHED_ENV = "VIRTUAL_DESKTOPS_DETACHED"
CONFIG_DIR_NAME = "VirtualDesktopManager"
CRASH_LOG_NAME = "launch-error.log"
CRASH_LOG_MAX_BYTES = 256 * 1024


def _env_truthy(value: str | None) -> bool:
    if value is None:
        return False
    return value.strip().lower() in {"1", "true", "yes", "on"}


def crash_log_path(env: Mapping[str, str] | None = None) -> Path:
    """Location of the log that captures output from a windowless GUI process."""
    env_map = os.environ if env is None else env
    appdata = env_map.get("APPDATA")
    root = Path(appdata) if appdata else Path.home()
    return root / CONFIG_DIR_NAME / CRASH_LOG_NAME


def open_crash_log(
    path: Path,
    *,
    max_bytes: int = CRASH_LOG_MAX_BYTES,
    stamp: str | None = None,
) -> IO[bytes] | None:
    """Open the crash log for appending, or return None when it is unusable.

    Appending rather than truncating, because a second instance would otherwise
    cut off the file a first instance still holds open. Growth is capped by
    discarding the file once it passes max_bytes.
    """
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists() and path.stat().st_size > max_bytes:
            try:
                path.unlink()
            except OSError:
                pass  # another process holds it; appending is still fine
        handle = path.open("ab")
    except OSError:
        return None
    moment = datetime.now().isoformat(timespec="seconds") if stamp is None else stamp
    try:
        banner = f"\n=== start {moment} ===\n"
        handle.write(banner.encode("utf-8"))
        handle.flush()
    except OSError:
        pass
    return handle


def write_crash_log(text: str, *, path: Path) -> Path | None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", errors="replace")
    except OSError:
        return None
    return path


def run_with_crash_log(
    entry: Callable[[], int],
    *,
    log_path: Path | None = None,
    stderr_available: bool | None = None,
) -> int:
    """Run the GUI, persisting a traceback when there is no stderr to print it to.

    Under pythonw.exe sys.stderr is None, so an unhandled exception vanishes
    without a trace. A detached child already has stderr redirected to the same
    log by spawn_detached, so only the None case writes here.
    """
    try:
        return entry()
    except BaseException:
        available = (
            getattr(sys, "stderr", None) is not None
            if stderr_available is None
            else stderr_available
        )
        if not available:
            write_crash_log(
                traceback.format_exc(),
                path=crash_log_path() if log_path is None else log_path,
            )
        raise


def pythonw_executable(python_exe: str) -> str | None:
    path = Path(python_exe)
    if path.name.lower() == "pythonw.exe":
        return str(path)
    if path.name.lower() == "python.exe":
        candidate = path.with_name("pythonw.exe")
        if candidate.exists():
            return str(candidate)
    return None


def is_frozen() -> bool:
    """True inside a PyInstaller bundle, where sys.executable is the app itself."""
    return bool(getattr(sys, "frozen", False))


def should_detach(
    argv: list[str],
    *,
    env: dict[str, str],
    windows: bool,
    executable: str,
    frozen: bool = False,
) -> bool:
    if not windows:
        return False
    # A windowed bundle never had a console to escape, and respawning would
    # hand the app its own .exe as an interpreter.
    if frozen:
        return False
    if any(flag in argv for flag in CONSOLE_FLAGS):
        return False
    if DETACHED_FLAG in argv:
        return False
    if _env_truthy(env.get(CONSOLE_ENV)):
        return False
    if _env_truthy(env.get(DETACHED_ENV)):
        return False
    if Path(executable).name.lower() == "pythonw.exe":
        return False
    return True


def spawn_detached(
    argv: list[str],
    *,
    executable: str,
    env: dict[str, str],
) -> subprocess.Popen:
    child_env = dict(env)
    child_env[DETACHED_ENV] = "1"
    child_argv = list(argv)
    if DETACHED_FLAG not in child_argv:
        child_argv.append(DETACHED_FLAG)
    exe = pythonw_executable(executable) or executable
    log = open_crash_log(crash_log_path(env))
    sink: IO[bytes] | int = subprocess.DEVNULL if log is None else log
    kwargs: dict = {
        "stdin": subprocess.DEVNULL,
        "stdout": sink,
        "stderr": sink,
        "close_fds": os.name != "nt",
        "env": child_env,
    }
    if os.name == "nt":
        kwargs["creationflags"] = (
            subprocess.DETACHED_PROCESS
            | subprocess.CREATE_NEW_PROCESS_GROUP
            | subprocess.CREATE_NO_WINDOW
        )
        startupinfo = subprocess.STARTUPINFO()
        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        startupinfo.wShowWindow = 0
        kwargs["startupinfo"] = startupinfo
    try:
        return subprocess.Popen([exe, *child_argv], **kwargs)
    finally:
        # The child inherited its own handle; the parent copy is dead weight.
        if log is not None:
            log.close()


def strip_launch_flags(argv: list[str]) -> list[str]:
    return [arg for arg in argv if arg not in LAUNCH_FLAGS]


def maybe_detach_and_exit(
    argv: list[str] | None = None,
    *,
    executable: str | None = None,
    env: dict[str, str] | None = None,
    windows: bool | None = None,
    frozen: bool | None = None,
) -> bool:
    using_sys_argv = argv is None
    full_argv = list(sys.argv if using_sys_argv else argv)
    executable = sys.executable if executable is None else executable
    env_map = dict(os.environ if env is None else env)
    is_windows = os.name == "nt" if windows is None else windows
    frozen_app = is_frozen() if frozen is None else frozen
    extra = full_argv[1:] if full_argv else []

    def keep_attached() -> bool:
        if using_sys_argv:
            sys.argv = [full_argv[0], *strip_launch_flags(extra)] if full_argv else []
        return False

    if should_detach(
        extra,
        env=env_map,
        windows=is_windows,
        executable=executable,
        frozen=frozen_app,
    ):
        try:
            spawn_detached(full_argv, executable=executable, env=env_map)
        except OSError:
            return keep_attached()
        return True

    return keep_attached()
