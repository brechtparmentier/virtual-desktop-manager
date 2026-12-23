"""De meetlus: elke minuut één regel over waar je zit en of het stil is.

Bewust los van de GUI-klasse, zodat de lus zonder Qt en zonder Windows te
testen is: geef een eigen `reader` mee en je bepaalt zelf wat er gemeten wordt.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

import activity_store

DEFAULT_INTERVAL = 60


Reading = tuple  # (guid, naam, stilte, wakker) of met een vijfde element: extra velden


def read_extras() -> dict:
    """Venster vooraan en geheugendruk. Elk deel apart: een fout in het ene
    mag het andere, en zeker de desktopmeting, niet meenemen."""
    import activity_capture

    extras: dict = {}
    try:
        exe, title = activity_capture.foreground_window()
        extras["exe"] = exe
        extras["title"] = title
    except Exception:
        pass
    try:
        commit = activity_capture.commit_bytes()
        if commit is not None:
            extras["commit"] = activity_capture.commit_percent(*commit)
    except Exception:
        pass
    return extras


def windows_reader() -> Reading | None:
    """Meet één keer via het register en user32. None als Windows niets zegt."""
    import activity_capture

    guid = activity_capture.current_desktop_guid()
    if not guid:
        return None
    name = activity_capture.desktop_names().get(guid, "")
    return (
        guid,
        name,
        activity_capture.idle_seconds(),
        activity_capture.awake_seconds(),
        read_extras(),
    )


class Tracker:
    """Houdt het run-nummer vast en schrijft per tik één meting weg.

    Het run-nummer maakt achteraf het verschil zichtbaar tussen een machine die
    sliep en een tracker die eruit lag: bij het eerste blijft het nummer gelijk,
    bij het tweede niet.
    """

    def __init__(
        self,
        *,
        interval: int = DEFAULT_INTERVAL,
        base: Path | None = None,
        reader: Callable[[], Reading | None] | None = None,
        clock: Callable[[], datetime] | None = None,
        run: str | None = None,
    ) -> None:
        self.interval = max(int(interval), 1)
        self.base = base
        self.reader = windows_reader if reader is None else reader
        self.clock = clock or (lambda: datetime.now().astimezone())
        self.run = run or uuid.uuid4().hex[:8]

    def sample(self) -> dict | None:
        """Meet en schrijf weg. Geeft de meting terug, of None als er niets was.

        Slikt elke fout: tijdregistratie mag de app nooit onderuithalen.
        Nadrukkelijk breder dan OSError. Deze lus hangt aan een Qt-timer in een
        vensterloze build, dus een ontbrekende module of een misgelopen
        ctypes-aanroep zou hier elke minuut opnieuw klappen zonder dat iemand
        het ziet.
        """
        try:
            reading = self.reader()
        except Exception:
            return None
        if reading is None:
            return None
        guid, name, idle, awake = reading[:4]
        extra = reading[4] if len(reading) > 4 else None
        record = activity_store.make_record(
            moment=self.clock(),
            guid=guid,
            name=name,
            idle=idle,
            awake=awake,
            interval=self.interval,
            run=self.run,
            extra=extra,
        )
        activity_store.append_record(record, self.base)
        return record
