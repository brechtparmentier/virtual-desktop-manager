# Meewerken

Fijn dat je wil helpen. Nederlands en Engels zijn allebei goed.
*Issues and pull requests in English are welcome too.*

## Een fout melden of iets voorstellen

Open een issue. Vermeld bij een fout je Windows-versie, wat je deed en wat er
gebeurde. Kijk een stuk uit `app.log` eerst na voor je het plakt: er staan
titels van je vensters in.

## Code voorstellen

1. Maak een fork en een branch.
2. Installeer en test, op Windows:

   ```text
   python -m venv .venv
   .venv\Scripts\python -m pip install -r requirements.txt
   .venv\Scripts\python -m pytest -q
   .venv\Scripts\python tools\controleer_prive.py
   ```

3. Open een pull request die één ding doet. Leg uit waarom het nodig is.

Is het een grote wijziging, open dan eerst een issue. Dan steek je er geen werk
in dat misschien niet past.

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
