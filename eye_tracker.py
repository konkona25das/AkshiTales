"""Eye detection using MediaPipe Face Mesh + OpenCV.

Produces two roll-invariant numbers per frame:
    h - horizontal iris position inside the eye (0 = image-left corner, 1 = image-right corner)
    v - vertical iris offset from the eye's centre line (positive = looking down)
Both eyes are averaged. Blinks and lost faces return None.
"""
import sys
from dataclasses import dataclass
from typing import Optional

import cv2
import mediapipe as mp
import numpy as np

import settings

# Face Mesh landmark indices (refine_landmarks=True adds the iris points 468+).
# "left_corner"/"right_corner" are the corners as they appear in the image,
# so both eyes share the same axis direction and h/v can be averaged safely.
EYE_A = dict(left_corner=33, right_corner=133, upper=159, lower=145, iris=468)
EYE_B = dict(left_corner=362, right_corner=263, upper=386, lower=374, iris=473)


@dataclass
class EyeFeatures:
    h: float
    v: float
    openness: float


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


def _face_mesh_module():
    if hasattr(mp, "solutions"):
        return mp.solutions.face_mesh
    try:                                        # some builds hide it here
        from mediapipe.python.solutions import face_mesh
        return face_mesh
    except Exception:
        raise RuntimeError(
            "This MediaPipe version has no Face Mesh 'solutions' API. "
            'Install an older one:  pip install "mediapipe<0.10.20"'
        )


class EyeTracker:
    def __init__(self):
        self.cap = _open_camera()

        print("[tracker] loading MediaPipe face mesh...", flush=True)
        self.face_mesh = _face_mesh_module().FaceMesh(
            max_num_faces=1,
            refine_landmarks=True,
            min_detection_confidence=settings.MIN_DETECTION_CONFIDENCE,
            min_tracking_confidence=settings.MIN_TRACKING_CONFIDENCE,
        )
        self._frame = None
        self._status = ""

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
        rgb.flags.writeable = False
        result = self.face_mesh.process(rgb)

        self._frame = frame
        if not result.multi_face_landmarks:
            self._status = "no face"
            return None

        lm = result.multi_face_landmarks[0].landmark
        eyes = [self._eye_features(lm, EYE_A, w, h), self._eye_features(lm, EYE_B, w, h)]
        eyes = [e for e in eyes if e is not None]
        if not eyes:
            self._status = "no eyes"
            return None

        feat = EyeFeatures(
            h=float(np.mean([e.h for e in eyes])),
            v=float(np.mean([e.v for e in eyes])),
            openness=float(np.mean([e.openness for e in eyes])),
        )

        for idx in (EYE_A, EYE_B):
            p = lm[idx["iris"]]
            cv2.circle(frame, (int(p.x * w), int(p.y * h)), 3, (0, 255, 0), -1)

        if feat.openness < settings.BLINK_THRESHOLD:
            self._status = "blink"
            return None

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
        self.face_mesh.close()
        cv2.destroyAllWindows()
