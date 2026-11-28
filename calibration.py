"""9-point eye calibration shown in a fullscreen Tkinter window.

The controller calls update(features) on every tick; this class never blocks.
For each dot: wait for the eyes to settle, collect samples, store the median.
"""
import time
import tkinter as tk

import numpy as np

import settings


class Calibration:
    def __init__(self, root: tk.Tk, mapper, on_done):
        self.mapper = mapper
        self.on_done = on_done
        self.done = False

        self.win = tk.Toplevel(root)
        self.win.attributes("-fullscreen", True)
        self.win.attributes("-topmost", True)
        self.win.configure(bg="black")
        self.sw = self.win.winfo_screenwidth()
        self.sh = self.win.winfo_screenheight()
        self.canvas = tk.Canvas(self.win, bg="black", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        self.win.bind("<Escape>", lambda e: self._finish(aborted=True))
        self.win.focus_force()

        n, m = settings.CALIBRATION_GRID, settings.CALIBRATION_MARGIN
        xs = [self.sw * (m + (1 - 2 * m) * i / (n - 1)) for i in range(n)]
        ys = [self.sh * (m + (1 - 2 * m) * i / (n - 1)) for i in range(n)]
        self.points = [(x, y) for y in ys for x in xs]

        self.status = ""
        self.index = 0
        self.samples = []
        self.buffer = []
        self.t0 = time.monotonic()

    # ------------------------------------------------------------------
    def update(self, feat, status: str = ""):
        if self.done:
            return
        self.status = status
        now = time.monotonic()
        elapsed = now - self.t0
        settle = settings.CALIBRATION_SETTLE_SECONDS
        total = settle + settings.CALIBRATION_COLLECT_SECONDS
        x, y = self.points[self.index]

        if elapsed >= settle and feat is not None:
            self.buffer.append((feat.h, feat.v))
        self._draw(x, y, elapsed, settle, total)

        if elapsed >= total:
            if len(self.buffer) >= settings.CALIBRATION_MIN_SAMPLES:
                h, v = np.median(np.array(self.buffer), axis=0)
                self.samples.append((float(h), float(v), x, y))
                print(f"[calibration] point {self.index + 1}/{len(self.points)} captured "
                      f"(h={h:.3f}, v={v:.3f})", flush=True)
                self.index += 1
                if self.index >= len(self.points):
                    self._finish(aborted=False)
                    return
            # not enough valid frames (eyes closed / face lost): redo this dot
            self.buffer = []
            self.t0 = now

    def _draw(self, x, y, elapsed, settle, total):
        c = self.canvas
        c.delete("all")
        c.create_text(self.sw / 2, 40, fill="white", font=(settings.FONT_FAMILY, 20),
                      text="Keep your head still and look at the dot  (Esc to skip)")
        c.create_text(self.sw / 2, 80, fill="#888888", font=(settings.FONT_FAMILY, 14),
                      text=f"Point {self.index + 1} of {len(self.points)}")
        if self.status in ("no face", "no eyes", "camera read failed"):
            c.create_text(self.sw / 2, 120, fill="#ff5252", font=(settings.FONT_FAMILY, 18),
                          text=f"Tracking problem: {self.status}. Face the camera in good light.")
        r_out = 34 - 22 * min(elapsed / total, 1.0)
        collecting = elapsed >= settle
        c.create_oval(x - r_out, y - r_out, x + r_out, y + r_out,
                      outline="#3ddc84" if collecting else "#ff5252", width=3)
        c.create_oval(x - 6, y - 6, x + 6, y + 6, fill="white", outline="")

    def _finish(self, aborted: bool):
        if self.done:
            return
        self.done = True
        ok = False
        if not aborted:
            try:
                self.mapper.fit(self.samples)
                self.mapper.save()
                ok = True
            except ValueError:
                ok = False
        self.win.destroy()
        self.on_done(ok)

        #Hello I did push the code to the repo.
