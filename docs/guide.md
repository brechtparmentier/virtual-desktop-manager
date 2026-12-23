# Guide

*[Nederlands](nl/handleiding.md)*

Everything the app can do, part by part. For installation, see the
[README](../README.md#install).

## Starting

In the examples below, `python` stands for `.venv\Scripts\python`.

```text
python virtual_desktops.py --list
python virtual_desktops.py --ensure
python virtual_desktops.py --switch Projects
```

There are two ways to start the app window:

| Method | Console |
| --- | --- |
| `.venv\Scripts\pythonw virtual_desktops_gui.pyw` (or a shortcut) | none, not even a flash |
| `python virtual_desktops_gui.py` | none; the process restarts itself detached |

`virtual_desktops_gui.pyw` runs under `pythonw.exe`, so there is no console and no
restart. Use this one for a shortcut or to start the app with Windows.
`virtual_desktops_gui.py` detaches itself, so closing the terminal does not close
the app.

Only one copy of the app runs at a time. If you start it again, the window that is
already open comes to the front.

To see debug output in the console:

```text
python virtual_desktops_gui.py --console
```

### If the app does not start

Without a console you cannot see what went wrong. That is why every start without a
console writes its errors to a file:

```text
%APPDATA%\VirtualDesktopManager\app.log            everything from the log panel
%APPDATA%\VirtualDesktopManager\launch-error.log   crashes before the window appears
```

`app.log` receives every line shown in the window, with a timestamp, and is kept
after you quit. Look there first when something goes wrong. It contains the titles
of your windows, so remove personal parts before you share any of it, especially in
a public issue. `launch-error.log` only fills up when the app does not even get as
far as a window.

Every start adds a block with a timestamp, so two copies starting at the same time
do not cut off each other's output. Above 256 KB the file is discarded. If it only
contains start lines, there was no crash.

## Language

The app is available in English and Dutch and follows the language of Windows. If
Windows uses another language, the app is in English.

To choose the language yourself, right-click the icon next to the clock and open
**Language**. The app uses the new language the next time you start it.

## Workspace and system tray

**Set up workspace** only creates names that do not exist yet. The default names
are General, Projects, Reading and Mail; you can change them.

**To tray** hides the window. From the tray icon you can switch to a desktop or
quit the app.

## Bundling windows

In the **WINDOWS** card, click **Bundle…**. You see a preview of every open window
on all desktops, with those on the current desktop first. Click the windows that
belong together, enter a name and click **Bundle**. The app creates the desktop and
moves the windows there. You stay on the current desktop.

A minimized window has no preview; you see the program's icon instead. If the name
already exists, the windows move to that desktop.

## Gather all

In the **DESKTOPS** card, click **Gather all…** and choose a screen. Every window
from every desktop moves to the desktop you are on, on that screen. A maximized
window stays maximized. A minimized window stays minimized and opens on the chosen
screen.

Tick **Close empty desktops afterwards** to remove the desktops you no longer need;
the app asks for confirmation first. A desktop with a window that would not move
(for example a program running as administrator) stays open. Windows and programs
are never closed, and parked desktops stay in the **Parked…** list.

If something stayed behind, the label at the top shows **not everything moved**.
Click it for a short explanation: which window, why, and what you can do.

After gathering, **Clean up windows** opens: cards with a preview of every window.
Click the ones that can go and click **Close**. This sends the same request as
clicking the window's X. Each program decides what to do with it: most ask whether
to save, but not all of them. Save important work first. Logi Options+, KeePassXC,
Windows components, PowerShell and Claude are never listed.

## Parking a desktop and bringing it back

Open windows often serve as a reminder, but they use memory and processor time.
Parking closes the windows on a desktop without losing your place.

**Park.** Click **Park** next to a desktop. You type one sentence: what were you
working on, and what is the next step? You see the windows that will close, and
whether each one reopens automatically. Nothing closes until you click **Park and
close**.

- Everything is saved first, and only then closed.
- Closing uses WM_CLOSE, just like the X. A process is never killed. If an app asks
  whether to save, that question stays open and the log tells you which window is
  still there. Not every program asks, so save important work first.
- If a window has disappeared in the meantime, the app skips it.

**Bring back.** Click **Parked…**, choose a parked desktop and click **Bring
back**. The desktop is created or reused. Your sentence is shown at the top,
whatever can reopen does so, and the rest is listed for you to open yourself.

What reopens automatically:

| Program | How |
| --- | --- |
| VS Code, Cursor | folder or `.code-workspace` from their own `storage.json`, including SSH remotes |
| File Explorer | folder from the title bar (showing the full path in the title must be turned on) |
| Notepad++, Notepad3 | file from the title |
| Typora | file from the list of recent files, if the name is unique |
| Word, Excel, Notepad, … | file from the command line, if the title mentions it |
| Chrome, Edge, Firefox | not automatically: you open tabs yourself, their titles are in the list |
| Terminals | not automatically |

The files are in
`%APPDATA%\VirtualDesktopManager\geparkeerd\<desktop>-<date-time>.json`
(*geparkeerd* is Dutch for *parked*). No file is ever deleted: bringing a desktop
back only adds a date. Each file contains your sentence, the window titles, the
programs, and the file or folder to reopen. A program's command line is not saved,
because it can contain passwords.

**Memory per desktop.** Next to each desktop you see how much private memory is
used by the programs with a window on it, including their child processes. A program
with windows on more than one desktop (often Chrome or VS Code) is not counted for
any single desktop: it is shown below the list as "Shared". For File Explorer only
explorer.exe itself counts, not the apps you opened from the Start menu.

**Memory per window.** In the WINDOWS card and on the parking screen, each line
starts with the memory use, heaviest window first. If windows share one program
(five Chrome windows, for example), you see something like "6.2 GB for 5 windows":
that memory is only freed once all five are closed.

## The question "Can this be closed?"

When memory is more than 85% full, a small window at the bottom right asks whether
something you have not used for 2 hours can be closed. You see the program's normal
name, such as "Outlook". For each program you choose:

- **Close**: the same as clicking its X.
- **Keep open**: nothing happens.
- **Show app**: the window comes to the front, even if it is minimized or on
  another desktop. The question stays open, so you can still choose afterwards.
