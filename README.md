# Virtual desktops

[![tests](https://github.com/brechtparmentier/virtual-desktop-manager/actions/workflows/tests.yml/badge.svg)](https://github.com/brechtparmentier/virtual-desktop-manager/actions/workflows/tests.yml)
[![license: GPL-3.0](https://img.shields.io/badge/license-GPL--3.0-1f7a63)](LICENSE)

Park a project, pick it up later. A small Windows app on top of Windows' own
virtual desktops: one desktop per project, and a way to put a project aside
without losing your place.

*[Lees dit in het Nederlands](README.nl.md)*

![The main window with four desktops, memory use per desktop and the windows on the current desktop](docs/images/en/main-window.png)

## What you can do with it

- **Park.** Close a whole desktop and save one sentence about your next step.
  Bring it back later, along with the files that can reopen on their own.
- **Bundle and gather.** Put loose windows together on a new desktop, or bring
  everything to one screen.
- **See memory use.** Per desktop and per window. When memory runs low, the app
  asks what can be closed.
- **Time per project.** The app records which desktop you worked on, so you can
  see where your day went.

| Parking a desktop | When memory runs low |
| --- | --- |
| ![The parking screen: a sentence about the next step and the windows that will close](docs/images/en/park.png) | ![The question which desktop or app can be closed](docs/images/en/memory-question.png) |

No window ever closes without your click, and no program is ever killed. The
screenshots show made-up data.

The app is available in **English and Dutch**. It follows the language of Windows,
and you can [choose the language yourself](docs/guide.md#language).

## Good to know before you start

The app keeps data about your work, **on your own computer only**. As soon as it
runs, it writes down every minute which desktop and program you are using,
including the window title. This is always on while the app runs. Nothing is sent
anywhere. See [Privacy](docs/privacy.md) for what is stored and how to erase it.

## Install

### What you need

| What | Why |
| --- | --- |
| **Windows 11** | This is what the app is tested on. Windows 10 (version 2004 or later) may work, but is untested. It does not run on macOS or Linux. |
| **[Python 3.14](https://www.python.org/downloads/)** | The app is written in Python, which Windows does not include. All tests run on 3.14; older versions are untested. |
| **The VirtualDesktop module** | The app uses it to control Windows' desktops. You install it in step 4. A major Windows update may require a newer version of the module. |

The app and the module do not need administrator rights.

**There is no ready-made installer yet**, so for now you set the app up yourself
with the steps below. A downloadable installer is planned; you will not need Python
then. You can also [build one yourself](docs/build-installer.md).

### Step by step

1. At the top of this page, click **Code**, then **Download ZIP**.
2. In File Explorer, right-click the ZIP file and choose **Extract All**.
3. Open the extracted folder until you see `README.md` and `requirements.txt`.
   Right-click an empty spot and choose **Open in Terminal**. A PowerShell window
   opens in that folder.
4. Paste these lines one by one. If PowerShell asks for confirmation, answer yes.

   ```text
   python -m venv .venv
   .venv\Scripts\python -m pip install -r requirements.txt
   Install-Module VirtualDesktop -Scope CurrentUser
   ```

5. Check that it works. You should see a list of your desktops:

   ```text
   .venv\Scripts\python virtual_desktops.py --list
   ```

6. Start the app:

   ```text
   .venv\Scripts\pythonw virtual_desktops_gui.pyw
   ```

If you create a shortcut, point it to `.venv\Scripts\pythonw.exe` followed by
`virtual_desktops_gui.pyw`, and start it in the extracted folder. Double-clicking
the `.pyw` file uses the Python that Windows knows, which does not have the
installed packages.

Does the app not start? See
[If the app does not start](docs/guide.md#if-the-app-does-not-start).

## Read more

| Page | About |
| --- | --- |
| [Guide](docs/guide.md) | every part of the app |
| [Time tracking](docs/time-tracking.md) | how time is recorded and how to make a report |
| [Privacy](docs/privacy.md) | what is stored on your computer, and how to erase it |
| [Build the installer](docs/build-installer.md) | make your own `.exe` and setup |
| [Changelog](CHANGELOG.md) | what changed in each version |

## Contributing

Found a bug or have an idea? Open an
[issue](https://github.com/brechtparmentier/virtual-desktop-manager/issues/new/choose),
in English or Dutch. Before you propose code, please read
[CONTRIBUTING.md](CONTRIBUTING.md). Report security problems privately, see
[SECURITY.md](SECURITY.md).

## License

Copyright (C) 2026 Brecht Parmentier

This program is free software under the GNU General Public License, version 3
(GPL-3.0-only). You may use, change and share it. If you share a modified version,
you must provide its source code under the same license. There is no warranty of
any kind. The full text is in [LICENSE](LICENSE).

The app uses components with their own licenses, which are not included here:

- [PySide6 / Qt for Python](https://doc.qt.io/qtforpython-6/): LGPL-3.0
- [PSVirtualDesktop](https://github.com/MScholtes/PSVirtualDesktop) by Markus
  Scholtes: MIT

If you share an installer you built yourself, it does contain Qt. In that case,
include the license texts and a reference to the Qt source code.
