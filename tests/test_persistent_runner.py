"""Bewaakt de blijvende PowerShell-runner met echte PowerShell.

Met een nepmodule in plaats van VirtualDesktop, zodat dit ook loopt op een
machine zonder die module, zoals de CI-runner.
"""

from __future__ import annotations

import shutil
import threading
import time
from pathlib import Path

import pytest

from virtual_desktops import (
    DesktopManager,
    PersistentPowerShellRunner,
    VirtualDesktopError,
)

pytestmark = pytest.mark.skipif(
    not any(shutil.which(exe) for exe in ("powershell.exe", "pwsh.exe")),
    reason="geen PowerShell op deze machine",
)

NEPMODULE = """\
function Get-Echo { param([string]$Tekst) $Tekst }
"""


@pytest.fixture
def nepmodule(tmp_path: Path) -> str:
    pad = tmp_path / "VdmNepModule.psm1"
    pad.write_text(NEPMODULE, encoding="utf-8")
    return str(pad)


@pytest.fixture
def runner(nepmodule: str):
    runner = PersistentPowerShellRunner(module=nepmodule, timeout=20)
    yield runner
    runner.close()


def test_the_process_is_reused_between_calls(runner) -> None:
    runner.run("Write-Output 1")
    eerste = runner._process
    runner.run("Write-Output 2")
    assert runner._process is eerste
    assert eerste.poll() is None


def test_the_module_is_loaded_once_and_stays_available(runner) -> None:
    # De host laadt de module met -Global; elke aanroep in zijn eigen scope
    # moet de commando's toch zien.
    assert runner.run("Get-Echo -Tekst hallo") == "hallo"
    assert runner.run("Get-Echo -Tekst opnieuw") == "opnieuw"


def test_multiline_utf8_survives_the_roundtrip(runner) -> None:
    tekst = "één café ë €"
    script = f"Write-Output '{tekst}'\nWrite-Output 'tweede regel'\n"
    assert runner.run(script) == f"{tekst}\ntweede regel"


def test_variables_do_not_leak_between_calls(runner) -> None:
    # _emit_json valt terug op '[]' als $json leeg is. Lekt $json van een
    # vorige aanroep, dan krijg je stil het verkeerde antwoord.
    runner.run("$json = 'gelekt'")
    assert runner.run("if ($json) { 'gelekt' } else { 'schoon' }") == "schoon"


def test_an_error_is_reported_and_the_next_call_works(runner) -> None:
    with pytest.raises(VirtualDesktopError, match="boem"):
        runner.run("throw 'boem'")
    assert runner.run("Write-Output weer") == "weer"


def test_a_dying_process_is_reported_and_replaced(runner) -> None:
    runner.run("Write-Output warm")
    with pytest.raises(VirtualDesktopError, match="onverwacht"):
        runner.run("[Environment]::Exit(9)")
    assert runner.run("Write-Output vers") == "vers"


def test_a_hanging_call_times_out_and_the_next_call_works(nepmodule: str) -> None:
    runner = PersistentPowerShellRunner(module=nepmodule, timeout=1)
    try:
        runner.run("Write-Output warm")  # de opstart valt niet onder deze time-out
        with pytest.raises(VirtualDesktopError, match="niet op tijd"):
            runner.run("Start-Sleep -Seconds 10")
        assert runner.run("Write-Output vers") == "vers"
    finally:
        runner.close()


def test_two_threads_get_their_own_answers(runner) -> None:
    runner.run("Write-Output warm")
    fouten: list[str] = []

    def werk(naam: str) -> None:
        for index in range(5):
            verwacht = f"{naam}-{index}"
            antwoord = runner.run(f"Write-Output '{verwacht}'")
            if antwoord != verwacht:
                fouten.append(f"{verwacht} kreeg {antwoord}")

    threads = [threading.Thread(target=werk, args=(naam,)) for naam in ("a", "b")]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(30)
    assert fouten == []


def test_close_stops_the_process(runner) -> None:
    runner.run("Write-Output warm")
    proces = runner._process
    runner.close()
    assert proces.poll() is not None
    assert runner._process is None


def test_close_does_not_wait_for_a_call_in_progress(runner) -> None:
    # Bij het afsluiten van de app mag een lopende actie het afsluiten niet
    # tot de time-out ophouden.
    runner.run("Write-Output warm")
    uitkomst: list[object] = []

    def traag() -> None:
        try:
            uitkomst.append(runner.run("Start-Sleep -Seconds 15"))
        except VirtualDesktopError as error:
            uitkomst.append(error)

    thread = threading.Thread(target=traag)
    thread.start()
    time.sleep(0.5)
    begin = time.monotonic()
    runner.close()
    thread.join(10)
    assert time.monotonic() - begin < 5
    assert not thread.is_alive()
    assert isinstance(uitkomst[0], VirtualDesktopError)


def test_a_missing_module_gives_the_install_hint(tmp_path: Path) -> None:
    runner = PersistentPowerShellRunner(module="VdmModuleBestaatNiet")
    try:
        with pytest.raises(VirtualDesktopError, match="Install-Module VirtualDesktop"):
            runner.run("Write-Output niet")
    finally:
        runner.close()


def test_the_manager_skips_the_prelude_for_a_persistent_runner() -> None:
    class Opnemer:
        needs_prelude = False

        def __init__(self) -> None:
            self.scripts: list[str] = []

        def run(self, script: str) -> str:
            self.scripts.append(script)
            return "[]"

    opnemer = Opnemer()
    DesktopManager(opnemer).list_desktops()
    assert "Import-Module" not in opnemer.scripts[0]
    assert "Get-DesktopList" in opnemer.scripts[0]


def test_no_new_process_after_close(runner) -> None:
    # Een worker die bij het afsluiten nog een volgende aanroep doet, mag geen
    # verse PowerShell achterlaten.
    runner.run("Write-Output warm")
    runner.close()
    with pytest.raises(VirtualDesktopError, match="afgesloten"):
        runner.run("Write-Output te laat")
    assert runner._process is None
