"""Converts iris features (h, v) into screen coordinates.

A second-order polynomial is fitted to calibration samples (iris position at
known screen points). Predictions are clamped to the screen and smoothed with
an exponential moving average to damp natural eye jitter.
"""
import json
from typing import Dict, Iterable, Optional, Tuple

import numpy as np

import settings

Region = Tuple[float, float, float, float]  # x1, y1, x2, y2 (screen pixels)


class GazeMapper:
    def __init__(self, screen_w: int, screen_h: int):
        self.screen_w = screen_w
        self.screen_h = screen_h
        self.coef_x: Optional[np.ndarray] = None
        self.coef_y: Optional[np.ndarray] = None
        self.mu = np.zeros(2)
        self.sd = np.ones(2)
        self._smooth: Optional[Tuple[float, float]] = None

    # ------------------------------------------------------------ model
    @property
    def calibrated(self) -> bool:
        return self.coef_x is not None

    def _design(self, h: float, v: float) -> np.ndarray:
        z1 = (h - self.mu[0]) / self.sd[0]
        z2 = (v - self.mu[1]) / self.sd[1]
        return np.array([1.0, z1, z2, z1 * z2, z1 * z1, z2 * z2])

    def fit(self, samples: Iterable[Tuple[float, float, float, float]]):
        """samples: (h, v, screen_x, screen_y) per calibration point."""
        data = np.array(list(samples), dtype=float)
        if len(data) < 6:
            raise ValueError("Need at least 6 calibration points")
        self.mu = data[:, :2].mean(axis=0)
        self.sd = data[:, :2].std(axis=0) + 1e-6

        A = np.array([self._design(h, v) for h, v, _, _ in data])
        lam = 1e-3
        reg = lam * np.eye(A.shape[1])
        reg[0, 0] = 0.0                                   # don't penalise bias
        self.coef_x = np.linalg.solve(A.T @ A + reg, A.T @ data[:, 2])
        self.coef_y = np.linalg.solve(A.T @ A + reg, A.T @ data[:, 3])
        self.reset_smoothing()

    # ---------------------------------------------------------- predict
    def reset_smoothing(self):
        self._smooth = None

    def predict(self, feat) -> Optional[Tuple[float, float]]:
        """Return smoothed (x, y) screen position, or None before calibration.

        When feat is None (blink / lost face) the last position is held.
        """
        if not self.calibrated:
            return None
        if feat is not None:
            d = self._design(feat.h, feat.v)
            x = float(np.clip(d @ self.coef_x, 0, self.screen_w - 1))
            y = float(np.clip(d @ self.coef_y, 0, self.screen_h - 1))
            if self._smooth is None:
                self._smooth = (x, y)
            else:
                a = settings.SMOOTHING_ALPHA
                self._smooth = (a * x + (1 - a) * self._smooth[0],
                                a * y + (1 - a) * self._smooth[1])
        return self._smooth

    # ----------------------------------------------------------- region
    @staticmethod
    def locate(point: Optional[Tuple[float, float]],
               regions: Dict[str, Region]) -> Optional[str]:
        """Return the id of the GUI region that contains the gaze point."""
        if point is None:
            return None
        x, y = point
        for rid, (x1, y1, x2, y2) in regions.items():
            if x1 <= x <= x2 and y1 <= y <= y2:
                return rid
        return None

    # ------------------------------------------------------ persistence
    def save(self, path: str = settings.CALIBRATION_FILE):
        if not self.calibrated:
            return
        with open(path, "w") as f:
            json.dump({
                "screen": [self.screen_w, self.screen_h],
                "mu": self.mu.tolist(), "sd": self.sd.tolist(),
                "coef_x": self.coef_x.tolist(), "coef_y": self.coef_y.tolist(),
            }, f)

    def load(self, path: str = settings.CALIBRATION_FILE) -> bool:
        try:
            with open(path) as f:
                d = json.load(f)
            if d["screen"] != [self.screen_w, self.screen_h]:
                return False                      # different screen size
            self.mu, self.sd = np.array(d["mu"]), np.array(d["sd"])
            self.coef_x, self.coef_y = np.array(d["coef_x"]), np.array(d["coef_y"])
            return True
        except (OSError, KeyError, ValueError):
            return False
