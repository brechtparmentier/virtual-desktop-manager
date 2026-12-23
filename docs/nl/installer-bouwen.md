# Installer bouwen

*[English](../build-installer.md)*

Voor een losstaande installatie zonder Python op de doelmachine: PyInstaller
bundelt de app tot een windowed `.exe` (dus zonder console, zonder respawn) en
Inno Setup 6 verpakt die tot een setup.

```text
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements-build.txt
packaging\build.cmd
```

`build.cmd` gebruikt `.venv\Scripts\python.exe` zodra die map bestaat, en valt
anders terug op de `python` uit je PATH. De build-tooling hoeft dus niet in je
systeem-Python te staan.

Het resultaat staat in `dist\installer\VirtueleDesktops-<versie>-setup.exe`.
`build.cmd` doet vier stappen: versie lezen uit `APP_VERSION` in
`virtual_desktops.py`, `assets\virtuele-desktops.ico` genereren uit hetzelfde
icoon dat de GUI in het systeemvak tekent, PyInstaller draaien, en ISCC
aanroepen.

De setup installeert per gebruiker in `%LOCALAPPDATA%\Programs`, dus zonder
UAC-prompt. Bij het installeren kun je optioneel een bureaubladsnelkoppeling en
autostart bij aanmelden aanzetten. Verwijderen laat `config.json` staan.

De VirtualDesktop-PowerShell-module wordt **niet** meegeleverd; die blijft een
vereiste op de doelmachine:

```text
Install-Module VirtualDesktop -Scope CurrentUser
```

Het maakt niet uit onder welke editie je dat doet: de app probeert eerst
`powershell.exe` (Windows PowerShell 5.1) en valt terug op `pwsh.exe`
(PowerShell 7) wanneer de module daar niet op het zoekpad staat.

Het venster houdt één PowerShell-proces open dat de module één keer laadt. De
eerste actie na het starten duurt daardoor ruim een seconde, elke volgende enkele
tientallen milliseconden. Na een fout of time-out start dat proces bij de
volgende actie vers op, en het stopt mee wanneer de app stopt. De opdrachtregel
(`virtual_desktops.py`) start nog een proces per aanroep.

## Versienummer

Verhoog `APP_VERSION` in `virtual_desktops.py` voor elke nieuwe installer: het
laatste cijfer voor een herstelling (`1.2.1`), het middelste voor iets nieuws
(`1.4.0`). Het bouwscript stopt als het nummer al bij andere code hoort of niet
hoger is dan een vorige versie. Na een geslaagde build onthoudt het script het
nummer als git-tag, bv. `v1.2.0`. Die tag blijft lokaal tot je hem pusht. Een
proefbuild met wijzigingen die nog niet gecommit zijn, gebruikt geen nummer op.

## Welke build draait hier?

Het bouwscript stempelt de git-SHA in de `.exe`: die staat in het veld
ProductVersion (`1.2.0+ab12cd3`, met `-dirty` erbij als de werkboom afweek) en
de app logt ze bij het starten in `app.log`. Dezelfde versie staat bovenaan in
het menu van het systeemvakicoon. Zo is te zien welke commit in een installatie
zit.

## Ondertekenen

De setup en de `.exe` zijn niet ondertekend, dus SmartScreen waarschuwt bij de
eerste start. Met een codesigning-certificaat los je dat op: registreer in Inno
Setup eenmalig een sign tool onder de naam `signtool` (Tools > Configure Sign
Tools) en haal daarna `SignTool=` en `SignedUninstaller=` in
`packaging\VirtueleDesktops.iss` uit commentaar. De regels staan er al klaar,
inclusief een timestamp-server zodat handtekeningen geldig blijven na het
verlopen van het certificaat.

Bestanden: `packaging\build.cmd` (orkestratie), `packaging\make_icon.py`,
`packaging\VirtueleDesktops.spec` (PyInstaller), `packaging\VirtueleDesktops.iss`
(Inno Setup). `build/` en `dist/` staan in `.gitignore`.
