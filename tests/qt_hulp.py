"""Gedeelde hulp voor tests die de Qt-gebeurtenislus moeten laten draaien."""

from __future__ import annotations

import time

WACHT = 5.0


def pomp_tot(app, klaar, grens: float = WACHT) -> bool:
    """Verwerk Qt-gebeurtenissen tot `klaar()` waar is of de grens verloopt."""
    einde = time.monotonic() + grens
    while time.monotonic() < einde:
        app.processEvents()
        if klaar():
            return True
        time.sleep(0.005)
    return False
