"""The word-selection screen (Tkinter).

Tiles are Canvas widgets so a dwell-progress bar and highlight can be drawn.
Clicking a tile with the mouse also works, which is handy for testing.
"""
import tkinter as tk
from typing import Callable, Dict, Optional, Tuple

import settings


class Tile(tk.Canvas):
    def __init__(self, parent, label: str, is_action: bool, on_click: Callable[[], None],
                 font=None):
        super().__init__(parent, bg=settings.COLOR_BG, highlightthickness=0)
        self.label = label
        self.is_action = is_action
        self.hover = False
        self.progress = 0.0
        self.flashing = False
        self.active = False          # e.g. the currently chosen tool
        self.font = font
        self.bind("<Configure>", lambda e: self.redraw())
        self.bind("<Button-1>", lambda e: on_click())

    def _round_rect(self, x1, y1, x2, y2, r, **kw):
        pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2,
               x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
        return self.create_polygon(pts, smooth=True, **kw)

    def redraw(self):
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        if w < 4 or h < 4:
            return
        if self.flashing:
            fill = settings.COLOR_SELECTED
        elif self.hover:
            fill = settings.COLOR_HOVER
        elif self.active:
            fill = settings.COLOR_SELECTED
        else:
            fill = settings.COLOR_ACTION if self.is_action else settings.COLOR_TILE
        self._round_rect(3, 3, w - 3, h - 3, 16, fill=fill, outline=settings.COLOR_BORDER)
        if self.progress > 0:
            self.create_rectangle(16, h - 20, 16 + (w - 32) * self.progress, h - 12,
                                  fill=settings.COLOR_PROGRESS, outline="")
        font = self.font or (settings.FONT_ACTION if self.is_action else settings.FONT_TILE)
        self.create_text(w / 2, h / 2, text=self.label, font=font, fill=settings.COLOR_TEXT)

    def set_state(self, hover: bool, progress: float):
        if hover != self.hover or abs(progress - self.progress) > 0.01:
            self.hover, self.progress = hover, progress
            self.redraw()

    def flash(self):
        self.flashing = True
        self.redraw()
        self.after(300, self._unflash)

    def _unflash(self):
        self.flashing = False
        self.redraw()


class GazeCursor:
    """Tiny always-on-top red square showing the estimated gaze point."""
    SIZE = 16

    def __init__(self, root):
        self.win = tk.Toplevel(root)
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.configure(bg="#ffffff")
        dot = tk.Frame(self.win, bg="#e53935", bd=0)
        dot.place(x=2, y=2, width=self.SIZE - 4, height=self.SIZE - 4)
        self.win.geometry(f"{self.SIZE}x{self.SIZE}+0+0")
        self.win.withdraw()
        self._visible = False

    def move(self, x, y):
        s = self.SIZE
        self.win.geometry(f"{s}x{s}+{int(x) - s // 2}+{int(y) - s // 2}")
        if self._visible:
            self.win.lift()

    def show(self, visible: bool):
        self._visible = visible
        if visible:
            self.win.deiconify()
            self.win.attributes("-topmost", True)
            self.win.lift()
        else:
            self.win.withdraw()


class CommunicationGUI:
    def __init__(self, root: tk.Tk,
                 on_word: Callable[[str], None],
                 on_action: Callable[[str], None]):
        self.root = root
        self.on_word = on_word
        self.on_action = on_action
        self.tiles: Dict[str, Tile] = {}

        root.configure(bg=settings.COLOR_BG)
        outer = tk.Frame(root, bg=settings.COLOR_BG, padx=20, pady=20)
        self.outer = outer              # shown/hidden by show() / hide()
        outer.columnconfigure(0, weight=1)
        outer.rowconfigure(1, weight=1)

        # sentence box
        box = tk.Frame(outer, bg=settings.COLOR_TILE, padx=18, pady=12,
                       highlightbackground=settings.COLOR_BORDER, highlightthickness=1)
        box.grid(row=0, column=0, sticky="ew", pady=(0, 12))
        tk.Label(box, text="My sentence:", font=settings.FONT_LABEL, anchor="w",
                 bg=settings.COLOR_TILE, fg=settings.COLOR_TEXT).pack(fill="x")
        self.sentence_var = tk.StringVar(value="")
        tk.Label(box, textvariable=self.sentence_var, font=settings.FONT_SENTENCE,
                 anchor="w", bg=settings.COLOR_TILE, fg=settings.COLOR_TEXT,
                 height=1).pack(fill="x")

        # word grid + action row share one grid so columns line up
        grid = tk.Frame(outer, bg=settings.COLOR_BG)
        grid.grid(row=1, column=0, sticky="nsew")
        n_rows = len(settings.WORD_GRID)
        n_cols = max(max(len(r) for r in settings.WORD_GRID), len(settings.ACTION_BUTTONS))
        for c in range(n_cols):
            grid.columnconfigure(c, weight=1, uniform="col")
        for r in range(n_rows):
            grid.rowconfigure(r, weight=3, uniform="row")
        grid.rowconfigure(n_rows, weight=2, uniform="row")

        for r, row in enumerate(settings.WORD_GRID):
            for c, word in enumerate(row):
                self._add_tile(grid, f"word:{word}", word, False, r, c)
        for c, name in enumerate(settings.ACTION_BUTTONS):
            self._add_tile(grid, f"action:{name}", name, True, n_rows, c)

        self.cursor = GazeCursor(root)

    def show(self):
        self.outer.pack(fill="both", expand=True)

    def hide(self):
        self.outer.pack_forget()

    def _add_tile(self, parent, tile_id, label, is_action, row, col):
        tile = Tile(parent, label, is_action, lambda t=tile_id: self.activate(t))
        tile.grid(row=row, column=col, sticky="nsew", padx=6, pady=6)
        self.tiles[tile_id] = tile

    # ------------------------------------------------------------ actions
    def activate(self, tile_id: str):
        """Called when a tile is selected (by dwell or mouse click)."""
        tile = self.tiles[tile_id]
        tile.flash()
        if tile_id.startswith("word:"):
            self.on_word(tile.label)
        else:
            self.on_action(tile.label)

    def set_sentence(self, text: str):
        self.sentence_var.set(text)

    def set_progress(self, target: Optional[str], fraction: float):
        for tid, tile in self.tiles.items():
            if tid == target:
                tile.set_state(True, fraction)
            else:
                tile.set_state(False, 0.0)

    # --------------------------------------------------------- gaze helpers
    def regions(self) -> Dict[str, Tuple[int, int, int, int]]:
        """Screen-pixel bounding boxes of all tiles (for gaze hit-testing)."""
        out = {}
        for tid, t in self.tiles.items():
            x, y = t.winfo_rootx(), t.winfo_rooty()
            out[tid] = (x, y, x + t.winfo_width(), y + t.winfo_height())
        return out

    def move_cursor(self, x, y):
        if settings.SHOW_GAZE_CURSOR:
            self.cursor.move(x, y)

    def show_cursor(self, visible: bool):
        self.cursor.show(visible and settings.SHOW_GAZE_CURSOR)
