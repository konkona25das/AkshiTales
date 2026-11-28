"""Home screen: choose what to do (selected by gaze dwell or mouse click)."""
import tkinter as tk
from typing import Callable, Dict, Tuple

import settings
from communication_gui import Tile

CHOICES = [
    # (tile id, label, row, column, is_action)
    ("choice:communicate", "Communicate", 0, 0, False),
    ("choice:control", "Control Computer", 0, 1, False),
    ("choice:recalibrate", "Recalibrate", 1, 0, True),
    ("choice:quit", "Quit", 1, 1, True),
]


class ModeMenu:
    def __init__(self, root: tk.Tk, on_choice: Callable[[str], None]):
        self.on_choice = on_choice
        self.tiles: Dict[str, Tile] = {}

        self.outer = tk.Frame(root, bg=settings.COLOR_BG, padx=20, pady=20)
        self.outer.columnconfigure(0, weight=1)
        self.outer.rowconfigure(1, weight=1)

        tk.Label(self.outer, text="What would you like to do?", bg=settings.COLOR_BG,
                 fg=settings.COLOR_TEXT, font=settings.FONT_SENTENCE
                 ).grid(row=0, column=0, pady=(0, 16))

        grid = tk.Frame(self.outer, bg=settings.COLOR_BG)
        grid.grid(row=1, column=0, sticky="nsew")
        grid.columnconfigure(0, weight=1, uniform="col")
        grid.columnconfigure(1, weight=1, uniform="col")
        grid.rowconfigure(0, weight=3, uniform="row")
        grid.rowconfigure(1, weight=1, uniform="row")

        for tid, label, r, c, is_action in CHOICES:
            font = settings.FONT_ACTION if is_action else (settings.FONT_FAMILY, 40, "bold")
            tile = Tile(grid, label, is_action, lambda t=tid: self.activate(t), font=font)
            tile.grid(row=r, column=c, sticky="nsew", padx=6, pady=6)
            self.tiles[tid] = tile

    def show(self):
        self.outer.pack(fill="both", expand=True)

    def hide(self):
        self.outer.pack_forget()

    def activate(self, tile_id: str):
        self.tiles[tile_id].flash()
        self.on_choice(tile_id.split(":", 1)[1])

    def set_progress(self, target, fraction):
        for tid, tile in self.tiles.items():
            if tid == target:
                tile.set_state(True, fraction)
            else:
                tile.set_state(False, 0.0)

    def regions(self) -> Dict[str, Tuple[int, int, int, int]]:
        out = {}
        for tid, t in self.tiles.items():
            x, y = t.winfo_rootx(), t.winfo_rooty()
            out[tid] = (x, y, x + t.winfo_width(), y + t.winfo_height())
        return out
