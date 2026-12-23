from __future__ import annotations

from reopen_rules import (
    EditorWindow,
    decide_reopen,
    editor_windows,
    explorer_folder,
    file_from_command_line,
    match_editor_window,
    notepad3_file,
    notepadpp_file,
)

CODE = r"C:\Users\b\AppData\Local\Programs\Microsoft VS Code\Code.exe"
STORAGE = {
    "windowsState": {
        "lastActiveWindow": {
            "workspaceIdentifier": {
                "id": "a",
                "configURIPath": "file:///d%3A/repos/ws_Voorbeeld/Voorbeeld.code-workspace",
            }
        },
        "openedWindows": [
            {
                "workspaceIdentifier": {
                    "id": "a",
                    "configURIPath": "file:///d%3A/repos/ws_Voorbeeld/Voorbeeld.code-workspace",
                }
            },
            {
                "workspaceIdentifier": {
                    "id": "b",
                    "configURIPath": "vscode-remote://ssh-remote%2Bdevserver/home/dev/repos/ws/Webwinkel.code-workspace",
                },
                "remoteAuthority": "ssh-remote+devserver",
            },
            {"folder": "file:///d%3A/repos/mijn_project"},
            {"folder": "file:///d%3A/repos/repo"},
            {"folder": "file:///d%3A/repos/repo-oud"},
        ],
    }
}


def alles_bestaat(_path: str) -> bool:
    return True


def niets_bestaat(_path: str) -> bool:
    return False


def beslis(title: str, exe: str = CODE, *, command_line: str = "", exists=alles_bestaat):
    return decide_reopen(
        exe_path=exe,
        process_name="",
        title=title,
        command_line=command_line,
        editor_candidates=editor_windows(STORAGE),
        exists=exists,
    )


# ------------------------------------------------------------ VS Code / Cursor


def test_storage_json_gives_folders_and_workspaces() -> None:
    found = editor_windows(STORAGE)
    assert EditorWindow(
        "Voorbeeld (Workspace)",
        r"D:\repos\ws_Voorbeeld\Voorbeeld.code-workspace",
        True,
        False,
    ) in found
    assert EditorWindow(
        "mijn_project",
        r"D:\repos\mijn_project",
        False,
        False,
    ) in found
    # lastActiveWindow staat ook in openedWindows: niet dubbel.
    assert len(found) == 5


def test_broken_storage_gives_nothing() -> None:
    assert editor_windows(None) == []
    assert editor_windows({"windowsState": "x"}) == []


def test_workspace_window_reopens_its_workspace_file() -> None:
    result = beslis(
        "Een lange bestandsnaa… - Voorbeeld (Workspace) - Mijn profiel - Visual Studio Code"
    )
    assert result.command == (
        CODE,
        r"D:\repos\ws_Voorbeeld\Voorbeeld.code-workspace",
    )


def test_folder_window_reopens_its_folder() -> None:
    result = beslis("● parking.py - mijn_project - Visual Studio Code")
    assert result.command == (CODE, r"D:\repos\mijn_project")


def test_remote_workspace_uses_file_uri() -> None:
    result = beslis(
        "bestelling.py - Webwinkel (Workspace) [SSH: devserver] - Mijn profiel - Visual Studio Code",
        exists=niets_bestaat,
    )
    assert result.command[1] == "--file-uri"
    assert result.command[2].startswith("vscode-remote://")


def test_similar_folder_names_do_not_mix() -> None:
    assert beslis("a.txt - repo - Visual Studio Code").command[1] == r"D:\repos\repo"
    assert beslis("a.txt - repo-oud - Visual Studio Code").command[1] == r"D:\repos\repo-oud"


def test_unknown_vscode_window_is_manual() -> None:
    result = beslis("Welkom - Visual Studio Code")
    assert not result.possible
    assert "niet gevonden" in result.reason


def test_vanished_folder_is_manual() -> None:
    result = beslis(
        "x - mijn_project - Visual Studio Code", exists=niets_bestaat
    )
    assert not result.possible


def test_cursor_uses_the_same_rule() -> None:
    cursor = r"C:\Users\b\AppData\Local\Programs\cursor\Cursor.exe"
    result = beslis("x - repo - Cursor", exe=cursor)
    assert result.command == (cursor, r"D:\repos\repo")
    assert result.label.startswith("Cursor:")


def test_ambiguous_match_is_manual() -> None:
    dubbel = [
        EditorWindow("repo", r"C:\a\repo", False, False),
        EditorWindow("repo", r"D:\b\repo", False, False),
    ]
    assert match_editor_window("x - repo - Visual Studio Code", dubbel) is None


# ------------------------------------------------------------ titels


def test_notepadpp_path_from_title() -> None:
    assert notepadpp_file(r"*D:\notities\plan.txt - Notepad++") == r"D:\notities\plan.txt"
    assert notepadpp_file("new 1 - Notepad++") is None
    result = beslis(r"D:\notities\plan.txt - Notepad++", exe=r"C:\npp\notepad++.exe")
    assert result.command == (r"C:\npp\notepad++.exe", r"D:\notities\plan.txt")


def test_notepad3_path_from_title() -> None:
    title = r"* inventaris.txt [C:\Users\b\Map & Co\Lijsten] - Notepad3"
    assert notepad3_file(title) == r"C:\Users\b\Map & Co\Lijsten\inventaris.txt"
    assert notepad3_file("* Naamloos - Notepad3") is None


def test_explorer_folder_from_title() -> None:
    assert explorer_folder(r"C:\Users\b\Downloads - Verkenner") == r"C:\Users\b\Downloads"
    assert explorer_folder("Downloads - Verkenner") is None
    result = beslis(r"C:\Users\b\Downloads - Verkenner", exe=r"C:\Windows\explorer.exe")
    assert result.command == (r"C:\Windows\explorer.exe", r"C:\Users\b\Downloads")


# ------------------------------------------------------------ opdrachtregel


def test_office_file_from_command_line() -> None:
    word = r"C:\Office\WINWORD.EXE"
    line = f'"{word}" /n "D:\\Docs\\Verslag vergadering.docx" /o ""'
    assert file_from_command_line(line, "Verslag vergadering - Word", alles_bestaat) == (
        r"D:\Docs\Verslag vergadering.docx"
    )
    result = beslis("Verslag vergadering.docx - Word", exe=word, command_line=line)
    assert result.command == (word, r"D:\Docs\Verslag vergadering.docx")


def test_second_document_in_same_word_process_is_manual() -> None:
    word = r"C:\Office\WINWORD.EXE"
    line = f'"{word}" /n "D:\\Docs\\Eerste.docx"'
    result = beslis("Tweede - Word", exe=word, command_line=line)
    assert not result.possible


def test_missing_file_is_manual() -> None:
    line = r'"C:\Windows\notepad.exe" D:\weg\notitie.txt'
    result = beslis(
        "notitie.txt - Kladblok",
        exe=r"C:\Windows\notepad.exe",
        command_line=line,
        exists=niets_bestaat,
    )
    assert not result.possible


# ------------------------------------------------------------ nooit heropenen


def test_browsers_are_manual_with_the_title_kept() -> None:
    for exe in (r"C:\Chrome\chrome.exe", r"C:\Edge\msedge.exe", r"C:\FF\firefox.exe"):
        result = beslis("Nieuwsbrief - Google Chrome", exe=exe)
        assert not result.possible
        assert "Tabbladen" in result.reason


def test_terminals_are_manual() -> None:
    result = beslis("PS7 - bin/script", exe=r"C:\WT\WindowsTerminal.exe")
    assert not result.possible


def test_unknown_program_is_manual() -> None:
    assert not beslis("Sonos", exe="").possible
    assert not beslis("Sonos", exe=r"C:\Sonos\Sonos.exe").possible


# ------------------------------------------------------------ recente bestanden


TYPORA = r"C:\Users\b\AppData\Local\Programs\Typora\Typora.exe"
RECENT = [
    r"C:\Users\b\Downloads\Een lange naam met spaties-20260102-0304.md",
    r"C:\Users\b\Downloads\notities.md",
    r"D:\werk\notities.md",
]


def test_typora_history_is_hex_encoded_json(tmp_path) -> None:
    import json

    from reopen_rules import read_typora_recent

    data = {"recentDocument": [{"name": "a.md", "path": r"C:\x\a.md"}, "rommel"]}
    history = tmp_path / "history.data"
    history.write_text(json.dumps(data).encode("utf-8").hex(), encoding="ascii")
    assert read_typora_recent(history) == [r"C:\x\a.md"]
    history.write_text("geen hex", encoding="ascii")
    assert read_typora_recent(history) == []
    assert read_typora_recent(tmp_path / "weg.data") == []


def test_typora_window_reopens_its_recent_file() -> None:
    result = decide_reopen(
        exe_path=TYPORA,
        process_name="Typora.exe",
        title="Een lange naam met spaties-20260102-0304.md - Typora",
        command_line=f'"{TYPORA}" ',
        recent_documents=RECENT,
        exists=alles_bestaat,
    )
    assert result.command == (TYPORA, RECENT[0])


def test_same_name_in_two_folders_is_manual() -> None:
    from reopen_rules import file_from_recent

    assert file_from_recent("notities.md - Typora", RECENT, alles_bestaat) is None
    assert file_from_recent("weg.md - Typora", RECENT, alles_bestaat) is None
