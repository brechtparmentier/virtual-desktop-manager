# Build the installer

*[Nederlands](nl/installer-bouwen.md)*

For a standalone installation that does not need Python on the target computer:
PyInstaller bundles the app into a windowed `.exe` (no console, no restart) and Inno
Setup 6 turns that into a setup.

```text
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements-build.txt
packaging\build.cmd
```

`build.cmd` uses `.venv\Scripts\python.exe` if that folder exists, and otherwise the
`python` in your PATH. The build tools do not have to be in your system Python.

The result is `dist\installer\VirtueleDesktops-<version>-setup.exe`. `build.cmd`
takes four steps: read the version from `APP_VERSION` in `virtual_desktops.py`,
generate `assets\virtuele-desktops.ico` from the same icon the app draws in the
system tray, run PyInstaller, and call ISCC.

The setup installs per user in `%LOCALAPPDATA%\Programs`, so there is no UAC prompt.
During installation you can choose a desktop shortcut and starting with Windows.
Uninstalling leaves `config.json` in place. The setup itself is in Dutch for now.

The VirtualDesktop PowerShell module is **not** included; it is still required on
the target computer:

```text
Install-Module VirtualDesktop -Scope CurrentUser
```

It does not matter which edition you use for that: the app tries `powershell.exe`
(Windows PowerShell 5.1) first and falls back to `pwsh.exe` (PowerShell 7) if the
module is not on the search path there.

The window keeps one PowerShell process open that loads the module once. The first
action after starting therefore takes a little over a second, and every next one a
few dozen milliseconds. After an error or timeout that process starts fresh at the
next action, and it stops when the app stops. The command line
(`virtual_desktops.py`) still starts one process per call.

## Version number

Raise `APP_VERSION` in `virtual_desktops.py` for every new installer: the last digit
for a fix (`1.2.1`), the middle one for something new (`1.4.0`). The build script
stops if the number already belongs to other code or is not higher than an earlier
version. After a successful build the script remembers the number as a git tag, such
as `v1.2.0`. The tag stays local until you push it. A trial build with uncommitted
changes does not use up a number.

## Which build is running?

The build script stamps the git SHA into the `.exe`: it is in the ProductVersion
field (`1.2.0+ab12cd3`, with `-dirty` if the working tree had changes) and the app
writes it to `app.log` when it starts. The same version is at the top of the tray
icon's menu, so you can see which commit an installation contains.

## Signing

The setup and the `.exe` are not signed, so SmartScreen warns at the first start. A
code signing certificate solves that: in Inno Setup, register a sign tool named
`signtool` once (Tools > Configure Sign Tools) and then uncomment `SignTool=` and
`SignedUninstaller=` in `packaging\VirtueleDesktops.iss`. The lines are ready,
including a timestamp server so signatures stay valid after the certificate expires.

Files: `packaging\build.cmd` (orchestration), `packaging\make_icon.py`,
`packaging\VirtueleDesktops.spec` (PyInstaller), `packaging\VirtueleDesktops.iss`
(Inno Setup). `build/` and `dist/` are in `.gitignore`.
