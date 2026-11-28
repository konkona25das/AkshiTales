"""Converts iris features (h, v) into stabilized screen coordinates.

A second-order polynomial is fitted to calibration samples (with optional
head-pose/scale compensation terms). Predictions use anisotropic outlier
rejection, jump confirmation, One-Euro adaptive filtering, speed capping,
a fixation deadzone, and sticky tile-boundary hysteresis.
"""
from collections import deque
import json
import math
import time
from typing import Dict, Iterable, Optional, Tuple

import numpy as np

import settings

Region = Tuple[float, float, float, float]  # x1, y1, x2, y2 (screen pixels)


class _OneEuro1D:
    """Adaptive low-pass filter: steady on fixation, responsive on saccades."""

    def __init__(self, min_cutoff: float, beta: float, d_cutoff: float):
        self.min_cutoff = min_cutoff
        self.beta = beta
        self.d_cutoff = d_cutoff
        self._x_prev: Optional[float] = None
        self._dx_prev: float = 0.0
        self._t_prev: Optional[float] = None

    @staticmethod
    def _alpha(cutoff: float, dt: float) -> float:
        tau = 1.0 / (2.0 * math.pi * max(cutoff, 1e-4))
        return 1.0 / (1.0 + tau / dt)

    def reset(self):
        self._x_prev = None
        self._dx_prev = 0.0
        self._t_prev = None

    def filter(self, x: float, t: float) -> float:
        if self._x_prev is None or self._t_prev is None:
            self._x_prev = x
            self._t_prev = t
            return x

        dt = max(t - self._t_prev, 1e-4)
        self._t_prev = t

        dx = (x - self._x_prev) / dt
        a_d = self._alpha(self.d_cutoff, dt)
        dx_hat = a_d * dx + (1.0 - a_d) * self._dx_prev
        self._dx_prev = dx_hat

        cutoff = self.min_cutoff + self.beta * abs(dx_hat)
        a = self._alpha(cutoff, dt)
        x_hat = a * x + (1.0 - a) * self._x_prev
        self._x_prev = x_hat
        return x_hat


class GazeMapper:
    def __init__(self, screen_w: int, screen_h: int):
        self.screen_w = screen_w
        self.screen_h = screen_h
        self.coef_x: Optional[np.ndarray] = None
        self.coef_y: Optional[np.ndarray] = None
        self.mu = np.zeros(2)
        self.sd = np.ones(2)

        self._fx = _OneEuro1D(
            settings.ONE_EURO_MIN_CUTOFF,
            settings.ONE_EURO_BETA,
            settings.ONE_EURO_D_CUTOFF,
        )
        self._fy = _OneEuro1D(
            settings.ONE_EURO_MIN_CUTOFF,
            settings.ONE_EURO_BETA,
            settings.ONE_EURO_D_CUTOFF,
        )
        self._last_eye: Optional[Tuple[float, float]] = None
        self._eye_outlier_streak = 0
        self._screen_anchor: Optional[Tuple[float, float]] = None
        self._last_predict_time: Optional[float] = None
        self._jump_candidates: deque = deque(maxlen=settings.JUMP_CONFIRM_FRAMES)

        self._active_tile: Optional[str] = None
        self._candidate_tile: Optional[str] = None
        self._candidate_count = 0

    # ------------------------------------------------------------ model
    @property
    def calibrated(self) -> bool:
        return self.coef_x is not None

    def _design(
        self,
        h: float,
        v: float,
        head_x: float = 0.5,
        head_y: float = 0.5,
        eye_scale: float = 0.1,
    ) -> np.ndarray:
        z1 = (h - self.mu[0]) / self.sd[0]
        z2 = (v - self.mu[1]) / self.sd[1]
        base = [1.0, z1, z2, z1 * z2, z1 * z1, z2 * z2]
        if len(self.mu) >= 5:
            zhx = (head_x - self.mu[2]) / self.sd[2]
            zhy = (head_y - self.mu[3]) / self.sd[3]
            zsc = (eye_scale - self.mu[4]) / self.sd[4]
            base.extend([zhx, zhy, zsc])
        return np.array(base)

    def fit(self, samples: Iterable[Tuple[float, ...]]):
        """samples: (h, v, sx, sy) or (h, v, head_x, head_y, eye_scale, sx, sy)."""
        data = np.array(list(samples), dtype=float)
        if len(data) < 6:
            raise ValueError("Need at least 6 calibration points")

        has_head = data.shape[1] >= 7
        feat_cols = 5 if has_head else 2
        self.mu = data[:, :feat_cols].mean(axis=0)
        self.sd = data[:, :feat_cols].std(axis=0) + 1e-6

        if has_head:
            A = np.array(
                [self._design(r[0], r[1], r[2], r[3], r[4]) for r in data]
            )
            sx_col, sy_col = 5, 6
        else:
            A = np.array([self._design(r[0], r[1]) for r in data])
            sx_col, sy_col = 2, 3

        lam = 1e-3
        reg = lam * np.eye(A.shape[1])
        reg[0, 0] = 0.0  # don't penalise bias
        if has_head:
            for idx in range(6, A.shape[1]):
                reg[idx, idx] = settings.HEAD_REG_LAMBDA

        self.coef_x = np.linalg.solve(A.T @ A + reg, A.T @ data[:, sx_col])
        self.coef_y = np.linalg.solve(A.T @ A + reg, A.T @ data[:, sy_col])
        self.reset_smoothing()

    # ---------------------------------------------------------- predict
    def reset_smoothing(self):
        self._fx.reset()
        self._fy.reset()
        self._last_eye = None
        self._eye_outlier_streak = 0
        self._screen_anchor = None
        self._last_predict_time = None
        self._jump_candidates.clear()
        self._active_tile = None
        self._candidate_tile = None
        self._candidate_count = 0

    def predict(self, feat) -> Optional[Tuple[float, float]]:
        """Return stabilized (x, y) screen position, or None on blink/lost face."""
        if not self.calibrated or feat is None:
            return None

        # Anisotropic outlier gate in calibrated eye-feature units
        if self._last_eye is not None:
            zh = (feat.h - self._last_eye[0]) / max(float(self.sd[0]), 1e-4)
            zv = (feat.v - self._last_eye[1]) / max(float(self.sd[1]), 1e-4)
            if math.hypot(zh, zv) > settings.EYE_MAX_Z_JUMP and self._eye_outlier_streak < 2:
                self._eye_outlier_streak += 1
                return None
        self._eye_outlier_streak = 0
        self._last_eye = (feat.h, feat.v)

        head_x = getattr(feat, "head_x", 0.5)
        head_y = getattr(feat, "head_y", 0.5)
        eye_scale = getattr(feat, "eye_scale", 0.1)
        d = self._design(feat.h, feat.v, head_x, head_y, eye_scale)
        raw_x = float(np.clip(d @ self.coef_x, 0, self.screen_w - 1))
        raw_y = float(np.clip(d @ self.coef_y, 0, self.screen_h - 1))
        now = time.monotonic()

        # Screen-space jump confirmation for large teleports
        if self._screen_anchor is not None:
            dist = math.hypot(
                raw_x - self._screen_anchor[0], raw_y - self._screen_anchor[1]
            )
            if dist > settings.SCREEN_JUMP_PX:
                self._jump_candidates.append((raw_x, raw_y))
                if len(self._jump_candidates) < settings.JUMP_CONFIRM_FRAMES:
                    return self._screen_anchor
                cx = float(np.median([p[0] for p in self._jump_candidates]))
                cy = float(np.median([p[1] for p in self._jump_candidates]))
                spread = max(
                    math.hypot(p[0] - cx, p[1] - cy)
                    for p in self._jump_candidates
                )
                if spread > settings.SCREEN_JUMP_PX * 0.6:
                    return self._screen_anchor
                self._jump_candidates.clear()
                raw_x, raw_y = cx, cy
            else:
                self._jump_candidates.clear()

        sx = self._fx.filter(raw_x, now)
        sy = self._fy.filter(raw_y, now)

        dt = (
            max(now - self._last_predict_time, 1e-3)
            if self._last_predict_time is not None
            else 0.01
        )
        self._last_predict_time = now

        if self._screen_anchor is not None:
            dx = sx - self._screen_anchor[0]
            dy = sy - self._screen_anchor[1]
            step = math.hypot(dx, dy)
            if step < settings.FIXATION_RADIUS_PX:
                return self._screen_anchor
            max_step = settings.MAX_CURSOR_SPEED_PX_PER_SEC * dt
            if step > max_step:
                scale = max_step / step
                sx = self._screen_anchor[0] + dx * scale
                sy = self._screen_anchor[1] + dy * scale

        self._screen_anchor = (sx, sy)
        return self._screen_anchor

    # ----------------------------------------------------------- region
    def locate(
        self,
        point: Optional[Tuple[float, float]],
        regions: Dict[str, Region],
    ) -> Optional[str]:
        """Return the id of the GUI region containing point, with sticky hysteresis."""
        if point is None:
            self._candidate_tile = None
            self._candidate_count = 0
            return None

        x, y = point
        raw_tile: Optional[str] = None
        for rid, (x1, y1, x2, y2) in regions.items():
            if x1 <= x <= x2 and y1 <= y <= y2:
                raw_tile = rid
                break

        if raw_tile == self._active_tile:
            self._candidate_tile = None
            self._candidate_count = 0
            return self._active_tile

        if self._active_tile is not None and self._active_tile in regions:
            x1, y1, x2, y2 = regions[self._active_tile]
            m = settings.TILE_EXIT_MARGIN_PX
            if (x1 - m) <= x <= (x2 + m) and (y1 - m) <= y <= (y2 + m) and raw_tile is None:
                return self._active_tile

        if raw_tile == self._candidate_tile:
            self._candidate_count += 1
        else:
            self._candidate_tile = raw_tile
            self._candidate_count = 1

        if self._candidate_count >= settings.TILE_SWITCH_CONFIRM_FRAMES:
            self._active_tile = raw_tile
            self._candidate_tile = None
            self._candidate_count = 0

        return self._active_tile

    # ------------------------------------------------------ persistence
    def save(self, path: str = settings.CALIBRATION_FILE):
        if not self.calibrated:
            return
        with open(path, "w") as f:
            json.dump(
                {
                    "screen": [self.screen_w, self.screen_h],
                    "mu": self.mu.tolist(),
                    "sd": self.sd.tolist(),
                    "coef_x": self.coef_x.tolist(),
                    "coef_y": self.coef_y.tolist(),
                },
                f,
            )

    def load(self, path: str = settings.CALIBRATION_FILE) -> bool:
        try:
            with open(path) as f:
                d = json.load(f)
            if d["screen"] != [self.screen_w, self.screen_h]:
                return False  # different screen size
            self.mu, self.sd = np.array(d["mu"]), np.array(d["sd"])
            self.coef_x, self.coef_y = np.array(d["coef_x"]), np.array(d["coef_y"])
            self.reset_smoothing()
            return True
        except (OSError, KeyError, ValueError):
            return False
