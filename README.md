# Virtuele desktops

Licht Windows-venster om virtuele desktops te beheren via de PowerShell-module VirtualDesktop. Met een log, een systeemvakicoon en een lichte weergave.

*In English: a small Windows app (Python, PySide6) to manage virtual desktops. It
gathers and bundles windows, parks a desktop with a note and brings it back
later, shows memory use per desktop and tracks time per desktop. The interface
and the documentation are in Dutch; issues and pull requests in English are
welcome.*

## Goed om te weten voor je start

De app houdt gegevens over je werk bij, alleen op je eigen computer. Zodra je ze
start, schrijft ze elke minuut op welke desktop en in welk programma je werkt,
met de titel van het venster. Dat staat altijd aan zolang de app draait. Lees
[Privacy](#privacy) voor wat er precies bewaard wordt en hoe je het wist.

## Installeren

Je hebt Windows en [Python 3.14](https://www.python.org/downloads/) nodig.

1. Klik bovenaan deze pagina op **Code** en dan op **Download ZIP**.
2. Klik in de Verkenner met rechts op het ZIP-bestand en kies **Alles
   uitpakken**.
3. Open de uitgepakte map, tot je `README.md` en `requirements.txt` ziet staan.
   Klik met rechts op een lege plek en kies **Openen in Terminal**. Je krijgt een
   PowerShell-venster in die map.
4. Plak deze regels één voor één. Vraagt PowerShell om bevestiging, antwoord dan
   ja.

   ```text
   python -m venv .venv
   .venv\Scripts\python -m pip install -r requirements.txt
   Install-Module VirtualDesktop -Scope CurrentUser
   ```

5. Kijk of het werkt. Je hoort de lijst van je desktops te zien:

   ```text
   .venv\Scripts\python virtual_desktops.py --list
   ```

6. Start de app:

   ```text
   .venv\Scripts\pythonw virtual_desktops_gui.pyw
   ```

Maak je een snelkoppeling, laat ze dan verwijzen naar
`.venv\Scripts\pythonw.exe` met `virtual_desktops_gui.pyw` erachter, met de
uitgepakte map als beginmap. Dubbelklikken op het `.pyw`-bestand gebruikt de
Python van Windows zelf, en die kent de geïnstalleerde onderdelen niet.

## Starten

In de voorbeelden hieronder staat `python` voor `.venv\Scripts\python`.

```text
python virtual_desktops.py --list
python virtual_desktops.py --ensure
python virtual_desktops.py --switch SharePoint
```

Voor de GUI zijn er twee manieren:

| Manier | Console |
| --- | --- |
| `.venv\Scripts\pythonw virtual_desktops_gui.pyw` (of een snelkoppeling) | geen, ook geen flits |
| `python virtual_desktops_gui.py` | geen; het proces herstart zichzelf losgekoppeld |

`virtual_desktops_gui.pyw` draait onder `pythonw.exe`, dus er is geen console
en geen herstart nodig. Dat is de nette route voor een snelkoppeling of
autostart. `virtual_desktops_gui.py` blijft werken en koppelt zichzelf alsnog
los, zodat het sluiten van de terminal de GUI niet meeneemt.

De app draait maar één keer tegelijk. Start je ze nog eens, dan komt het venster
naar voren dat al open was.

Voor debug-output in de console:

```text
python virtual_desktops_gui.py --console
```

### Als de GUI niet opstart

Zonder console is er niets te zien wanneer het misloopt. Daarom schrijft elke
vensterloze start zijn foutuitvoer weg:

```text
%APPDATA%\VirtualDesktopManager\app.log            alles uit het logvenster
%APPDATA%\VirtualDesktopManager\launch-error.log   crash voordat het venster er is
```

`app.log` krijgt elke regel die in het venster verschijnt, met tijdstempel, en
overleeft het afsluiten. Dat is het bestand om na te kijken als er iets
misgaat. Er staan titels van je vensters in: haal persoonlijke stukken eruit voor
je er iets van deelt, zeker in een openbaar issue. `launch-error.log` vult zich alleen als de app niet eens tot een
venster komt.

Elke start voegt onderaan een blok toe met een tijdstempel, zodat twee
gelijktijdige instanties elkaars uitvoer niet afkappen. Boven 256 KB wordt het
bestand weggegooid. Staan er enkel start-regels in, dan is er geen crash
geweest.

## Vensters bundelen

Klik in de kaart **VENSTERS** op **Bundelen…**. Je ziet een preview van elk open
venster, op alle desktops; die van de huidige desktop staan vooraan. Klik de
vensters aan die samen horen, geef een naam en klik **Bundelen**. De app maakt de
desktop aan en zet de vensters erop. Je blijft zelf op de huidige desktop.

Een geminimaliseerd venster heeft geen beeld; daar staat het programma-icoon.
Bestaat de naam al, dan gaan de vensters naar die desktop.

## Alles verzamelen

Klik in de kaart **DESKTOPS** op **Alles verzamelen…** en kies een scherm. Elk
venster van elke desktop komt naar de desktop waar je nu staat, op dat scherm.
Een gemaximaliseerd venster blijft gemaximaliseerd, een geminimaliseerd venster
blijft geminimaliseerd en gaat open op het gekozen scherm.

Vink **Lege desktops daarna sluiten** aan om de overbodige desktops weg te
doen; de app vraagt eerst nog bevestiging. Een desktop waar nog een venster
staat dat niet mee wilde (bv. een programma dat als beheerder draait), blijft
open. Er gaat nooit een venster of programma dicht, en geparkeerde desktops
blijven in de lijst **Geparkeerd…**.

Bleef er iets staan, dan toont het label bovenaan **niet alles verplaatst**.
Klik erop voor een korte uitleg: welk venster, waarom, en wat je kan doen.

Na het verzamelen opent **Vensters opruimen**: kaartjes met een preview van
elk venster. Klik aan wat dicht mag en klik **Sluiten**. Dat stuurt hetzelfde
sluitverzoek als het kruisje. Elk programma beslist zelf wat het daarmee doet:
de meeste vragen of je wilt opslaan, maar niet allemaal. Bewaar belangrijk werk
dus eerst zelf. Logi Options+, KeePassXC, Windows-onderdelen, PowerShell en
Claude staan er nooit tussen.

## Desktop parkeren en terughalen

Open vensters zijn vaak een geheugensteun, maar ze kosten RAM en CPU. Parkeren
sluit de vensters van een desktop zonder dat je de draad kwijtraakt.

**Parkeren.** Klik **Parkeren** naast een desktop. Je typt één zin: waar was je
mee bezig, wat is de volgende stap? Je ziet de lijst van vensters die dichtgaan,
met per venster of het vanzelf terugkomt. Pas na **Parkeren en sluiten** gaat er
iets dicht.

- Eerst wordt alles bewaard, dan pas gesloten.
- Sluiten gebeurt met WM_CLOSE, net als het kruisje. Een proces wordt nooit
  gedood. Vraagt een app om op te slaan, dan blijft die vraag staan en meldt het
  log welk venster openbleef. Niet elk programma vraagt dat: bewaar belangrijk
  werk eerst zelf.
- Is een venster intussen verdwenen, dan slaat de app het over.

**Terughalen.** Klik **Geparkeerd…**, kies een parkeerbeurt en klik
**Terughalen**. De desktop wordt gemaakt of hergebruikt. Je zin staat groot
bovenaan, wat kan gaat vanzelf open, en de rest staat in een lijst om zelf te
openen.

Wat vanzelf terugkomt:

| Programma | Hoe |
| --- | --- |
| VS Code, Cursor | map of `.code-workspace` uit hun eigen `storage.json`, ook SSH-remote |
| Verkenner | map uit de titelbalk (volledig pad in de titel moet aan staan) |
| Notepad++, Notepad3 | bestand uit de titel |
| Typora | bestand uit de lijst van recente bestanden, als de naam uniek is |
| Word, Excel, Kladblok, … | bestand uit de opdrachtregel, als de titel het noemt |
| Chrome, Edge, Firefox | niet: tabbladen open je zelf, de titels staan in de lijst |
| Terminals | niet |

De bestanden staan in `%APPDATA%\VirtualDesktopManager\geparkeerd\<desktop>-<datum-tijd>.json`.
Er wordt geen bestand gewist: terughalen zet er alleen een datum bij. In het
bestand staan je zin, de venstertitels, de programma's en het bestand of de map
om te heropenen. De opdrachtregel van een programma wordt niet bewaard, want
daar kunnen wachtwoorden in staan.

**Geheugen per desktop.** Naast elke desktop staat hoeveel privégeheugen de
programma's met een venster op die desktop samen gebruiken, met hun
kindprocessen erbij. Een programma met vensters op meer dan één desktop (vaak
Chrome of VS Code) telt bij geen enkele desktop mee: het staat onder de lijst als
"Gedeeld". Bij de Verkenner telt alleen explorer.exe zelf, niet de apps die je
via het Startmenu opende.

**Geheugen per venster.** In de kaart VENSTERS en in het parkeerscherm staat het
geheugen vooraan elke regel, het zwaarste venster bovenaan. Delen vensters één
programma (vijf Chrome-vensters), dan staat er bv. "6,2 GB voor 5 vensters": dat
geheugen komt pas vrij als ze alle vijf dicht zijn.

## De vraag "Mag dit dicht?"

Is het geheugen voor meer dan 85 % vol, dan vraagt een klein venster rechtsonder
of iets dicht mag dat je al 2 uur niet gebruikte. Je ziet de gewone naam van het
programma, bv. "Outlook". Per programma kies je:

- **Sluiten**: hetzelfde als het kruisje.
- **Laat staan**: er gebeurt niets.
- **Toon app**: het venster komt naar voren, ook als het geminimaliseerd is of op
  een andere desktop staat. De vraag blijft open, zodat je daarna nog kan kiezen.

## Tijdregistratie

Je desktops zijn je projectenlijst, dus meten waar je zit is meten waar je tijd
naartoe gaat. Zolang de GUI draait (ook vanuit het systeemvak) schrijft ze elke
minuut één regel weg:

```text
%APPDATA%\VirtualDesktopManager\activity\2026-09-06.jsonl
```

Een bestand per dag, alleen aangevuld, nooit opgeschoond. Dit zijn gewerkte
uren; de rotatie van `app.log` — die het bestand boven de limiet weggooit —
geldt hier nadrukkelijk niet.

De meting kost vrijwel niets: de actieve desktop staat in het register en de
laatste toetsaanslag in een tellertje van user32. Geen PowerShell, geen COM.

### Rapporteren

```text
python activity_report.py                      vandaag
python activity_report.py --days 7             de laatste week
python activity_report.py --since 2026-09-01 --until 2026-09-05
python activity_report.py --json               machineleesbaar
python activity_report.py --apps               tijd per app en per venster
```

```text
Uren per project (stiltedrempel 5 min):
  Boekhouding              3u 48m
  Administratie en mail    2u 30m
  totaal                   6u 18m

Niet gemeten:
  15:44 - 20:00    4u 16m  slaapstand
```

### De stiltedrempel bijstellen

De drempel waarboven stilte geen werk meer is, zit in de *rapportage* en niet in
de meting. Elke regel bewaart hoe lang het op dat moment stil was, dus je kan
achteraf elke drempel over dezelfde dag loslaten. Bijstellen kost dus geen week
opnieuw meten:

```text
python activity_report.py --sweep
```

```text
                            2m     5m    10m    15m
  Boekhouding            3u 45m  3u 48m  3u 53m  3u 58m
  Administratie en mail  2u 30m  2u 30m  2u 30m  2u 30m
  totaal                 6u 15m  6u 18m  6u 23m  6u 28m
```

Welke kolom komt overeen met hoe je dag echt was? Die waarde geef je daarna mee
met `--idle 600`. Alleen projecten met echte pauzes bewegen mee; blokken zonder
onderbreking staan in elke kolom gelijk.

### Wat er bewust níet meegeteld wordt

- **Slaapstand.** Elke meting bewaart naast de wandklok ook een teller die
  tijdens slaap stilstaat. Loopt de eerste door terwijl de tweede stilstaat, dan
  sliep de machine en telt het gat niet mee. Alleen naar desktopwissels kijken
  zou een dichtgeklapte laptop als twaalf gewerkte uren boeken.
- **Een uitgevallen tracker.** Elk proces krijgt een eigen run-nummer, dus een
  herstart is te onderscheiden van een slaapstand. Beide tellen niet mee, maar
  alleen het tweede is iets om op te lossen — het rapport benoemt het verschil.
- **Het vergrendelscherm.** Daar komt geen invoer binnen, dus de stilte loopt
  vanzelf op. Aparte sessiemeldingen zijn niet nodig.

Er wordt op de GUID van een desktop gesleuteld, niet op naam of nummer. Een
desktop hernoemen herschrijft je historiek dus niet met terugwerkende kracht, en
er eentje verwijderen doet de rest niet opschuiven.

## Installer bouwen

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

### Versienummer

Verhoog `APP_VERSION` in `virtual_desktops.py` voor elke nieuwe installer: het
laatste cijfer voor een herstelling (`1.2.1`), het middelste voor iets nieuws
(`1.3.0`). Het bouwscript stopt als het nummer al bij andere code hoort of niet
hoger is dan een vorige versie. Na een geslaagde build onthoudt het script het
nummer als git-tag, bv. `v1.2.0`. Die tag blijft lokaal tot je hem pusht. Een
proefbuild met wijzigingen die nog niet gecommit zijn, gebruikt geen nummer op.

### Welke build draait hier?

Het bouwscript stempelt de git-SHA in de `.exe`: die staat in het veld
ProductVersion (`1.2.0+ab12cd3`, met `-dirty` erbij als de werkboom afweek) en
de app logt ze bij het starten in `app.log`. Dezelfde versie staat bovenaan in
het menu van het systeemvakicoon. Zo is te zien welke commit in een installatie
zit.

### Ondertekenen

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

**Werkopstelling zetten** maakt alleen namen aan die nog niet bestaan. Standaard: Allerlei, SharePoint, Classroom, Mail. **Naar systeemvak** verbergt het venster; via het vak spring je naar een desktop of sluit je af.

## Privacy

De app verstuurt niets. Alles staat als leesbare tekst op je eigen computer, in
`%APPDATA%\VirtualDesktopManager`. Op een computer van je werk of school kan die map
wel mee gesynchroniseerd of bewaard worden door je beheerder.

| Bestand | Wat erin staat | Hoe lang |
| --- | --- | --- |
| `activity\<datum>.jsonl` | elke minuut: desktop, programma, venstertitel (ingekort), hoe lang het stil was, geheugendruk | blijft staan |
| `activity\opruim-<datum>.jsonl` | de vragen "mag dit dicht?" en je antwoorden | blijft staan |
| `geparkeerd\*.json` | je zin, venstertitels, programma's, en het bestand of de map om te heropenen | blijft staan |
| `app.log` | meldingen uit het logvenster, met venstertitels | begint opnieuw boven 512 KB |
| `launch-error.log` | fouten bij het starten | begint opnieuw boven 256 KB |
| `config.json` | je desktopnamen en de plaats van de balk | blijft staan |

Een opdrachtregel van een programma wordt niet bewaard, want daar kunnen
wachtwoorden in staan. De app wist zelf geen metingen of geparkeerde desktops.

**Wissen.** Sluit de app via het systeemvak. Plak
`%APPDATA%\VirtualDesktopManager` in de adresbalk van de Verkenner en verwijder
wat je niet wil bewaren. De hele map wissen mag: de app maakt ze opnieuw aan. Je
bent dan ook je geparkeerde desktops kwijt.

**Delen.** Kijk een logbestand altijd eerst na, en vervang namen en titels.

## Meewerken

Zie [CONTRIBUTING.md](CONTRIBUTING.md).

## Licentie

Copyright (C) 2026 Brecht Parmentier

Dit programma is vrije software onder de GNU General Public License, versie 3
(GPL-3.0-only). Je mag het gebruiken, aanpassen en verspreiden. Verspreid je een
aangepaste versie, dan geef je de broncode mee onder dezelfde licentie. Er is
geen enkele garantie. De volledige tekst staat in [LICENSE](LICENSE).

De app gebruikt onderdelen met een eigen licentie, die hier niet meegeleverd
worden:

- [PySide6 / Qt for Python](https://doc.qt.io/qtforpython-6/): LGPL-3.0
- [PSVirtualDesktop](https://github.com/MScholtes/PSVirtualDesktop) van Markus
  Scholtes: MIT

Verspreid je zelf een installer, dan zit Qt daar wel in. Voeg dan ook de
licentieteksten en de verwijzing naar de broncode van Qt toe.
