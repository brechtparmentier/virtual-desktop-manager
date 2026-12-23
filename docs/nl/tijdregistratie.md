# Tijdregistratie

*[English](../time-tracking.md)*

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

## Rapporteren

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

## De stiltedrempel bijstellen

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

## Wat er bewust níet meegeteld wordt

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
