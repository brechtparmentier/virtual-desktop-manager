from __future__ import annotations

import base64
import json
import shutil
from pathlib import Path

import pytest

from virtual_desktops import (
    DEFAULT_DESKTOP_NAMES,
    Desktop,
    DesktopManager,
    PowerShellRunner,
    VirtualDesktopError,
    WindowInfo,
    desktop_with_name,
    desktops_from_registry,
    filter_windows,
    load_layout_names,
    load_switcher_position,
    names_to_create,
    normalize_layout_names,
    pack_switcher_geometry,
    parse_desktop_name,
    parse_desktops,
    parse_windows,
    ps_quote,
    resolve_move_target_name,
    save_layout_names,
    save_switcher_position,
    unpack_switcher_geometry,
)


def test_load_layout_names_defaults_when_missing(tmp_path: Path) -> None:
    path = tmp_path / "config.json"
    assert load_layout_names(path) == DEFAULT_DESKTOP_NAMES


def test_load_layout_names_reads_file(tmp_path: Path) -> None:
    path = tmp_path / "config.json"
    path.write_text(
        json.dumps({"desktops": ["Allerlei", "SharePoint"]}), encoding="utf-8"
    )
    assert load_layout_names(path) == ["Allerlei", "SharePoint"]


def test_load_layout_names_keeps_empty_list(tmp_path: Path) -> None:
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"desktops": []}), encoding="utf-8")
    assert load_layout_names(path) == []


def test_save_and_load_roundtrip(tmp_path: Path) -> None:
    path = tmp_path / "VirtualDesktopManager" / "config.json"
    save_layout_names(["Classroom", " Mail ", "Classroom", ""], path)
    assert load_layout_names(path) == ["Classroom", "Mail"]


def test_unpack_switcher_geometry_requires_both_ints() -> None:
    assert unpack_switcher_geometry({"switcher_x": 10, "switcher_y": 20}) == (10, 20)
    assert unpack_switcher_geometry({"switcher_x": 10}) is None
    assert unpack_switcher_geometry({}) is None
    assert unpack_switcher_geometry({"switcher_x": True, "switcher_y": 1}) is None
    assert unpack_switcher_geometry({"switcher_x": 1.5, "switcher_y": 2}) is None


def test_pack_switcher_geometry_keeps_other_keys() -> None:
    original = {"desktops": ["Allerlei"], "switcher_x": 1}
    packed = pack_switcher_geometry(original, 40, 80)
    assert packed == {
        "desktops": ["Allerlei"],
        "switcher_x": 40,
        "switcher_y": 80,
    }
    assert original == {"desktops": ["Allerlei"], "switcher_x": 1}


def test_save_layout_names_preserves_switcher_position(tmp_path: Path) -> None:
    path = tmp_path / "config.json"
    path.write_text(
        json.dumps({"desktops": ["Allerlei"], "switcher_x": 10, "switcher_y": 20}),
        encoding="utf-8",
    )
    save_layout_names(["Mail"], path)
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["desktops"] == ["Mail"]
    assert data["switcher_x"] == 10
    assert data["switcher_y"] == 20


def test_save_and_load_switcher_position_roundtrip(tmp_path: Path) -> None:
    path = tmp_path / "config.json"
    save_layout_names(["Classroom"], path)
    save_switcher_position(120, 16, path)
    assert load_switcher_position(path) == (120, 16)
    assert load_layout_names(path) == ["Classroom"]


def test_load_switcher_position_missing_file(tmp_path: Path) -> None:
    assert load_switcher_position(tmp_path / "config.json") is None


def test_normalize_drops_blanks_and_duplicates() -> None:
    assert normalize_layout_names([" A ", "", "A", "B"]) == ["A", "B"]


def test_names_to_create_skips_existing() -> None:
    existing = [
        Desktop(number=0, name="Allerlei", visible=True),
        Desktop(number=1, name="SharePoint", visible=False),
    ]
    wanted = ["Allerlei", "SharePoint", "Classroom", "Mail"]
    assert names_to_create(existing, wanted) == ["Classroom", "Mail"]


def test_names_to_create_is_empty_when_all_exist() -> None:
    existing = [Desktop(0, "Allerlei", True)]
    assert names_to_create(existing, ["Allerlei"]) == []


def test_parse_desktop_name_strips_and_rejects_blank() -> None:
    assert parse_desktop_name("  Mail  ") == "Mail"
    assert parse_desktop_name("") is None
    assert parse_desktop_name("   ") is None


def test_desktop_with_name_matches_exact_name() -> None:
    mail = Desktop(1, "Mail", False)
    desktops = [Desktop(0, "Allerlei", True), mail]
    assert desktop_with_name(desktops, "Mail") is mail
    assert desktop_with_name(desktops, "mail") is None
    assert desktop_with_name(desktops, "Classroom") is None


def test_resolve_move_target_name_skips_blank() -> None:
    assert resolve_move_target_name("  ", [Desktop(0, "Allerlei", True)]) is None


def test_resolve_move_target_name_reuses_existing() -> None:
    mail = Desktop(1, "Mail", False)
    assert resolve_move_target_name(" Mail ", [mail]) == ("Mail", mail)


def test_resolve_move_target_name_marks_new_desktop() -> None:
    existing = [Desktop(0, "Allerlei", True)]
    assert resolve_move_target_name("Lab", existing) == ("Lab", None)


def test_parse_desktops_accepts_single_object() -> None:
    payload = json.dumps({"Number": 0, "Name": "Allerlei", "Visible": True})
    assert parse_desktops(payload) == [Desktop(0, "Allerlei", True)]


def test_parse_desktops_accepts_array() -> None:
    payload = json.dumps(
        [
            {"Number": 0, "Name": "Allerlei", "Visible": True},
            {"Number": 1, "Name": "SharePoint", "Visible": False},
        ]
    )
    assert parse_desktops(payload) == [
        Desktop(0, "Allerlei", True),
        Desktop(1, "SharePoint", False),
    ]


def test_parse_desktops_empty_payload() -> None:
    assert parse_desktops("  ") == []


def test_parse_desktops_reads_marked_payload() -> None:
    payload = (
        "WARNING: unapproved verb\n"
        "VDJSON_BEGIN\n"
        '[{"Number":0,"Name":"Allerlei","Visible":true}]\n'
        "VDJSON_END\n"
    )
    assert parse_desktops(payload) == [Desktop(0, "Allerlei", True)]


def test_parse_desktops_strips_bom() -> None:
    payload = "\ufeff" + json.dumps(
        {"Number": 0, "Name": "Allerlei", "Visible": True}
    )
    assert parse_desktops(payload) == [Desktop(0, "Allerlei", True)]


def test_filter_windows_excludes_own_pid() -> None:
    windows = [
        WindowInfo(pid=10, process_name="outlook", title="Inbox", hwnd=1),
        WindowInfo(pid=99, process_name="python", title="Virtuele desktops", hwnd=2),
    ]
    assert filter_windows(windows, exclude_pid=99) == [windows[0]]


def test_parse_windows_maps_fields() -> None:
    payload = json.dumps(
        {
            "Pid": 10,
            "ProcessName": "outlook",
            "Title": "Inbox - Outlook",
            "Hwnd": 12345,
            "Pinned": True,
        }
    )
    windows = parse_windows(payload)
    assert windows == [
        WindowInfo(
            pid=10,
            process_name="outlook",
            title="Inbox - Outlook",
            hwnd=12345,
            pinned=True,
        )
    ]


def test_ps_quote_escapes_single_quotes() -> None:
    assert ps_quote("O'Reilly") == "'O''Reilly'"


@pytest.mark.parametrize("editie", ["powershell.exe", "pwsh.exe"])
def test_ps_quote_keeps_every_quote_as_plain_text(editie: str) -> None:
    if shutil.which(editie) is None:
        pytest.skip(f"{editie} staat hier niet")
    namen = [
        f"Foto{teken}s; Write-Output LEK; {teken}x \u201cy\u201d $(1+1)"
        for teken in "'\u2018\u2019\u201a\u201b"
    ]
    script = "\n".join(
        "[Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes(" + ps_quote(naam) + "))"
        for naam in namen
    )
    uitvoer = PowerShellRunner(editie).run(script).split()
    assert [base64.b64decode(regel).decode("utf-8") for regel in uitvoer] == namen


class ScriptRunner:
    def __init__(self, outputs: list[str]) -> None:
        self.outputs = list(outputs)
        self.scripts: list[str] = []

    def run(self, script: str) -> str:
        self.scripts.append(script)
        if not self.outputs:
            raise AssertionError(f"geen output meer voor script: {script}")
        return self.outputs.pop(0)


def test_ensure_layout_creates_only_missing() -> None:
    listed = json.dumps(
        [
            {"Number": 0, "Name": "Allerlei", "Visible": True},
            {"Number": 1, "Name": "SharePoint", "Visible": False},
        ]
    )
    listed_after = json.dumps(
        [
            {"Number": 0, "Name": "Allerlei", "Visible": True},
            {"Number": 1, "Name": "SharePoint", "Visible": False},
            {"Number": 2, "Name": "Classroom", "Visible": False},
        ]
    )
    runner = ScriptRunner([listed, "{}", listed_after])
    manager = DesktopManager(runner)
    result = manager.ensure_layout(["Allerlei", "SharePoint", "Classroom"])
    assert [d.name for d in result] == ["Allerlei", "SharePoint", "Classroom"]
    assert any("New-Desktop" in script for script in runner.scripts)
    create_scripts = [s for s in runner.scripts if "New-Desktop" in s]
    assert len(create_scripts) == 1
    assert "Classroom" in create_scripts[0]


def test_list_desktops_raises_virtual_desktop_error() -> None:
    class Boom:
        def run(self, script: str) -> str:
            raise VirtualDesktopError("module ontbreekt")

    manager = DesktopManager(Boom())
    with pytest.raises(VirtualDesktopError, match="module ontbreekt"):
        manager.list_desktops()


def test_powershell_runner_hides_console_on_windows(monkeypatch) -> None:
    import subprocess

    from virtual_desktops import PowerShellRunner

    captured: dict = {}

    def fake_run(args, **kwargs):
        captured["kwargs"] = kwargs

        class Result:
            returncode = 0
            stdout = b"ok"
            stderr = b""

        return Result()

    monkeypatch.setattr(subprocess, "run", fake_run)
    monkeypatch.setattr("virtual_desktops.os.name", "nt")
    PowerShellRunner().run("Write-Output ok")
    flags = captured["kwargs"].get("creationflags", 0)
    assert flags & subprocess.CREATE_NO_WINDOW


def test_prelude_does_not_scan_every_module_folder() -> None:
    # Get-Module -ListAvailable doorzocht bij elke aanroep alle modulemappen en
    # kostte zo een groot deel van elke actie.
    from virtual_desktops import PRELUDE

    code = [line for line in PRELUDE.splitlines() if not line.lstrip().startswith("#")]
    assert not any("-ListAvailable" in line for line in code)


def _powershell_present() -> bool:
    import shutil

    return any(shutil.which(exe) for exe in ("powershell.exe", "pwsh.exe"))


@pytest.mark.skipif(not _powershell_present(), reason="geen PowerShell op deze machine")
def test_prelude_still_reports_a_missing_module_clearly() -> None:
    # Echte PowerShell, met een modulenaam die nergens bestaat: zo loopt dit ook
    # op een machine zonder VirtualDesktop, zoals de CI-runner.
    from virtual_desktops import PRELUDE, PowerShellRunner

    script = PRELUDE.replace("VirtualDesktop", "VdmModuleBestaatNiet")
    assert script != PRELUDE
    with pytest.raises(VirtualDesktopError, match="Install-Module VirtualDesktop"):
        PowerShellRunner().run(script + "Write-Output 'niet bereikt'\n")


@pytest.mark.skipif(not _powershell_present(), reason="geen PowerShell op deze machine")
def test_prelude_keeps_other_import_errors(tmp_path: Path) -> None:
    # Een module die wel bestaat maar niet laadt, mag niet als "niet
    # geïnstalleerd" gemeld worden: dan stuurt de melding je de verkeerde kant op.
    from virtual_desktops import MODULE_MISSING_MESSAGE, PRELUDE, PowerShellRunner

    kapot = tmp_path / "VdmKapotteModule.psm1"
    kapot.write_text("throw 'kapotte module'\n", encoding="utf-8")
    script = PRELUDE.replace("Import-Module VirtualDesktop", f"Import-Module {ps_quote(str(kapot))}")
    assert script != PRELUDE
    with pytest.raises(VirtualDesktopError) as error:
        PowerShellRunner().run(script)
    assert MODULE_MISSING_MESSAGE not in str(error.value)
    assert "kapotte module" in str(error.value)


def test_translate_powershell_error_replaces_the_marker() -> None:
    from virtual_desktops import (
        MODULE_MISSING_MARKER,
        MODULE_MISSING_MESSAGE,
        translate_powershell_error,
    )

    noise = "\n".join(
        [
            "At line:5 char:1",
            f"+ throw '{MODULE_MISSING_MARKER}'",
            "    + CategoryInfo : OperationStopped",
        ]
    )
    assert translate_powershell_error(noise) == MODULE_MISSING_MESSAGE
    assert "Install-Module VirtualDesktop" in translate_powershell_error(noise)


def test_translate_powershell_error_leaves_other_errors_alone() -> None:
    from virtual_desktops import translate_powershell_error

    assert translate_powershell_error("Iets anders ging mis") == "Iets anders ging mis"
    assert translate_powershell_error("") == ""


def test_runner_reports_a_missing_module_readably(monkeypatch) -> None:
    import subprocess

    from virtual_desktops import (
        MODULE_MISSING_MARKER,
        PowerShellRunner,
        VirtualDesktopError,
    )

    def fake_run(args, **kwargs):
        class Result:
            returncode = 1
            stdout = b""
            stderr = f"throw '{MODULE_MISSING_MARKER}'".encode("utf-8")

        return Result()

    monkeypatch.setattr(subprocess, "run", fake_run)
    with pytest.raises(VirtualDesktopError, match="Install-Module VirtualDesktop"):
        PowerShellRunner().run("Write-Output ok")


def _fake_powershell(monkeypatch, answers: dict[str, object]) -> list[str]:
    """Vervang subprocess.run: per uitvoerbaar bestand een vast antwoord.

    Een string is stdout bij exit 0, een Exception wordt opgeworpen, en de
    marker-string komt terug als stderr bij exit 1.
    """
    import subprocess

    calls: list[str] = []

    def fake_run(args, **kwargs):
        executable = args[0]
        calls.append(executable)
        answer = answers[executable]
        if isinstance(answer, Exception):
            raise answer

        class Result:
            returncode = 0 if isinstance(answer, str) else 1
            stdout = answer.encode("utf-8") if isinstance(answer, str) else b""
            stderr = b"" if isinstance(answer, str) else answer[1].encode("utf-8")

        return Result()

    monkeypatch.setattr(subprocess, "run", fake_run)
    return calls


def test_runner_falls_back_to_pwsh_when_the_module_is_missing(monkeypatch) -> None:
    from virtual_desktops import MODULE_MISSING_MARKER, PowerShellRunner

    calls = _fake_powershell(
        monkeypatch,
        {
            "powershell.exe": ("fout", f"throw '{MODULE_MISSING_MARKER}'"),
            "pwsh.exe": "ok",
        },
    )
    runner = PowerShellRunner()
    assert runner.run("Write-Output ok") == "ok"
    assert calls == ["powershell.exe", "pwsh.exe"]


def test_runner_remembers_the_edition_that_worked(monkeypatch) -> None:
    from virtual_desktops import MODULE_MISSING_MARKER, PowerShellRunner

    calls = _fake_powershell(
        monkeypatch,
        {
            "powershell.exe": ("fout", f"throw '{MODULE_MISSING_MARKER}'"),
            "pwsh.exe": "ok",
        },
    )
    runner = PowerShellRunner()
    runner.run("Write-Output ok")
    runner.run("Write-Output ok")
    # De tweede oproep gaat rechtstreeks naar de editie die het deed.
    assert calls == ["powershell.exe", "pwsh.exe", "pwsh.exe"]
    assert runner.executable == "pwsh.exe"


def test_runner_falls_back_when_powershell_is_absent(monkeypatch) -> None:
    from virtual_desktops import PowerShellRunner

    calls = _fake_powershell(
        monkeypatch,
        {"powershell.exe": FileNotFoundError("weg"), "pwsh.exe": "ok"},
    )
    assert PowerShellRunner().run("Write-Output ok") == "ok"
    assert calls == ["powershell.exe", "pwsh.exe"]


def test_runner_does_not_retry_a_genuine_script_error(monkeypatch) -> None:
    from virtual_desktops import PowerShellRunner, VirtualDesktopError

    calls = _fake_powershell(
        monkeypatch,
        {"powershell.exe": ("fout", "Get-Desktop : iets liep mis"), "pwsh.exe": "ok"},
    )
    with pytest.raises(VirtualDesktopError, match="iets liep mis"):
        PowerShellRunner().run("Write-Output ok")
    # Een echte scriptfout is geen reden om een andere editie te proberen.
    assert calls == ["powershell.exe"]


def test_runner_reports_the_module_hint_when_no_edition_has_it(monkeypatch) -> None:
    from virtual_desktops import (
        MODULE_MISSING_MARKER,
        PowerShellRunner,
        VirtualDesktopError,
    )

    missing = ("fout", f"throw '{MODULE_MISSING_MARKER}'")
    calls = _fake_powershell(
        monkeypatch, {"powershell.exe": missing, "pwsh.exe": missing}
    )
    with pytest.raises(VirtualDesktopError, match="Install-Module VirtualDesktop"):
        PowerShellRunner().run("Write-Output ok")
    assert calls == ["powershell.exe", "pwsh.exe"]


def test_runner_honours_an_explicit_executable(monkeypatch) -> None:
    from virtual_desktops import MODULE_MISSING_MARKER, PowerShellRunner, VirtualDesktopError

    calls = _fake_powershell(
        monkeypatch,
        {
            "powershell.exe": ("fout", f"throw '{MODULE_MISSING_MARKER}'"),
            "pwsh.exe": "ok",
        },
    )
    with pytest.raises(VirtualDesktopError):
        PowerShellRunner("powershell.exe").run("Write-Output ok")
    assert calls == ["powershell.exe"]


def _nep_git(subject: str = "chore: iets", status: str = "") -> object:
    """Runner die git nabootst; onthoudt welke refs bevraagd werden."""

    class Nep:
        def __init__(self) -> None:
            self.refs: list[str] = []

        def __call__(self, args, root, index=None):
            if args[0] == "log":
                return subject
            if args[0] == "rev-parse":
                self.refs.append(args[-1])
                return "ab12cd3"
            if args[0] == "status":
                return status
            return ""

    return Nep()


def test_git_sha_reports_a_short_sha(tmp_path) -> None:
    from build_stamp import git_sha

    nep = _nep_git()
    assert git_sha(tmp_path, nep) == "ab12cd3"
    assert nep.refs == ["HEAD"]


def test_git_sha_marks_a_dirty_tree(tmp_path) -> None:
    from build_stamp import git_sha

    assert git_sha(tmp_path, _nep_git(status=" M virtual_desktops.py")) == "ab12cd3-dirty"


def test_git_sha_skips_the_gitbutler_workspace_commit(tmp_path) -> None:
    from build_stamp import WORKSPACE_SUBJECT, git_sha

    # De workspace-commit zegt niets over de code; de branch eronder wel.
    nep = _nep_git(subject=WORKSPACE_SUBJECT)
    assert git_sha(tmp_path, nep) == "ab12cd3"
    assert nep.refs == ["HEAD^"]


def test_git_sha_is_empty_without_git(tmp_path) -> None:
    from build_stamp import git_sha

    # Geen git of geen repository: een build mag daar niet op stuklopen.
    assert git_sha(tmp_path, lambda args, root, index=None: "") == ""


def test_version_label_falls_back_to_the_bare_version(monkeypatch) -> None:
    import builtins

    import virtual_desktops
    from virtual_desktops import APP_VERSION

    echt = builtins.__import__

    def zonder_build_info(naam, *args, **kwargs):
        if naam == "build_info":
            raise ImportError("geen stempel in een broncheckout")
        return echt(naam, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", zonder_build_info)
    assert virtual_desktops.build_sha() == ""
    assert virtual_desktops.version_label() == APP_VERSION


def test_version_label_appends_the_stamp(monkeypatch) -> None:
    import sys
    import types

    import virtual_desktops
    from virtual_desktops import APP_VERSION

    stub = types.ModuleType("build_info")
    stub.GIT_SHA = "ab12cd3"  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "build_info", stub)
    assert virtual_desktops.build_sha() == "ab12cd3"
    assert virtual_desktops.version_label() == f"{APP_VERSION}+ab12cd3"


def test_the_spec_stamps_the_sha_into_the_resource() -> None:
    from pathlib import Path

    spec = (Path(__file__).resolve().parent.parent / "packaging"
            / "VirtueleDesktops.spec").read_text(encoding="utf-8")
    # Zonder deze drie hangt de stempel nergens aan vast.
    assert "from build_stamp import git_sha" in spec
    assert 'StringStruct("ProductVersion", PRODUCT_VERSION)' in spec
    assert '"build_info"' in spec, "build_info wordt enkel dynamisch geimporteerd"


def test_version_tuple_pads_to_four_numbers() -> None:
    from virtual_desktops import version_tuple

    assert version_tuple("1.0.0") == (1, 0, 0, 0)
    assert version_tuple("1.2.3.4") == (1, 2, 3, 4)
    assert version_tuple("2.0") == (2, 0, 0, 0)


def test_version_tuple_ignores_a_prerelease_suffix() -> None:
    from virtual_desktops import version_tuple

    # Niet (1, 0, 1, 0): de 1 uit 'rc1' hoort er niet bij te komen.
    assert version_tuple("1.0.0-rc1") == (1, 0, 0, 0)
    assert version_tuple("1.0.0+build7") == (1, 0, 0, 0)


def test_version_tuple_clamps_to_sixteen_bits() -> None:
    from virtual_desktops import version_tuple

    assert version_tuple("1.0.99999") == (1, 0, 65535, 0)


def test_version_tuple_survives_nonsense() -> None:
    from virtual_desktops import version_tuple

    assert version_tuple("") == (0, 0, 0, 0)
    assert version_tuple("geen versie") == (0, 0, 0, 0)


def test_version_tuple_defaults_to_app_version() -> None:
    from virtual_desktops import APP_VERSION, version_tuple

    assert version_tuple() == version_tuple(APP_VERSION)


def test_app_version_starts_with_a_digit() -> None:
    from virtual_desktops import APP_VERSION, version_tuple

    # version_tuple neemt enkel leidende cijfers, dus een 'v'-prefix zou
    # stilzwijgend (0, ...) opleveren in de Windows-resource.
    assert APP_VERSION[:1].isdigit(), f"APP_VERSION={APP_VERSION!r} moet met een cijfer beginnen"
    assert version_tuple() != (0, 0, 0, 0)


CLIXML_ERROR = (
    '#< CLIXML@NL@<Objs Version="1.1.0.1" xmlns="http://schemas.microsoft.com/powershell/2004/04">'
    '<Obj S="progress" RefId="0"><MS><AV>Preparing modules for first use.</AV></MS></Obj>'
    '<S S="Error">Pin-Window : Kan element niet vinden._x000D__x000A_</S>'
    '<S S="Error">At line:7 char:1_x000D__x000A_</S>'
    '<S S="Error"> _x000D__x000A_</S></Objs>'
).replace("@NL@", chr(10))


def test_strip_clixml_returns_only_the_error_lines() -> None:
    from virtual_desktops import strip_clixml

    result = strip_clixml(CLIXML_ERROR)
    assert result.splitlines() == [
        "Pin-Window : Kan element niet vinden.",
        "At line:7 char:1",
    ]
    assert "<Objs" not in result
    assert "Preparing modules" not in result


def test_strip_clixml_keeps_the_text_before_the_payload() -> None:
    from virtual_desktops import strip_clixml

    result = strip_clixml("Switcher vastpinnen mislukt: " + CLIXML_ERROR)
    assert result.startswith("Switcher vastpinnen mislukt:")
    assert "Pin-Window : Kan element niet vinden." in result


PWSH_CLIXML_ERROR = (
    '#< CLIXML@NL@<Objs Version="1.1.0.1" xmlns="http://schemas.microsoft.com/powershell/2004/04">'
    '<S S="Error">_x001B_[31;1mPin-Window: _x001B_[0m_x000D__x000A_</S>'
    '<S S="Error">_x001B_[31;1m_x001B_[36;1m   7 | _x001B_[0m Pin-Window -Hwnd'
    ' ([IntPtr]3019812)_x000D__x000A_</S>'
    '<S S="Error">_x001B_[31;1mException calling "PinWindow": '
    '"Kan element niet vinden."_x001B_[0m_x000D__x000A_</S></Objs>'
).replace("@NL@", chr(10))


def test_strip_clixml_removes_the_colours_of_powershell_7() -> None:
    from virtual_desktops import strip_clixml

    result = strip_clixml(PWSH_CLIXML_ERROR)
    assert "_x001B_" not in result
    assert chr(27) not in result
    assert "[31;1m" not in result
    assert result.splitlines() == [
        "Pin-Window:",
        "   7 |  Pin-Window -Hwnd ([IntPtr]3019812)",
        'Exception calling "PinWindow": "Kan element niet vinden."',
    ]


def test_strip_ansi_leaves_ordinary_text_alone() -> None:
    from virtual_desktops import strip_ansi

    assert strip_ansi("gewone tekst") == "gewone tekst"
    assert strip_ansi(chr(27) + "[0mklaar") == "klaar"


def test_prelude_asks_powershell_7_for_plain_text() -> None:
    from virtual_desktops import PRELUDE

    lines = PRELUDE.splitlines()
    style = [line for line in lines if "PSStyle" in line and "OutputRendering" in line]
    assert style, "PRELUDE vraagt PowerShell 7 niet om ongekleurde uitvoer"
    # Windows PowerShell kent $PSStyle niet, dus de regel moet bewaakt zijn.
    assert style[0].startswith("if ($PSStyle)")


def test_strip_clixml_leaves_plain_text_alone() -> None:
    from virtual_desktops import strip_clixml

    assert strip_clixml("Gewone fout") == "Gewone fout"
    assert strip_clixml("") == ""


def test_translate_powershell_error_also_strips_clixml() -> None:
    from virtual_desktops import translate_powershell_error

    result = translate_powershell_error(CLIXML_ERROR)
    assert "<S S=" not in result
    assert "Kan element niet vinden." in result


def test_module_marker_wins_over_clixml_stripping() -> None:
    from virtual_desktops import (
        MODULE_MISSING_MARKER,
        MODULE_MISSING_MESSAGE,
        translate_powershell_error,
    )

    payload = f'#< CLIXML<S S="Error">throw {MODULE_MISSING_MARKER}</S>'
    assert translate_powershell_error(payload) == MODULE_MISSING_MESSAGE


# Registervorm zoals activity_capture ze teruggeeft: GUID's in hoofdletters
# tussen accolades, op de volgorde van VirtualDesktopIDs.
EERSTE = "{51EBD6E6-DE64-471E-B7FC-E80E1E634A75}"
TWEEDE = "{E0E0B1D9-60CA-46D4-94E1-B66D72C84374}"
VERWIJDERD = "{11111111-2222-3333-4444-555555555555}"


def test_desktops_from_registry_matches_get_desktop_list() -> None:
    result = desktops_from_registry(
        [EERSTE, TWEEDE],
        {EERSTE: "Allerlei", TWEEDE: "Mail"},
        TWEEDE,
    )
    assert result == [
        Desktop(0, "Allerlei", False),
        Desktop(1, "Mail", True),
    ]


def test_desktops_from_registry_names_an_unnamed_desktop_like_the_module() -> None:
    result = desktops_from_registry([EERSTE, TWEEDE], {EERSTE: "Allerlei"}, EERSTE)
    assert result[1] == Desktop(1, "Desktop 2", False)


def test_desktops_from_registry_skips_removed_desktops() -> None:
    result = desktops_from_registry(
        [TWEEDE], {EERSTE: "Weg", VERWIJDERD: "Ook weg", TWEEDE: "Mail"}, TWEEDE
    )
    assert result == [Desktop(0, "Mail", True)]


def test_desktops_from_registry_ignores_guid_case() -> None:
    result = desktops_from_registry([EERSTE], {EERSTE: "Allerlei"}, EERSTE.lower())
    assert result == [Desktop(0, "Allerlei", True)]


def test_poll_desktops_reads_the_registry_without_powershell() -> None:
    runner = ScriptRunner([])
    manager = DesktopManager(
        runner, registry_reader=lambda: [Desktop(0, "Allerlei", True)]
    )
    assert manager.poll_desktops() == [Desktop(0, "Allerlei", True)]
    assert runner.scripts == []


def test_poll_desktops_falls_back_to_powershell_when_the_registry_is_empty() -> None:
    listed = json.dumps([{"Number": 0, "Name": "Allerlei", "Visible": True}])
    runner = ScriptRunner([listed])
    manager = DesktopManager(runner, registry_reader=lambda: [])
    assert manager.poll_desktops() == [Desktop(0, "Allerlei", True)]
    assert len(runner.scripts) == 1


def test_poll_desktops_falls_back_when_the_registry_cannot_be_read() -> None:
    def kapot() -> list[Desktop]:
        raise OSError("toegang geweigerd")

    listed = json.dumps([{"Number": 0, "Name": "Allerlei", "Visible": True}])
    runner = ScriptRunner([listed])
    manager = DesktopManager(runner, registry_reader=kapot)
    assert manager.poll_desktops() == [Desktop(0, "Allerlei", True)]
