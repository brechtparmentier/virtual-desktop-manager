# Privacy

*[English](../privacy.md)*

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
| `config.json` | je desktopnamen, de plaats van de balk en de taal die je koos | blijft staan |

Een opdrachtregel van een programma wordt niet bewaard, want daar kunnen
wachtwoorden in staan. De app wist zelf geen metingen of geparkeerde desktops.

**Wissen.** Sluit de app via het systeemvak. Plak
`%APPDATA%\VirtualDesktopManager` in de adresbalk van de Verkenner en verwijder
wat je niet wil bewaren. De hele map wissen mag: de app maakt ze opnieuw aan. Je
bent dan ook je geparkeerde desktops kwijt.

**Delen.** Kijk een logbestand altijd eerst na, en vervang namen en titels.
