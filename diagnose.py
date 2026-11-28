"""Step-by-step self-test for akshiTales (no GUI).

Run:  python diagnose.py
It checks the camera, the face detector and iris tracking, saves a snapshot
(diagnose_snapshot.jpg) and tells you which stage fails.
"""
import sys
import time

print(f"Python {sys.version.split()[0]} on {sys.platform}")

import cv2
import numpy as np
import mediapipe as mp

print(f"OpenCV {cv2.__version__}, MediaPipe {mp.__version__}, NumPy {np.__version__}")

import settings
from eye_tracker import EyeTracker

print("\n[1/3] Opening camera and loading the face detector...")
tracker = EyeTracker()

print("\n[2/3] Reading frames for ~8 seconds. Look at the camera.")
seen, total, blink, last = 0, 0, 0, None
t0 = time.monotonic()
while time.monotonic() - t0 < 8:
    feat = tracker.read()
    total += 1
    if feat is not None:
        seen += 1
        last = feat
    elif tracker.status == "blink":
        blink += 1
    if settings.SHOW_CAMERA_PREVIEW:
        tracker.show_preview()

if tracker._frame is not None:
    cv2.imwrite("diagnose_snapshot.jpg", tracker._frame)
tracker.close()

print(f"\n[3/3] Result: {total} frames, {seen} with usable eyes, {blink} blinks")
print(f"      last status: {tracker.status}")
if last:
    print(f"      last iris reading: h={last.h:.3f}  v={last.v:+.3f}  openness={last.openness:.3f}")
if total == 0:
    print("FAIL: no frames were read - camera problem.")
elif seen == 0:
    print("FAIL: camera works but no face/eyes found. Open diagnose_snapshot.jpg:")
    print("      is the image black, upside-down, or is your face missing/too dark?")
else:
    print("OK: tracking works. If main.py still shows nothing, the problem is the window.")
