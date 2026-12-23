from __future__ import annotations

from virtual_desktops import DesktopManager, main


class ScriptRunner:
    def __init__(self, outputs: list[str]) -> None:
        self.outputs = list(outputs)
        self.scripts: list[str] = []

    def run(self, script: str) -> str:
        self.scripts.append(script)
        return self.outputs.pop(0)


def test_cli_list_prints_desktops(capsys) -> None:
    runner = ScriptRunner(
        [
            '[{"Number":0,"Name":"Allerlei","Visible":true},'
            '{"Number":1,"Name":"SharePoint","Visible":false}]'
        ]
    )
    code = main(["--list"], manager=DesktopManager(runner))
    assert code == 0
    out = capsys.readouterr().out
    assert "0  Allerlei  zichtbaar" in out
    assert "1  SharePoint" in out


def test_cli_switch_uses_name() -> None:
    runner = ScriptRunner(["{}"])
    code = main(["--switch", "SharePoint"], manager=DesktopManager(runner))
    assert code == 0
    assert any("Switch-Desktop" in s and "SharePoint" in s for s in runner.scripts)


def test_cli_ensure_uses_config_defaults(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("APPDATA", str(tmp_path))
    listed = '[{"Number":0,"Name":"Allerlei","Visible":true}]'
    after = (
        '[{"Number":0,"Name":"Allerlei","Visible":true},'
        '{"Number":1,"Name":"SharePoint","Visible":false},'
        '{"Number":2,"Name":"Classroom","Visible":false},'
        '{"Number":3,"Name":"Mail","Visible":false}]'
    )
    runner = ScriptRunner([listed, "{}", "{}", "{}", after])
    code = main(["--ensure"], manager=DesktopManager(runner))
    assert code == 0
    created = [s for s in runner.scripts if "New-Desktop" in s]
    assert len(created) == 3
