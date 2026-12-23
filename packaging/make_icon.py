"""Render assets/virtuele-desktops.ico from the icon the GUI already draws.

Qt's ICO writer only stores one resolution, so the container is assembled by
hand: an ICO file is a small header followed by embedded PNGs.
"""

from __future__ import annotations

import os
import struct
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

SIZES = (16, 24, 32, 48, 64, 128, 256)
OUTPUT = ROOT / "assets" / "virtuele-desktops.ico"


def png_bytes(size: int) -> bytes:
    from PySide6.QtCore import QBuffer, QByteArray

    from virtual_desktops_gui import render_icon_pixmap

    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QBuffer.OpenModeFlag.WriteOnly)
    if not render_icon_pixmap(size).save(buffer, "PNG"):
        raise RuntimeError(f"kon {size}x{size} niet als PNG opslaan")
    buffer.close()
    return bytes(data)


def build_ico(frames: dict[int, bytes]) -> bytes:
    count = len(frames)
    header = struct.pack("<HHH", 0, 1, count)
    entries = bytearray()
    payload = bytearray()
    offset = len(header) + count * 16
    for size, blob in sorted(frames.items()):
        entries += struct.pack(
            "<BBBBHHII",
            0 if size >= 256 else size,  # 0 means 256 in the ICO format
            0 if size >= 256 else size,
            0,  # palette size, 0 for PNG frames
            0,  # reserved
            1,  # colour planes
            32,  # bits per pixel
            len(blob),
            offset,
        )
        payload += blob
        offset += len(blob)
    return bytes(header + entries + payload)


def main() -> int:
    from PySide6.QtGui import QGuiApplication

    app = QGuiApplication.instance() or QGuiApplication([])
    frames = {size: png_bytes(size) for size in SIZES}
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_bytes(build_ico(frames))
    del app
    print(f"{OUTPUT} ({OUTPUT.stat().st_size} bytes, {len(frames)} groottes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
