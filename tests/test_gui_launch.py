from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from gui_launch import (
    crash_log_path,
    is_frozen,
    maybe_detach_and_exit,
    open_crash_log,
    pythonw_executable,
    run_with_crash_log,
    should_detach,
    spawn_detached,
    write_crash_log,
)


def _windows_python(**kwargs) -> dict:
    defaults = {
        "argv": [],
        "env": {},
        "windows": True,
        "executable": r"C:\Python\python.exe",
    }
    defaults.update(kwargs)
    return defaults


def test_should_detach_by_default_on_windows() -> None:
    assert should_detach(**_windows_python())


def test_should_not_detach_on_non_windows() -> None:
    assert not should_detach(**_windows_python(windows=False, executable="/usr/bin/python"))


def test_should_not_detach_with_console_flag() -> None:
    assert not should_detach(**_windows_python(argv=["--console"]))


def test_should_not_detach_with_attached_flag() -> None:
    assert not should_detach(**_windows_python(argv=["--attached"]))


def test_should_not_detach_when_console_env_set() -> None:
    assert not should_detach(
        **_windows_python(env={"VIRTUAL_DESKTOPS_CONSOLE": "1"})
    )


def test_should_not_detach_when_already_detached() -> None:
    assert not should_detach(
        **_windows_python(env={"VIRTUAL_DESKTOPS_DETACHED": "1"})
    )


def test_should_not_detach_with_detached_flag() -> None:
    assert not should_detach(
        **_windows_python(argv=["--vdm-detached"])
    )


def test_should_not_detach_under_pythonw() -> None:
    assert not should_detach(
        **_windows_python(executable=r"C:\Python\pythonw.exe")
    )


def test_pythonw_executable_next_to_python(tmp_path: Path) -> None:
    python = tmp_path / "python.exe"
    pythonw = tmp_path / "pythonw.exe"
    python.write_bytes(b"")
    pythonw.write_bytes(b"")
    assert pythonw_executable(str(python)) == str(pythonw)


def test_pythonw_executable_missing_returns_none(tmp_path: Path) -> None:
    python = tmp_path / "python.exe"
    python.write_bytes(b"")
    assert pythonw_executable(str(python)) is None


def test_pythonw_executable_passthrough_when_already_pythonw(tmp_path: Path) -> None:
    pythonw = tmp_path / "pythonw.exe"
    pythonw.write_bytes(b"")
    assert pythonw_executable(str(pythonw)) == str(pythonw)


class _FakePopen:
    def __init__(self, args, **kwargs) -> None:
        self.args = args
        self.kwargs = kwargs


def test_spawn_detached_prefers_pythonw(tmp_path: Path, monkeypatch) -> None:
    python = tmp_path / "python.exe"
    pythonw = tmp_path / "pythonw.exe"
    python.write_bytes(b"")
    pythonw.write_bytes(b"")
    monkeypatch.setattr("gui_launch.subprocess.Popen", _FakePopen)

    child = spawn_detached(
        ["virtual_desktops_gui.py"],
        executable=str(python),
        env={"PATH": "x"},
    )

    assert child.args == [str(pythonw), "virtual_desktops_gui.py", "--vdm-detached"]
    assert child.kwargs["stdin"] is subprocess.DEVNULL
    assert child.kwargs["stdout"] is child.kwargs["stderr"]
    assert child.kwargs["env"]["VIRTUAL_DESKTOPS_DETACHED"] == "1"
    assert child.kwargs["env"]["PATH"] == "x"
    flags = child.kwargs["creationflags"]
    assert flags & subprocess.DETACHED_PROCESS
    assert flags & subprocess.CREATE_NEW_PROCESS_GROUP
    assert flags & subprocess.CREATE_NO_WINDOW


def test_spawn_detached_falls_back_to_python(tmp_path: Path, monkeypatch) -> None:
    python = tmp_path / "python.exe"
    python.write_bytes(b"")
    monkeypatch.setattr("gui_launch.subprocess.Popen", _FakePopen)

    child = spawn_detached(
        ["virtual_desktops_gui.py", "--foo"],
        executable=str(python),
        env={},
    )

    assert child.args == [str(python), "virtual_desktops_gui.py", "--foo", "--vdm-detached"]
    assert child.kwargs["env"]["VIRTUAL_DESKTOPS_DETACHED"] == "1"


def test_maybe_detach_spawns_and_returns_true(monkeypatch) -> None:
    spawned: dict = {}

    def fake_spawn(argv, *, executable, env):
        spawned["argv"] = argv
        spawned["executable"] = executable
        spawned["env"] = env
        return _FakePopen(argv)

    monkeypatch.setattr("gui_launch.spawn_detached", fake_spawn)
    result = maybe_detach_and_exit(
        ["virtual_desktops_gui.py"],
        executable=r"C:\Python\python.exe",
        env={"PATH": "x"},
        windows=True,
    )
    assert result is True
    assert spawned["argv"] == ["virtual_desktops_gui.py"]
    assert spawned["executable"] == r"C:\Python\python.exe"


def test_maybe_detach_stays_attached_with_console_flag(monkeypatch) -> None:
    spawned: list = []
    monkeypatch.setattr("gui_launch.spawn_detached", lambda *a, **k: spawned.append(True))
    result = maybe_detach_and_exit(
        ["virtual_desktops_gui.py", "--console"],
        executable=r"C:\Python\python.exe",
        env={},
        windows=True,
    )
    assert result is False
    assert spawned == []


def test_maybe_detach_strips_console_flag_from_sys_argv(monkeypatch) -> None:
    monkeypatch.setattr("sys.argv", ["virtual_desktops_gui.py", "--console"])
    result = maybe_detach_and_exit(
        executable=r"C:\Python\python.exe",
        env={},
        windows=True,
    )
    assert result is False
    assert sys.argv == ["virtual_desktops_gui.py"]


def test_maybe_detach_strips_detached_flag_from_sys_argv(monkeypatch) -> None:
    monkeypatch.setattr("sys.argv", ["virtual_desktops_gui.py", "--vdm-detached"])
    result = maybe_detach_and_exit(
        executable=r"C:\Python\python.exe",
        env={"VIRTUAL_DESKTOPS_DETACHED": "1"},
        windows=True,
    )
    assert result is False
    assert sys.argv == ["virtual_desktops_gui.py"]


def test_maybe_detach_falls_back_when_spawn_fails(monkeypatch) -> None:
    def boom(*args, **kwargs):
        raise OSError("cannot spawn")

    monkeypatch.setattr("gui_launch.spawn_detached", boom)
    assert (
        maybe_detach_and_exit(
            ["virtual_desktops_gui.py"],
            executable=r"C:\Python\python.exe",
            env={},
            windows=True,
        )
        is False
    )


def test_crash_log_path_uses_appdata(tmp_path: Path) -> None:
    path = crash_log_path({"APPDATA": str(tmp_path)})
    assert path == tmp_path / "VirtualDesktopManager" / "launch-error.log"


def test_crash_log_path_falls_back_to_home(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr("gui_launch.Path.home", classmethod(lambda cls: tmp_path))
    path = crash_log_path({})
    assert path == tmp_path / "VirtualDesktopManager" / "launch-error.log"


def test_open_crash_log_creates_parent_and_stamps(tmp_path: Path) -> None:
    target = tmp_path / "nested" / "launch-error.log"
    handle = open_crash_log(target, stamp="EERSTE")
    assert handle is not None
    handle.write(b"boom")
    handle.close()
    text = target.read_text(encoding="utf-8")
    assert "=== start EERSTE ===" in text
    assert text.endswith("boom")


def test_open_crash_log_appends_so_a_second_instance_keeps_the_first(tmp_path: Path) -> None:
    target = tmp_path / "launch-error.log"
    first = open_crash_log(target, stamp="EERSTE")
    assert first is not None
    first.write(b"eerste instantie")
    first.flush()

    second = open_crash_log(target, stamp="TWEEDE")
    assert second is not None
    second.write(b"tweede instantie")
    second.close()
    first.close()

    text = target.read_text(encoding="utf-8")
    assert "eerste instantie" in text
    assert "tweede instantie" in text
    assert "=== start EERSTE ===" in text
    assert "=== start TWEEDE ===" in text


def test_open_crash_log_discards_file_past_the_cap(tmp_path: Path) -> None:
    target = tmp_path / "launch-error.log"
    target.write_bytes(b"x" * 4096)

    handle = open_crash_log(target, max_bytes=1024, stamp="NA-CAP")
    assert handle is not None
    handle.close()

    text = target.read_text(encoding="utf-8")
    assert "x" * 100 not in text
    assert "=== start NA-CAP ===" in text


def test_open_crash_log_keeps_file_under_the_cap(tmp_path: Path) -> None:
    target = tmp_path / "launch-error.log"
    target.write_bytes(b"oude regel")

    handle = open_crash_log(target, max_bytes=1024, stamp="ONDER-CAP")
    assert handle is not None
    handle.close()

    assert "oude regel" in target.read_text(encoding="utf-8")


def test_open_crash_log_returns_none_when_unwritable(tmp_path: Path) -> None:
    blocker = tmp_path / "blocker"
    blocker.write_text("not a directory", encoding="utf-8")
    assert open_crash_log(blocker / "launch-error.log") is None


def test_write_crash_log_returns_none_when_unwritable(tmp_path: Path) -> None:
    blocker = tmp_path / "blocker"
    blocker.write_text("not a directory", encoding="utf-8")
    assert write_crash_log("trace", path=blocker / "launch-error.log") is None


def test_spawn_detached_redirects_output_to_crash_log(tmp_path: Path, monkeypatch) -> None:
    python = tmp_path / "python.exe"
    python.write_bytes(b"")
    monkeypatch.setattr("gui_launch.subprocess.Popen", _FakePopen)

    child = spawn_detached(
        ["virtual_desktops_gui.py"],
        executable=str(python),
        env={"APPDATA": str(tmp_path)},
    )

    log = tmp_path / "VirtualDesktopManager" / "launch-error.log"
    assert log.exists()
    assert child.kwargs["stdout"] is child.kwargs["stderr"]
    assert child.kwargs["stdout"] is not subprocess.DEVNULL
    assert child.kwargs["stdout"].closed


def test_spawn_detached_falls_back_to_devnull_without_log(tmp_path: Path, monkeypatch) -> None:
    python = tmp_path / "python.exe"
    python.write_bytes(b"")
    blocker = tmp_path / "blocker"
    blocker.write_text("not a directory", encoding="utf-8")
    monkeypatch.setattr("gui_launch.subprocess.Popen", _FakePopen)

    child = spawn_detached(
        ["virtual_desktops_gui.py"],
        executable=str(python),
        env={"APPDATA": str(blocker)},
    )

    assert child.kwargs["stdout"] is subprocess.DEVNULL
    assert child.kwargs["stderr"] is subprocess.DEVNULL


def test_run_with_crash_log_returns_exit_code(tmp_path: Path) -> None:
    log = tmp_path / "launch-error.log"
    assert run_with_crash_log(lambda: 0, log_path=log, stderr_available=False) == 0
    assert not log.exists()


def test_run_with_crash_log_writes_traceback_without_stderr(tmp_path: Path) -> None:
    log = tmp_path / "launch-error.log"

    def boom() -> int:
        raise RuntimeError("no PySide6")

    with pytest.raises(RuntimeError):
        run_with_crash_log(boom, log_path=log, stderr_available=False)

    text = log.read_text(encoding="utf-8")
    assert "RuntimeError: no PySide6" in text
    assert "Traceback" in text


def test_run_with_crash_log_skips_file_when_stderr_exists(tmp_path: Path) -> None:
    log = tmp_path / "launch-error.log"

    def boom() -> int:
        raise RuntimeError("visible in the console")

    with pytest.raises(RuntimeError):
        run_with_crash_log(boom, log_path=log, stderr_available=True)

    assert not log.exists()


def test_should_not_detach_when_frozen() -> None:
    assert not should_detach(
        **_windows_python(executable=r"C:\Program Files\VirtueleDesktops\VirtueleDesktops.exe"),
        frozen=True,
    )


def test_should_still_detach_when_not_frozen() -> None:
    assert should_detach(**_windows_python(), frozen=False)


def test_maybe_detach_stays_attached_when_frozen(monkeypatch) -> None:
    spawned: list = []
    monkeypatch.setattr("gui_launch.spawn_detached", lambda *a, **k: spawned.append(True))
    result = maybe_detach_and_exit(
        ["VirtueleDesktops.exe"],
        executable=r"C:\Program Files\VirtueleDesktops\VirtueleDesktops.exe",
        env={},
        windows=True,
        frozen=True,
    )
    assert result is False
    assert spawned == []


def test_is_frozen_reads_sys_attribute(monkeypatch) -> None:
    monkeypatch.delattr(sys, "frozen", raising=False)
    assert is_frozen() is False
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    assert is_frozen() is True


def test_config_dir_name_matches_the_core_module() -> None:
    # gui_launch houdt bewust geen projectimports, dus de constante staat dubbel.
    import gui_launch
    import virtual_desktops

    assert gui_launch.CONFIG_DIR_NAME == virtual_desktops.CONFIG_DIR_NAME


def test_crash_log_lands_next_to_the_config_file(tmp_path: Path) -> None:
    import virtual_desktops

    config = virtual_desktops.config_path()
    assert crash_log_path().parent == config.parent
