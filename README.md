# akshiTales

An eye-tracking **AAC (Augmentative and Alternative Communication)** system.
A person who cannot speak looks at words on screen, holds their gaze to select
them, builds a sentence, and the computer speaks it aloud.

    look -> select (dwell) -> build sentence -> speak

Built with Tkinter (interface), MediaPipe + OpenCV (eye tracking) and pyttsx3
(offline speech). Only a normal webcam is required.

## Project structure

| File | Role |
|------|------|
| `main.py` | Main controller: runs the tick loop and connects every module |
| `eye_tracker.py` | Webcam + MediaPipe Face Mesh; returns iris position features (`h`, `v`), ignores blinks |
| `gaze_mapper.py` | Converts iris features to screen coordinates (polynomial fit + smoothing), finds the tile under the gaze |
| `calibration.py` | 9-point calibration screen |
| `communication_gui.py` | Word grid, sentence box, dwell-progress bars, gaze cursor |
| `selection_handler.py` | Dwell timer, blink tolerance, lock-after-select, cooldown |
| `speech_engine.py` | Offline text-to-speech on a worker thread |
| `settings.py` | All tunable values in one place |

## Install and run

```
pip install -r requirements.txt
python main.py                  # reuses saved calibration.json if present
python main.py --recalibrate    # force a fresh calibration
```

Keys: `Esc` quit, `C` recalibrate from the main screen.
Mouse clicks on tiles also work, which is handy for testing without a camera.

Note: `eye_tracker.py` works with both old and new MediaPipe. On current MediaPipe it uses the FaceLandmarker API and downloads a ~4 MB model to `assets/face_landmarker.task` on first run (needs internet once).

## How it works

1. **Eye tracking** - OpenCV captures frames; MediaPipe Face Mesh (with iris
   refinement) finds the eye corners, eyelids and iris. For each eye the iris
   position is measured along the eye's own axis, so the numbers do not change
   if the head tilts. Both eyes are averaged. Closed eyes return nothing.
2. **Gaze mapping** - during calibration the user looks at 9 dots. A
   second-order polynomial maps iris position to screen coordinates, and an
   exponential moving average smooths jitter.
3. **Selection** - the tile under the gaze fills a progress bar. Holding it for
   `DWELL_TIME` seconds selects it. Short blinks or tracking loss
   (`GRACE_TIME`) do not reset the dwell. After selecting, the tile is locked
   until the user looks elsewhere, and `COOLDOWN_TIME` prevents repeats.
4. **Speech** - each word can be spoken as chosen; **Speak** reads the whole
   sentence, **Delete** removes the last word, **Clear** empties the sentence.

## Tuning

Everything lives in `settings.py`:

- Gaze jumps around -> lower `SMOOTHING_ALPHA`
- Accidental selections -> raise `DWELL_TIME`
- Selecting feels slow -> lower `DWELL_TIME`
- Blinks counted as gaze loss -> adjust `BLINK_THRESHOLD`
- Wrong camera -> change `CAMERA_INDEX`
- Different vocabulary -> edit `WORD_GRID` and `ACTION_BUTTONS`
  (any grid size works; the layout adapts)

## Tips for good accuracy

- Even lighting on the face, no strong backlight.
- Keep the head fairly still and about 50-70 cm from the screen.
- Recalibrate (`C`) if the user or seating position changes.
- Webcam tracking is far less precise than dedicated eye trackers, so keep tiles large.

## Ideas for later

- Word prediction and phrase pages
- Per-user settings profiles
- Blink-to-confirm as an alternative to dwell
- Multi-language speech

## Home screen and computer-control mode (new)

After calibration you land on a home screen with four tiles (select by dwell):
**Communicate**, **Control Computer**, **Recalibrate**, **Quit**.
The communicator now has a **Menu** button to come back here.

**Control Computer** turns your eyes into a mouse:

- The real mouse cursor follows your gaze.
- A toolbar (bottom of the screen by default) holds the tools. It never takes
  focus, so Minimize / Maximize / Close act on the app you were just using.
- **Click, Double Click, Right Click, Scroll Up, Scroll Down** are modes. Pick
  one, then hold your gaze still anywhere on screen; a green ring fills and the
  action fires there. Double/Right Click are one-shot and return to Click.
  Scrolling repeats while you keep looking.
- **Minimize, Max / Restore, Close, Switch (Alt+Tab), Desktop, Back** act on
  windows. **Close** needs a second selection ("Sure? Close").
- **Pause** stops all gaze control so you can look around freely.
- **Move Bar** flips the toolbar between top and bottom.
- **Menu** returns to the home screen.

Windows is fully supported (no extra packages). macOS/Linux work best-effort and
need `pip install pyautogui`. Tunables are in the "computer control" block of
`settings.py` (`CONTROL_DWELL_TIME`, `CONTROL_FIXATION_RADIUS_PX`, ...).
New files: `mode_menu.py`, `control_mode.py`, `system_actions.py`.
