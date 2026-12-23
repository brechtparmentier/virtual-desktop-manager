# Privacy

*[Nederlands](nl/privacy.md)*

The app sends nothing. Everything is stored as readable text on your own computer,
in `%APPDATA%\VirtualDesktopManager`. On a computer from your work or school, your
administrator may sync or back up that folder.

Some file names are Dutch, because the app started out in Dutch.

| File | What it contains | How long |
| --- | --- | --- |
| `activity\<date>.jsonl` | every minute: desktop, program, window title (shortened), how long the computer was idle, memory pressure | kept |
| `activity\opruim-<date>.jsonl` | the "Can this be closed?" questions and your answers | kept |
| `geparkeerd\*.json` | parked desktops: your sentence, window titles, programs, and the file or folder to reopen | kept |
| `app.log` | messages from the log panel, with window titles | starts over above 512 KB |
| `launch-error.log` | errors while starting | starts over above 256 KB |
| `config.json` | your desktop names, the position of the switcher and the language you chose | kept |

A program's command line is not saved, because it can contain passwords. The app
itself never deletes recorded activity or parked desktops.

**Erasing.** Quit the app from the system tray. Paste
`%APPDATA%\VirtualDesktopManager` into the address bar of File Explorer and delete
what you do not want to keep. You can delete the whole folder: the app creates it
again. You then also lose your parked desktops.

**Sharing.** Always check a log file first, and replace names and titles.
