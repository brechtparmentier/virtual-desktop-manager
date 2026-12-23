# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller-spec: windowed build, zonder console."""

import os
import sys

ROOT = os.path.abspath(os.path.join(SPECPATH, os.pardir))
# Achteraan: ROOT bevat een map "packaging", ook de naam van een PyPI-pakket.
sys.path.append(ROOT)

from PyInstaller.utils.win32.versioninfo import (
    FixedFileInfo,
    StringFileInfo,
    StringStruct,
    StringTable,
    VarFileInfo,
    VarStruct,
    VSVersionInfo,
)

from build_stamp import git_sha
from virtual_desktops import APP_VERSION, version_tuple

GIT_SHA = git_sha(ROOT)
PRODUCT_VERSION = f"{APP_VERSION}+{GIT_SHA}" if GIT_SHA else APP_VERSION

# De app leest dit terug via virtual_desktops.build_sha(); zo staat in het log
# welke commit draait. Het bestand is gegenereerd en dus niet in versiebeheer.
with open(os.path.join(ROOT, "build_info.py"), "w", encoding="utf-8") as _stamp:
    _stamp.write('"""Gegenereerd door packaging/VirtueleDesktops.spec."""\n')
    _stamp.write(f'GIT_SHA = "{GIT_SHA}"\n')

COMPANY = "Brecht Parmentier"
PRODUCT = "Virtuele desktops"
LANG_NL = 1043  # 0x0413, Nederlands (Belgie/Nederland)
CODEPAGE = 1200  # Unicode


VERSION_TUPLE = version_tuple()

version_info = VSVersionInfo(
    ffi=FixedFileInfo(
        filevers=VERSION_TUPLE,
        prodvers=VERSION_TUPLE,
        mask=0x3F,
        flags=0x0,
        OS=0x40004,
        fileType=0x1,
        subtype=0x0,
        date=(0, 0),
    ),
    kids=[
        StringFileInfo(
            [
                StringTable(
                    "%04X%04X" % (LANG_NL, CODEPAGE),
                    [
                        StringStruct("CompanyName", COMPANY),
                        StringStruct("FileDescription", PRODUCT),
                        StringStruct("FileVersion", APP_VERSION),
                        StringStruct("InternalName", "VirtueleDesktops"),
                        StringStruct("OriginalFilename", "VirtueleDesktops.exe"),
                        StringStruct("ProductName", PRODUCT),
                        StringStruct("ProductVersion", PRODUCT_VERSION),
                        StringStruct("Comments", f"git {GIT_SHA}" if GIT_SHA else "geen git-stempel"),
                    ],
                )
            ]
        ),
        VarFileInfo([VarStruct("Translation", [LANG_NL, CODEPAGE])]),
    ],
)

analysis = Analysis(
    [os.path.join(ROOT, "virtual_desktops_gui.pyw")],
    pathex=[ROOT],
    binaries=[],
    # texts.py zoekt de taalbestanden naast zichzelf, in languages/.
    datas=[(os.path.join(ROOT, "languages", "*.json"), "languages")],
    # build_info wordt alleen dynamisch geïmporteerd; activity_capture pas
    # binnen windows_reader(), en zonder die module meet de installatie niets.
    hiddenimports=["build_info", "activity_capture"],
    hookspath=[],
    runtime_hooks=[],
    excludes=[
        "pytest",
        "tkinter",
        "PySide6.QtQml",
        "PySide6.QtQuick",
        "PySide6.QtQuick3D",
        "PySide6.QtWebEngineCore",
        "PySide6.QtWebEngineWidgets",
        "PySide6.QtMultimedia",
        "PySide6.Qt3DCore",
        "PySide6.QtCharts",
        "PySide6.QtDataVisualization",
        "PySide6.QtOpenGL",
        "PySide6.QtPdf",
        "PySide6.QtSql",
        "PySide6.QtTest",
    ],
    noarchive=False,
)

pyz = PYZ(analysis.pure)

exe = EXE(
    pyz,
    analysis.scripts,
    [],
    exclude_binaries=True,
    name="VirtueleDesktops",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,  # geen console: dit is de detach
    disable_windowed_traceback=False,
    icon=os.path.join(ROOT, "assets", "virtuele-desktops.ico"),
    version=version_info,
)

coll = COLLECT(
    exe,
    analysis.binaries,
    analysis.datas,
    strip=False,
    upx=False,
    name="VirtueleDesktops",
)
