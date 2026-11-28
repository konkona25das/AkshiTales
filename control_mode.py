"""Computer-control mode: use your eyes as a mouse.

How it works
  * The real OS cursor follows the gaze.
  * Small floating panels (they never take focus) sit where you expect them:
        top-right      Minimize | Max / Restore | Close   (like a window's buttons)
        top-centre     Scroll Up          bottom-centre   Scroll Down
        left edge      Click / Right Click (the "what a dwell does" mode)
        top-left       Menu (back to the home screen)
    Look at a button for DWELL_TIME seconds to choose it.
  * Click / Right Click are modes: pick one, then hold your gaze still on any spot.
    A green ring fills and the action fires there. Right Click is one-shot.
  * Scroll Up / Down act wherever the cursor is, while you keep looking at them.
  * Window buttons act on the app you were last using. Close asks twice.
"""
import math
import time
import tkinter as tk

import settings
from communication_gui import Tile
from selection_handler import SelectionHandler
from system_actions import IS_WIN, make_clickthrough, make_noactivate

MODE_TILES = ("click", "right")
SCROLL_TILES = {"scroll_up": 1, "scroll_down": -1}

# name, anchor on screen, orientation, tools
PANELS = [
    ("window", "top_right", "h", [("minimize", "Minimize"), ("maximize", "Max / Restore"),
                                  ("close", "Close")]),
    ("up", "top_center", "h", [("scroll_up", "\u25B2  Scroll Up")]),
    ("down", "bottom_center", "h", [("scroll_down", "\u25BC  Scroll Down")]),
    ("modes", "left_middle", "v", [("click", "Click"), ("right", "Right Click")]),
    ("menu", "top_left", "h", [("menu", "Menu")]),
]
TRANSPARENT_KEY = "#010101"


# --------------------------------------------------------------- toolbar
class Panel:
    """One small always-on-top window holding a few tiles."""
    PAD = 4

    def __init__(self, root, anchor, orient, tools, on_activate):
        self.anchor, self.orient = anchor, orient
        self.rect = (0, 0, 1, 1)
        self._styled = False
        self.tiles = {}
        self.win = tk.Toplevel(root)
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.configure(bg=settings.COLOR_BORDER)
        body = tk.Frame(self.win, bg=settings.COLOR_BG)
        body.pack(fill="both", expand=True, padx=2, pady=2)
        for i, (tid, label) in enumerate(tools):
            r, c = (0, i) if orient == "h" else (i, 0)
            body.columnconfigure(c, weight=1, uniform="c")
            body.rowconfigure(r, weight=1, uniform="r")
            tile = Tile(body, label, tid not in MODE_TILES,
                        lambda t=tid: on_activate(t), font=settings.FONT_CONTROL)
            tile.grid(row=r, column=c, sticky="nsew", padx=3, pady=3)
            self.tiles[tid] = tile
        self.count = len(tools)
        self.win.withdraw()

    def place(self):
        sw, sh = self.win.winfo_screenwidth(), self.win.winfo_screenheight()
        tw, th, m = settings.CONTROL_TILE_W, settings.CONTROL_TILE_H, 6
        n = self.count
        w = (n * tw if self.orient == "h" else tw) + 2 * self.PAD
        h = (th if self.orient == "h" else n * th) + 2 * self.PAD
        side, pos = self.anchor.split("_")
        x = {"left": m, "right": sw - w - m, "center": (sw - w) // 2}[pos if side in ("top", "bottom") else side]
        y = {"top": m, "bottom": sh - h - settings.CONTROL_TASKBAR_MARGIN_PX,
             "left": (sh - h) // 2}[side]
        self.win.geometry(f"{w}x{h}+{x}+{y}")
        self.win.update_idletasks()
        self.rect = (x, y, x + w, y + h)

    def show(self):
        self.place()
        self.win.deiconify()
        if not self._styled:
            make_noactivate(self.win)
            self._styled = True
        self.win.attributes("-topmost", True)
        self.win.lift()

    def hide(self):
        self.win.withdraw()


class ControlToolbar:
    """All panels together, with the small API SelectionHandler needs."""

    def __init__(self, root, on_activate):
        self.panels = [Panel(root, anchor, orient, tools, on_activate)
                       for _, anchor, orient, tools in PANELS]
        self.tiles = {}
        for p in self.panels:
            self.tiles.update(p.tiles)

    def show(self):
        for p in self.panels:
            p.show()

    def hide(self):
        for p in self.panels:
            p.hide()

    def lift(self):
        for p in self.panels:
            p.win.lift()

    def contains(self, point, margin: float) -> bool:
        return any(x1 - margin <= point[0] <= x2 + margin and y1 - margin <= point[1] <= y2 + margin
                   for x1, y1, x2, y2 in (p.rect for p in self.panels))

    def snap(self, point, regions, radius: float):
        """Centre of the nearest button if the gaze is within `radius` px of it."""
        best, best_d = None, radius
        for x1, y1, x2, y2 in regions.values():
            d = math.hypot(max(x1 - point[0], 0, point[0] - x2),
                           max(y1 - point[1], 0, point[1] - y2))
            if d <= best_d:
                best, best_d = ((x1 + x2) / 2, (y1 + y2) / 2), d
        return best

    def regions(self):
        out = {}
        for tid, t in self.tiles.items():
            x, y = t.winfo_rootx(), t.winfo_rooty()
            out[tid] = (x, y, x + t.winfo_width(), y + t.winfo_height())
        return out

    def set_progress(self, target, fraction):
        for tid, tile in self.tiles.items():
            if tid == target:
                tile.set_state(True, fraction)
            else:
                tile.set_state(False, 0.0)

    def set_active(self, active_ids):
        for tid, tile in self.tiles.items():
            on = tid in active_ids
            if tile.active != on:
                tile.active = on
                tile.redraw()


# ------------------------------------------------------------- click ring
class ClickRing:
    """Click-through overlay that shows the dwell-click progress."""
    SIZE = 76

    def __init__(self, root):
        self.win = tk.Toplevel(root)
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.configure(bg=TRANSPARENT_KEY)
        if IS_WIN:
            self.win.attributes("-transparentcolor", TRANSPARENT_KEY)
        self.canvas = tk.Canvas(self.win, width=self.SIZE, height=self.SIZE,
                                bg=TRANSPARENT_KEY, highlightthickness=0)
        self.canvas.pack()
        self.win.geometry(f"{self.SIZE}x{self.SIZE}+0+0")
        self.win.withdraw()
        self._visible = False
        self._styled = False
        self._pos = None
        self._frac = -1.0

    def update(self, x, y, fraction):
        s = self.SIZE
        if (int(x), int(y)) != self._pos:
            self._pos = (int(x), int(y))
            self.win.geometry(f"{s}x{s}+{int(x) - s // 2}+{int(y) - s // 2}")
        if not self._visible:
            self.win.deiconify()
            if not self._styled:
                make_clickthrough(self.win)
                self._styled = True
            self._visible = True
        self.win.lift()
        if abs(fraction - self._frac) > 0.02:
            self._frac = fraction
            c = self.canvas
            c.delete("all")
            c.create_oval(8, 8, s - 8, s - 8, outline="#ffffff", width=10)
            c.create_oval(8, 8, s - 8, s - 8, outline="#444444", width=2)
            c.create_arc(8, 8, s - 8, s - 8, start=90, extent=-359.9 * fraction,
                         style="arc", outline="#3ddc84", width=8)

    def hide(self):
        if self._visible:
            self.win.withdraw()
            self._visible = False
            self._frac = -1.0


# -------------------------------------------------------------- dwell logic
class ScreenDwell:
    """Fires once the gaze has rested within a small radius for long enough."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.anchor = None
        self._start = 0.0
        self._last_seen = 0.0
        self._lost_at = None
        self._locked = False

    def update(self, point, now, repeat_every=None):
        """Returns (fraction 0..1, anchor point or None, fired point or None)."""
        dwell = settings.CONTROL_DWELL_TIME
        if point is None:                              # blink / tracking loss
            if self.anchor is None:
                return 0.0, None, None
            if now - self._last_seen > settings.GRACE_TIME:
                self.reset()
                return 0.0, None, None
            if self._lost_at is None:
                self._lost_at = now
            frac = 0.0 if self._locked else min((self._lost_at - self._start) / dwell, 1.0)
            return frac, self.anchor, None

        if self._lost_at is not None:                  # resume: pause the timer
            self._start += now - self._lost_at
            self._lost_at = None
        self._last_seen = now

        if (self.anchor is None or
                math.hypot(point[0] - self.anchor[0],
                           point[1] - self.anchor[1]) > settings.CONTROL_FIXATION_RADIUS_PX):
            self.anchor = point
            self._start = now
            self._locked = False
            return 0.0, self.anchor, None

        if self._locked:
            return 0.0, self.anchor, None

        frac = min((now - self._start) / dwell, 1.0)
        if frac >= 1.0:
            fired = self.anchor
            if repeat_every:
                self._start = now - dwell + repeat_every   # fire again after a short wait
            else:
                self._locked = True                         # look elsewhere to click again
            return 0.0, self.anchor, fired
        return frac, self.anchor, None


# -------------------------------------------------------------- controller
class ControlMode:
    def __init__(self, root, mapper, system, on_exit):
        self.root = root
        self.mapper = mapper
        self.system = system
        self.on_exit = on_exit
        self.toolbar = ControlToolbar(root, self.activate)
        self.ring = ClickRing(root)
        self.selection = SelectionHandler(self.activate, self.toolbar.set_progress)
        self.dwell = ScreenDwell()
        self.active = False
        self.mode = "click"
        self._close_until = 0.0
        self._last_lift = 0.0
        self._last_content = None       # last gaze point that was not on a button
        self._scroll_target = None
        self._scroll_next = 0.0
        self._saved_speed = None
        self._cursor = None              # smoothed on-screen cursor position

    # ---------------------------------------------------------- lifecycle
    def start(self):
        self.active = True
        self.mode = "click"
        self._last_content = None
        self._cursor = None
        self._saved_speed = settings.MAX_CURSOR_SPEED_PX_PER_SEC
        settings.MAX_CURSOR_SPEED_PX_PER_SEC = settings.CONTROL_MAX_CURSOR_SPEED
        self.dwell.reset()
        self.selection.reset()
        self.toolbar.show()
        self._refresh_active()

    def stop(self):
        self.active = False
        if self._saved_speed is not None:
            settings.MAX_CURSOR_SPEED_PX_PER_SEC = self._saved_speed
            self._saved_speed = None
        self.ring.hide()
        self.toolbar.hide()
        self.selection.reset()
        self.dwell.reset()

    def _refresh_active(self):
        self.toolbar.set_active({self.mode})

    # ------------------------------------------------------------ per tick
    def update(self, point):
        if not self.active:
            return
        now = time.monotonic()
        if now - self._last_lift > 2.0:
            self._last_lift = now
            self.toolbar.lift()

        regions = self.toolbar.regions()
        target, over_bar = None, False
        if point is not None:
            snapped = self.toolbar.snap(point, regions, settings.CONTROL_SNAP_PX)
            target = self.mapper.locate(snapped or point, regions)
            over_bar = (target is not None or snapped is not None
                        or self._over_bar(point))
            if not over_bar:
                self._last_content = point
                self._glide_cursor(point)      # over a button the cursor stays on the content
        else:
            self.mapper.locate(None, {})

        self.selection.update(None if target in SCROLL_TILES else target)
        if target in SCROLL_TILES:
            self.toolbar.set_progress(target, 0.0)       # just highlight it
            self._scroll_hold(target, now)
        else:
            self._scroll_target = None

        if over_bar:
            self.dwell.reset()
            self.ring.hide()
            return

        frac, anchor, fired = self.dwell.update(point, now)
        if anchor is not None and frac > 0.02:
            self.ring.update(anchor[0], anchor[1], frac)
        else:
            self.ring.hide()
        if fired is not None:
            self.ring.hide()                    # make sure nothing sits under the click
            self._perform(fired)

    def _glide_cursor(self, point):
        """Move the real cursor only part of the way to the gaze each tick (calm glide)."""
        if self._cursor is None:
            self._cursor = point
        else:
            a = settings.CONTROL_CURSOR_GLIDE
            self._cursor = (self._cursor[0] + (point[0] - self._cursor[0]) * a,
                            self._cursor[1] + (point[1] - self._cursor[1]) * a)
        self.system.move(*self._cursor)

    def _scroll_hold(self, target, now):
        """Keep looking at a scroll button to keep scrolling the content under the cursor."""
        if target != self._scroll_target:
            self._scroll_target = target
            self._scroll_next = now + settings.CONTROL_SCROLL_START_DELAY
        elif now >= self._scroll_next and self._last_content is not None:
            self._scroll_next = now + settings.CONTROL_SCROLL_INTERVAL
            self.system.scroll(settings.CONTROL_SCROLL_NOTCHES * SCROLL_TILES[target])

    def _over_bar(self, p):
        return self.toolbar.contains(p, settings.CONTROL_BAR_MARGIN_PX)

    def _perform(self, p):
        x, y = int(p[0]), int(p[1])
        s = self.system
        if self.mode == "click":
            s.click(x, y)
        elif self.mode == "right":
            s.click(x, y, button="right")
            self.set_mode("click")
        elif self.mode in ("scroll_up", "scroll_down"):
            s.move(x, y)
            s.scroll(settings.CONTROL_SCROLL_NOTCHES * (1 if self.mode == "scroll_up" else -1))

    def set_mode(self, mode):
        self.mode = mode
        self.dwell.reset()
        self._refresh_active()

    # ------------------------------------------------------ toolbar actions
    def activate(self, tid):
        """A toolbar tool was selected (by dwell or mouse click)."""
        tile = self.toolbar.tiles[tid]
        now = time.monotonic()
        s = self.system

        if tid in MODE_TILES:
            self.set_mode(tid)
        elif tid == "menu":
            self.on_exit()
            return
        elif tid == "close":
            if now < self._close_until:
                self._close_until = 0.0
                tile.label = "Close"
                s.close_window()
            else:
                secs = settings.CONTROL_CLOSE_CONFIRM_SECONDS
                self._close_until = now + secs
                tile.label = "Sure? Close"
                self.root.after(int(secs * 1000) + 50, self._reset_close_label)
        elif tid == "minimize":
            s.minimize()
        elif tid == "maximize":
            s.toggle_maximize()
        tile.flash()

    def _reset_close_label(self):
        if time.monotonic() >= self._close_until:
            tile = self.toolbar.tiles["close"]
            tile.label = "Close"
            tile.redraw()
