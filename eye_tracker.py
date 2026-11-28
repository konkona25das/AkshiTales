"""Eye detection using MediaPipe + OpenCV.

Produces two roll-invariant numbers per frame:
    h - horizontal iris position inside the eye (0 = image-left corner, 1 = image-right corner)
    v - vertical iris offset from the eye's centre line (positive = looking down)
Both eyes are averaged. Blinks and lost faces return None.

Two MediaPipe back-ends are supported:
    * the modern Tasks API (FaceLandmarker) - works on current MediaPipe and
      new Python versions; downloads a ~4 MB model file on first run;
    * the legacy mp.solutions.face_mesh API - used automatically if present.
Both give the same 468 face landmarks + 10 iris landmarks.
"""
from collections import deque
from dataclasses import dataclass
import math
import os
import sys
import time
from typing import Optional
import urllib.request

import cv2
import mediapipe as mp
import numpy as np

import settings

# Face landmark indices (iris points 468+ exist in both back-ends).
# "left_corner"/"right_corner" are the corners as they appear in the image,
# so both eyes share the same axis direction and h/v can be averaged safely.
EYE_A = dict(left_corner=33, right_corner=133, upper=159, lower=145, iris=468)
EYE_B = dict(left_corner=362, right_corner=263, upper=386, lower=374, iris=473)

MODEL_URL = ("https://storage.googleapis.com/mediapipe-models/face_landmarker/"
             "face_landmarker/float16/1/face_landmarker.task")
MODEL_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                          "assets", "face_landmarker.task")


@dataclass
class EyeFeatures:
    h: float
    v: float
    openness: float
    head_x: float = 0.5
    head_y: float = 0.5
    eye_scale: float = 0.1


# ---------------------------------------------------------------- camera
def _open_camera():
    """Open the webcam. On Windows the default MSMF backend can hang for a
    minute or more, so DirectShow is tried first."""
    index = settings.CAMERA_INDEX
    backends = []
    if sys.platform.startswith("win"):
        backends.append(("DirectShow", cv2.CAP_DSHOW))
    backends.append(("default", cv2.CAP_ANY))

    for name, api in backends:
        print(f"[camera] opening camera {index} ({name} backend)...", flush=True)
        cap = cv2.VideoCapture(index, api)
        if cap.isOpened():
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, settings.FRAME_WIDTH)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, settings.FRAME_HEIGHT)
            ok, _ = cap.read()                  # warm-up / sanity check
            if ok:
                print("[camera] camera is working", flush=True)
                return cap
            print(f"[camera] opened but returned no frames ({name})", flush=True)
        cap.release()
    raise RuntimeError(
        f"Could not read from camera {index}. Close other apps using the camera "
        "(Zoom, Teams, browser tabs) or change CAMERA_INDEX in settings.py."
    )


# ------------------------------------------------------- landmark back-ends
class _LegacyDetector:
    """mp.solutions.face_mesh (older MediaPipe)."""

    def __init__(self):
        self._fm = mp.solutions.face_mesh.FaceMesh(
            max_num_faces=1,
            refine_landmarks=True,
            min_detection_confidence=settings.MIN_DETECTION_CONFIDENCE,
            min_tracking_confidence=settings.MIN_TRACKING_CONFIDENCE,
        )

    def detect(self, rgb):
        rgb.flags.writeable = False
        res = self._fm.process(rgb)
        return res.multi_face_landmarks[0].landmark if res.multi_face_landmarks else None

    def close(self):
        self._fm.close()


def _ensure_model() -> str:
    if os.path.exists(MODEL_PATH) and os.path.getsize(MODEL_PATH) > 1_000_000:
        return MODEL_PATH
    os.makedirs(os.path.dirname(MODEL_PATH), exist_ok=True)
    print("[tracker] downloading face landmark model (one time, ~4 MB)...", flush=True)
    tmp = MODEL_PATH + ".part"
    try:
        with urllib.request.urlopen(MODEL_URL, timeout=30) as resp, open(tmp, "wb") as out:
            total = int(resp.headers.get("Content-Length") or 0)
            done, last = 0, time.monotonic()
            while True:
                chunk = resp.read(1 << 16)
                if not chunk:
                    break
                out.write(chunk)
                done += len(chunk)
                if time.monotonic() - last > 1.0:
                    last = time.monotonic()
                    print(f"[tracker]   {done / 1e6:.1f} / {total / 1e6:.1f} MB", flush=True)
        os.replace(tmp, MODEL_PATH)
    except Exception as exc:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise RuntimeError(
            f"Could not download the face model ({exc}).\n"
            f"Download this file in your browser:\n  {MODEL_URL}\n"
            f"and save it as:\n  {MODEL_PATH}"
        )
    return MODEL_PATH


class _TasksDetector:
    """MediaPipe Tasks FaceLandmarker (current MediaPipe)."""

    def __init__(self):
        from mediapipe.tasks.python import BaseOptions
        from mediapipe.tasks.python import vision

        options = vision.FaceLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=_ensure_model()),
            running_mode=vision.RunningMode.VIDEO,
            num_faces=1,
            min_face_detection_confidence=settings.MIN_DETECTION_CONFIDENCE,
            min_face_presence_confidence=settings.MIN_DETECTION_CONFIDENCE,
            min_tracking_confidence=settings.MIN_TRACKING_CONFIDENCE,
        )
        self._lm = vision.FaceLandmarker.create_from_options(options)
        self._ts = 0

    def detect(self, rgb):
        image = mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(rgb))
        self._ts = max(self._ts + 1, int(time.monotonic() * 1000))   # must increase
        res = self._lm.detect_for_video(image, self._ts)
        return res.face_landmarks[0] if res.face_landmarks else None

    def close(self):
        self._lm.close()


def _make_detector():
    if hasattr(mp, "solutions"):
        print("[tracker] using MediaPipe legacy face mesh", flush=True)
        return _LegacyDetector()
    print("[tracker] using MediaPipe FaceLandmarker (Tasks API)", flush=True)
    return _TasksDetector()


# ----------------------------------------------------------------- tracker
class EyeTracker:
    def __init__(self):
        self.cap = _open_camera()
        print("[tracker] loading face detector...", flush=True)
        self.detector = _make_detector()
        print("[tracker] face detector ready", flush=True)
        self._frame = None
        self._status = ""
        self._open_buf = deque(maxlen=3)
        self._h_buf = deque(maxlen=settings.EYE_MEDIAN_WINDOW)
        self._v_buf = deque(maxlen=settings.EYE_MEDIAN_WINDOW)
        self._in_blink = False
        self._settle_left = 0

    @property
    def status(self) -> str:
        """Short human-readable tracking state ('no face', 'blink', ...)."""
        return self._status

    # ------------------------------------------------------------------
    @staticmethod
    def _eye_features(lm, idx, w, h) -> Optional[EyeFeatures]:
        def pt(i):
            p = lm[i]
            return np.array([p.x * w, p.y * h])

        left, right = pt(idx["left_corner"]), pt(idx["right_corner"])
        upper, lower, iris = pt(idx["upper"]), pt(idx["lower"]), pt(idx["iris"])

        axis = right - left
        width = float(np.linalg.norm(axis))
        if width < 1e-6:
            return None
        u = axis / width                      # unit vector along the eye
        n = np.array([-u[1], u[0]])           # perpendicular, points "down"
        mid = (left + right) / 2.0

        hh = float((iris - left) @ u) / width
        vv = float((iris - mid) @ n) / width
        openness = float(np.linalg.norm(upper - lower)) / width
        return EyeFeatures(hh, vv, openness)

    # ------------------------------------------------------------------
    def read(self) -> Optional[EyeFeatures]:
        """Grab one frame and return averaged eye features, or None."""
        ok, frame = self.cap.read()
        if not ok:
            self._status = "camera read failed"
            return None

        h, w = frame.shape[:2]
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        lm = self.detector.detect(rgb)

        self._frame = frame
        if lm is None:
            self._status = "no face"
            self._open_buf.clear()
            self._h_buf.clear()
            self._v_buf.clear()
            self._in_blink = False
            self._settle_left = 0
            return None
        if len(lm) <= EYE_B["iris"]:
            self._status = "no iris landmarks"
            return None

        eyes = [self._eye_features(lm, EYE_A, w, h), self._eye_features(lm, EYE_B, w, h)]
        eyes = [e for e in eyes if e is not None]
        if not eyes:
            self._status = "no eyes"
            return None

        raw_h = float(np.mean([e.h for e in eyes]))
        raw_v = float(np.mean([e.v for e in eyes]))
        raw_open = float(np.mean([e.openness for e in eyes]))

        p_left = lm[EYE_A["left_corner"]]
        p_right = lm[EYE_B["right_corner"]]
        head_x = float((p_left.x + p_right.x) * 0.5)
        head_y = float((p_left.y + p_right.y) * 0.5)
        eye_scale = float(math.hypot(p_right.x - p_left.x, p_right.y - p_left.y))

        for idx in (EYE_A, EYE_B):
            p = lm[idx["iris"]]
            cv2.circle(frame, (int(p.x * w), int(p.y * h)), 3, (0, 255, 0), -1)

        self._open_buf.append(raw_open)
        smooth_open = float(np.median(self._open_buf))
        if self._in_blink:
            if smooth_open >= settings.BLINK_THRESHOLD * settings.BLINK_HYSTERESIS:
                self._in_blink = False
                self._settle_left = settings.POST_BLINK_SETTLE_FRAMES
            else:
                self._status = "blink"
                return None
        elif smooth_open < settings.BLINK_THRESHOLD:
            self._in_blink = True
            self._status = "blink"
            return None

        if self._settle_left > 0:
            self._settle_left -= 1
            self._status = "settling"
            return None

        self._h_buf.append(raw_h)
        self._v_buf.append(raw_v)
        feat = EyeFeatures(
            h=float(np.median(self._h_buf)),
            v=float(np.median(self._v_buf)),
            openness=smooth_open,
            head_x=head_x,
            head_y=head_y,
            eye_scale=eye_scale,
        )

        self._status = f"h={feat.h:.2f} v={feat.v:+.2f}"
        return feat

    # ------------------------------------------------------------------
    def show_preview(self):
        """Display the debug camera window (call once per tick)."""
        if self._frame is None:
            return
        view = cv2.flip(self._frame, 1)
        cv2.putText(view, self._status, (10, 25), cv2.FONT_HERSHEY_SIMPLEX,
                    0.6, (0, 255, 255), 2)
        cv2.imshow("akshiTales - camera", view)
        cv2.waitKey(1)

    def close(self):
        self.cap.release()
        self.detector.close()
        cv2.destroyAllWindows() 
