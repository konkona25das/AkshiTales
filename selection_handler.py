"""Dwell-based selection logic.

Eyes never stop moving, so a word is only selected after the gaze has rested
on it for DWELL_TIME seconds. After a selection the tile is "locked" until the
user looks elsewhere, and a cooldown prevents accidental repeats.
"""
import time
from typing import Callable, Optional

import settings


class SelectionHandler:
    def __init__(self,
                 on_select: Callable[[str], None],
                 on_progress: Optional[Callable[[Optional[str], float], None]] = None):
        self.on_select = on_select
        self.on_progress = on_progress

        self._current: Optional[str] = None     # tile being looked at
        self._start = 0.0                       # when the current dwell began
        self._last_seen = 0.0                   # last time any tile was hit
        self._in_grace = False                  # currently bridging brief blink/loss
        self._grace_started = 0.0
        self._locked: Optional[str] = None      # tile selected, awaiting look-away
        self._cooldown_until = 0.0

    def reset(self):
        self._current = None
        self._in_grace = False
        self._locked = None
        self._emit(None, 0.0)

    def update(self, target: Optional[str]):
        """Call every tick with the id of the tile under the gaze (or None)."""
        now = time.monotonic()

        if target is not None:
            if self._in_grace:
                self._start += now - self._grace_started
                self._in_grace = False
            self._last_seen = now
        elif self._current is not None and now - self._last_seen <= settings.GRACE_TIME:
            if not self._in_grace:
                self._in_grace = True
                self._grace_started = now
            target = self._current              # pause dwell during brief blink/loss
        else:
            self._in_grace = False

        if target != self._current:
            self._current = target
            self._start = now
            self._in_grace = False
            self._locked = None                 # gaze moved: selection unlocked

        if self._current is None or self._current == self._locked:
            self._emit(self._current, 0.0)
            return

        if self._in_grace:
            return

        elapsed = now - self._start
        fraction = min(elapsed / settings.DWELL_TIME, 1.0)
        self._emit(self._current, fraction)

        if fraction >= 1.0 and now >= self._cooldown_until:
            selected = self._current
            self._locked = selected
            self._cooldown_until = now + settings.COOLDOWN_TIME
            self._emit(selected, 0.0)
            self.on_select(selected)

    def _emit(self, target, fraction):
        if self.on_progress:
            self.on_progress(target, fraction)
