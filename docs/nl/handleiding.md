# Handleiding

*[English](../guide.md)*

Alles wat de app kan, per onderdeel. Installeren staat in de [README](../../README.nl.md#installeren).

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

## Taal

De app bestaat in het Nederlands en het Engels en volgt de taal van Windows. Staat
Windows in een andere taal, dan is de app in het Engels.

Zelf kiezen kan ook: klik met rechts op het icoon naast de klok en open **Taal
(Language)**. De nieuwe taal geldt zodra je de app opnieuw start.

## Werkopstelling en systeemvak

**Werkopstelling zetten** maakt alleen namen aan die nog niet bestaan. Standaard: Allerlei, SharePoint, Classroom, Mail.

**Naar systeemvak** verbergt het venster; via het vak spring je naar een desktop of sluit je af.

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
