# Virtuele desktops (Virtual desktops)

*[Lees dit in het Nederlands](README.md)*

One desktop per project, and a way to put a project aside without losing your
place. A small Windows app on top of Windows' own virtual desktops.

**The interface and the detailed documentation are in Dutch.** This page covers
the essentials. Issues and pull requests in English are welcome.

![The main window with four desktops, memory use per desktop and the windows on the current desktop](docs/beelden/hoofdvenster.png)

## What it does

- **Park** (*Parkeren*). Close a whole desktop and save one sentence about your
  next step. Bring it back later, along with the files that can reopen on their
  own.
- **Bundle and gather** (*Bundelen*, *Verzamelen*). Put loose windows together on
  a new desktop, or bring everything to one screen.
- **See memory use** per desktop and per window. When memory runs low, the app
  asks what may be closed.
- **Time per project.** The app records which desktop you worked on, so you can
  see where your day went.

| Parking a desktop | When memory runs low |
| --- | --- |
| ![The parking screen: a sentence about the next step and the windows that will close](docs/beelden/parkeren.png) | ![The question which desktop or app may be closed](docs/beelden/mag-dit-dicht.png) |

No window ever closes without your click, and no program is ever killed. The
screenshots show made-up data.

## Before you start

The app keeps data about your work, **on your own computer only**. As soon as it
runs, it writes down every minute which desktop and program you are using,
including the window title. This is always on while the app runs. Nothing is sent
anywhere. The data is plain text in `%APPDATA%\VirtualDesktopManager`; quit the
app and delete that folder to erase everything, including your parked desktops.

## Install

### What you need

| What | Why |
| --- | --- |
| **Windows 11** | This is what the app is tested on. Windows 10 (version 2004 or later) may work, but is untested. It does not run on macOS or Linux. |
| **[Python 3.14](https://www.python.org/downloads/)** | The app is written in Python, which Windows does not include. All tests run on 3.14; older versions are untested. |
| **The VirtualDesktop module** | The app uses it to control Windows' desktops. You install it in step 3. A major Windows update may require a newer version of the module. |

The app and the module do not need administrator rights.

**There is no ready-made installer yet**, so for now you set the app up yourself
with the steps below. A downloadable installer is planned; you will not need Python
then.

### Step by step

1. Click **Code**, then **Download ZIP**, and extract the file.
2. Open the extracted folder, right-click an empty spot and choose **Open in
   Terminal**.
3. Run these lines one by one:

   ```text
   python -m venv .venv
   .venv\Scripts\python -m pip install -r requirements.txt
   Install-Module VirtualDesktop -Scope CurrentUser
   ```

4. Check that it works. You should see a list of your desktops:

   ```text
   .venv\Scripts\python virtual_desktops.py --list
   ```

5. Start the app:

   ```text
   .venv\Scripts\pythonw virtual_desktops_gui.pyw
   ```

## Contributing

Open an
[issue](https://github.com/brechtparmentier/virtual-desktop-manager/issues/new/choose)
for a bug or an idea. For code, install as above, run
`.venv\Scripts\python -m pytest -q` and
`.venv\Scripts\python tools\controleer_prive.py` (a check for personal data), and
open a pull request that does one thing. Report security problems privately, see
[SECURITY.md](SECURITY.md).

## License

Copyright (C) 2026 Brecht Parmentier. Licensed under
[GPL-3.0-only](LICENSE), without any warranty. The app uses
[PySide6 / Qt for Python](https://doc.qt.io/qtforpython-6/) (LGPL-3.0) and
[PSVirtualDesktop](https://github.com/MScholtes/PSVirtualDesktop) by Markus
Scholtes (MIT); neither is included here.
