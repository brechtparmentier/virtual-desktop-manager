# Meewerken

Fijn dat je wil helpen. Nederlands en Engels zijn allebei goed.
*Issues and pull requests in English are welcome too.*

## Een fout melden of iets voorstellen

Open een issue en vul het formulier in. Kijk een stuk uit `app.log` eerst na voor
je het plakt: er staan titels van je vensters in. Een veiligheidsprobleem meld je
privé, zie [SECURITY.md](SECURITY.md).

## Code voorstellen

1. Maak een fork en een branch.
2. Installeer en test, op Windows:

   ```text
   python -m venv .venv
   .venv\Scripts\python -m pip install -r requirements.txt
   .venv\Scripts\python -m pytest -q
   .venv\Scripts\python tools\controleer_prive.py
   ```

3. Verandert er iets aan een venster dat in de README staat, maak de beelden dan
   opnieuw met `.venv\Scripts\python tools\maak_schermafbeeldingen.py`. Ze
   bevatten alleen verzonnen gegevens.
4. Zet een zin bij in [CHANGELOG.md](CHANGELOG.md) als een gebruiker het merkt.
5. Open een pull request die één ding doet. Leg uit waarom het nodig is.

Is het een grote wijziging, open dan eerst een issue. Dan steek je er geen werk
in dat misschien niet past.

## Teksten aanpassen of vertalen

Alle schermteksten staan in `languages/nl.json`: links een vaste sleutel, rechts de
tekst. Pas alleen de tekst rechts aan. Woorden tussen accolades, zoals `{name}`,
vult de app zelf in en moeten blijven staan.

De app kent nu alleen Nederlands, en er is nog geen taalkeuze. Wil je een taal
toevoegen, open dan eerst een issue. Een vertaling is een tweede bestand met
dezelfde sleutels, bijvoorbeeld `languages/en.json`. De tests melden wat ontbreekt.

*All interface texts live in `languages/nl.json`. The app is Dutch only for now and
has no language setting yet. Want to add a language? Please open an issue first.*

## Twee vaste regels van de app

- Er gaat nooit een venster dicht zonder klik van de gebruiker.
- Sluiten gebeurt met WM_CLOSE, zoals het kruisje. Een proces wordt nooit
  hard gestopt.

## Persoonlijke gegevens

Gebruik verzonnen namen, titels en paden in tests en voorbeelden. De controle
`tools/controleer_prive.py` draait bij elke pull request.

## Licentie

Je bijdrage valt onder dezelfde licentie als het project, GPL-3.0. Je houdt
het auteursrecht op je eigen code.

## Wat je mag verwachten

Dit is een project voor in de vrije tijd. Er is geen helpdesk, een antwoord kan
even duren en niet elk voorstel wordt opgenomen.
Iedereen houdt zich aan de [gedragscode](CODE_OF_CONDUCT.md).
