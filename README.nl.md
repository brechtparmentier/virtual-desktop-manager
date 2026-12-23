# Virtuele desktops

[![tests](https://github.com/brechtparmentier/virtual-desktop-manager/actions/workflows/tests.yml/badge.svg)](https://github.com/brechtparmentier/virtual-desktop-manager/actions/workflows/tests.yml)
[![licentie: GPL-3.0](https://img.shields.io/badge/licentie-GPL--3.0-1f7a63)](LICENSE)

Eén desktop per project, en een project kunnen wegleggen zonder de draad kwijt te
raken. Een kleine Windows-app bovenop de virtuele desktops van Windows zelf.

*[Read this in English](README.md)*

![Het hoofdvenster met vier desktops, het geheugen per desktop en de vensters van de huidige desktop](docs/images/nl/main-window.png)

## Wat je ermee doet

- **Parkeren.** Sluit een hele desktop en bewaar één zin over je volgende stap.
  Later haal je hem terug, met de bestanden die vanzelf kunnen heropenen.
- **Bundelen en verzamelen.** Zet losse vensters samen op een nieuwe desktop, of
  haal alles naar één scherm.
- **Geheugen zien.** Per desktop en per venster. Raakt het vol, dan vraagt de app
  wat er dicht mag.
- **Tijd per project.** De app onthoudt op welke desktop je werkte. Je ziet
  achteraf waar je dag naartoe ging.

| Een desktop parkeren | Als het geheugen vol raakt |
| --- | --- |
| ![Het parkeerscherm: een zin over de volgende stap en de vensters die dichtgaan](docs/images/nl/park.png) | ![De vraag welke desktop of app dicht mag](docs/images/nl/memory-question.png) |

Er gaat nooit een venster dicht zonder jouw klik, en een programma wordt nooit
hard gestopt. De beelden tonen verzonnen gegevens.

De app bestaat in het **Nederlands en het Engels**. Ze volgt de taal van Windows, en
je kan [de taal zelf kiezen](docs/nl/handleiding.md#taal).

## Goed om te weten voor je start

De app houdt gegevens over je werk bij, **alleen op je eigen computer**. Zodra je
ze start, schrijft ze elke minuut op welke desktop en in welk programma je werkt,
met de titel van het venster. Dat staat altijd aan zolang de app draait. Ze
verstuurt niets. Lees [Privacy](docs/nl/privacy.md) voor wat er precies bewaard wordt
en hoe je het wist.

## Installeren

### Wat je nodig hebt

| Wat | Waarom |
| --- | --- |
| **Windows 11** | Hierop is de app getest. Op Windows 10 (versie 2004 of nieuwer) werkt ze mogelijk ook, maar dat is niet getest. Op een Mac of Linux werkt ze niet. |
| **[Python 3.14](https://www.python.org/downloads/)** | De app is in Python geschreven, en Windows heeft dat niet standaard. Alle tests draaien op 3.14; oudere versies zijn niet getest. |
| **De module VirtualDesktop** | Hiermee stuurt de app de desktops van Windows aan. Je installeert ze in stap 4. Na een grote Windows-update kan er een nieuwe versie van de module nodig zijn. |

Je hebt geen beheerdersrechten nodig voor de app en de module.

**Er is nog geen kant-en-klare installer.** Daarom zet je de app nu zelf klaar met
de stappen hieronder. Een installer om te downloaden is gepland; dan heb je geen
Python meer nodig. Je kan er ook [zelf een bouwen](docs/nl/installer-bouwen.md).

### Stap voor stap

1. Klik bovenaan deze pagina op **Code** en dan op **Download ZIP**.
2. Klik in de Verkenner met rechts op het ZIP-bestand en kies **Alles
   uitpakken**.
3. Open de uitgepakte map, tot je `README.nl.md` en `requirements.txt` ziet staan.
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

Start de app niet op? Zie
[Als de GUI niet opstart](docs/nl/handleiding.md#als-de-gui-niet-opstart).

## Meer lezen

| Pagina | Waarover |
| --- | --- |
| [Handleiding](docs/nl/handleiding.md) | elk onderdeel van de app |
| [Tijdregistratie](docs/nl/tijdregistratie.md) | hoe er gemeten wordt en hoe je een rapport maakt |
| [Privacy](docs/nl/privacy.md) | wat er op je computer bewaard wordt, en wissen |
| [Installer bouwen](docs/nl/installer-bouwen.md) | zelf een `.exe` en setup maken |
| [Wijzigingen](docs/nl/wijzigingen.md) | wat er per versie veranderde |

## Meewerken

Een fout gevonden of een idee? Open een
[issue](https://github.com/brechtparmentier/virtual-desktop-manager/issues/new/choose).
Wil je code voorstellen, lees dan eerst [Meewerken](docs/nl/meewerken.md). Een
veiligheidsprobleem meld je privé, zie [SECURITY.md](SECURITY.md).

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
