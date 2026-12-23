# Contributing

*[Nederlands](docs/nl/meewerken.md)*

Thank you for wanting to help. English and Dutch are both fine.

## Report a bug or suggest something

Open an issue and fill in the form. Check any part of `app.log` before you paste it:
it contains the titles of your windows. Report security problems privately, see
[SECURITY.md](SECURITY.md).

## Propose code

1. Create a fork and a branch.
2. Install and test, on Windows:

   ```text
   python -m venv .venv
   .venv\Scripts\python -m pip install -r requirements.txt
   .venv\Scripts\python -m pytest -q
   .venv\Scripts\python tools\controleer_prive.py
   ```

   The last command checks for personal data.

3. If you change a window that is shown in the README, make the screenshots again
   with `.venv\Scripts\python tools\maak_schermafbeeldingen.py`. They contain only
   made-up data.
4. Add a sentence to [CHANGELOG.md](CHANGELOG.md) if users will notice the change.
5. Open a pull request that does one thing, and explain why it is needed.

For a big change, please open an issue first, so you do not put work into something
that may not fit.

The app started out in Dutch, so most code comments and test names are still Dutch.
New ones may be in English. If you change a page that also exists in Dutch, you do
not have to translate it: just mention it in the pull request.

## Change or translate the texts

All interface texts are in `languages/en.json` and `languages/nl.json`: a fixed key
on the left, the text on the right. Only change the text on the right. The app fills
in the words between braces, such as `{name}`, so leave those in place.

To add a language, create another file with the same keys, for example
`languages/fr.json`, and add the Windows language code to `WINDOWS_LANGUAGES` in
`texts.py`. The tests report missing keys and forgotten `{name}` placeholders. Please
only translate into a language you speak well.

## Two fixed rules of the app

- A window never closes without a click from the user.
- Closing uses WM_CLOSE, just like clicking the X. A process is never killed.

## Personal data

Use made-up names, titles and paths in tests and examples. The check
`tools/controleer_prive.py` runs on every pull request.

## License

Your contribution is covered by the same license as the project, GPL-3.0. You keep
the copyright on your own code.

## What to expect

This is a spare-time project. There is no help desk, a reply may take a while, and
not every proposal is accepted. Everyone follows the
[code of conduct](CODE_OF_CONDUCT.md).
