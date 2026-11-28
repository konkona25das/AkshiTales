"""akshiTales - eye-tracking AAC communicator.

Loop:  look -> select (dwell) -> build sentence -> speak

Run:   python main.py              (reuses saved calibration if present)
       python main.py --recalibrate
Keys:  Esc = quit,  C = recalibrate (from the main screen)

The window opens immediately with a "Loading..." message; the heavy parts
(OpenCV, MediaPipe, camera, model download) load afterwards, and any error is
shown in the window as well as in the terminal.
"""
import argparse
import time
import tkinter as tk
import traceback

import settings

TICK_MS = 10


def format_sentence(words):
    """['I', 'Want', 'Water'] -> 'I want water'"""
    if not words:
        return ""
    text = " ".join(w if w == "I" else w.lower() for w in words)
    return text[0].upper() + text[1:]


class App:
    def __init__(self, force_calibration: bool, redownload_model: bool = False):
        self.force_calibration = force_calibration
        self.redownload_model = redownload_model
        self.words = []
        self.running = True
        self.calibration = None
        self._last_log = 0.0
        self.speech = self.tracker = self.mapper = self.gui = self.selection = None
        self._Calibration = None

        print("[main] creating window...", flush=True)
        self.root = tk.Tk()
        self.root.title(settings.WINDOW_TITLE)
        self.root.geometry("1100x700+80+60")
        self.root.configure(bg=settings.COLOR_BG)
        self.root.bind("<Escape>", lambda e: self.quit())
        self.root.protocol("WM_DELETE_WINDOW", self.quit)

        self.loading = tk.Label(
            self.root, bg=settings.COLOR_BG, fg=settings.COLOR_TEXT, justify="center",
            font=(settings.FONT_FAMILY, 20),
            text="Starting akshiTales...\n\nLoading camera and face detector.\n"
                 "The first run downloads a small model and can take a minute.")
        self.loading.pack(expand=True, fill="both")
        self._bring_to_front()
        self.root.update()
        print("[main] window is open, loading components...", flush=True)
        self.root.after(200, self._load)

    # ------------------------------------------------------------- startup
    def _bring_to_front(self):
        """Make sure the window is not hidden behind VS Code / the terminal."""
        self.root.lift()
        self.root.attributes("-topmost", True)
        self.root.after(800, lambda: self.root.attributes("-topmost", False))
        self.root.focus_force()

    def _status(self, text: str):
        print(f"[main] {text}", flush=True)
        if self.loading is not None:
            self.loading.config(text=text)
            self.root.update()

    def _load(self):
        try:
            self._status("Importing OpenCV and MediaPipe...")
            from calibration import Calibration
            from communication_gui import CommunicationGUI
            from eye_tracker import EyeTracker
            from gaze_mapper import GazeMapper
            from selection_handler import SelectionHandler
            from speech_engine import SpeechEngine
            self._Calibration = Calibration

            if self.redownload_model:
                import os
                import eye_tracker
                if os.path.exists(eye_tracker.MODEL_PATH):
                    os.remove(eye_tracker.MODEL_PATH)
                    print("[main] removed old face model, it will be downloaded again",
                          flush=True)

            self._status("Starting speech engine...")
            self.speech = SpeechEngine()

            self._status("Opening camera and loading face detector...\n"
                         "(first run downloads a ~4 MB model - see the terminal)")
            self.tracker = EyeTracker()

            self._status("Building the screen...")
            self.loading.destroy()
            self.loading = None
            if settings.FULLSCREEN:
                self.root.attributes("-fullscreen", True)
            self.root.update()

            self.mapper = GazeMapper(self.root.winfo_screenwidth(),
                                     self.root.winfo_screenheight())
            self.gui = CommunicationGUI(self.root, self.on_word, self.on_action)
            self.selection = SelectionHandler(self.gui.activate, self.gui.set_progress)
            self.root.bind("<c>", lambda e: self.start_calibration())
            self.root.update()
            self._bring_to_front()

            if self.force_calibration or not self.mapper.load():
                print("[main] starting calibration (Esc to skip)", flush=True)
                self.start_calibration()
            else:
                print("[main] loaded saved calibration", flush=True)
            print("[main] ready", flush=True)
            self.tick()
        except Exception as exc:                       # show the problem on screen
            traceback.print_exc()
            self._show_error(exc)

    def _show_error(self, exc: Exception):
        for child in self.root.winfo_children():
            child.destroy()
        tk.Label(self.root, bg=settings.COLOR_BG, fg="#c62828", justify="left",
                 wraplength=1000, font=(settings.FONT_FAMILY, 16),
                 text=f"akshiTales could not start.\n\n{type(exc).__name__}: {exc}\n\n"
                      "Details are in the terminal.  Press Esc to close."
                 ).pack(expand=True, fill="both", padx=30, pady=30)
        self.root.update()

    # ------------------------------------------------------- communication
    def _refresh_sentence(self):
        self.gui.set_sentence(format_sentence(self.words))

    def on_word(self, word: str):
        self.words.append(word)
        self._refresh_sentence()
        if settings.SPEAK_WORD_ON_SELECT:
            self.speech.speak(word)

    def on_action(self, action: str):
        if action == "Speak":
            self.speech.speak(format_sentence(self.words))
        elif action == "Delete":
            if self.words:
                self.words.pop()
            self._refresh_sentence()
        elif action == "Clear":
            self.words.clear()
            self.speech.stop()
            self._refresh_sentence()

    # ---------------------------------------------------------- calibration
    def start_calibration(self):
        if self.calibration is not None or self.gui is None:
            return
        self.selection.reset()
        self.gui.show_cursor(False)
        self.calibration = self._Calibration(self.root, self.mapper, self._calibration_done)

    def _calibration_done(self, ok: bool):
        self.calibration = None
        self.mapper.reset_smoothing()
        self.gui.show_cursor(True)
        if not ok and not self.mapper.calibrated:
            print("[main] calibration skipped - gaze selection disabled "
                  "(mouse clicks still work). Press C to calibrate.")
        self.root.focus_force()

    # ------------------------------------------------------------ main loop
    def tick(self):
        if not self.running:
            return
        try:
            self._tick_once()
        except Exception:
            traceback.print_exc()
        self.root.after(TICK_MS, self.tick)

    def _tick_once(self):
        feat = self.tracker.read()
        now = time.monotonic()
        if now - self._last_log > 2.0:                  # heartbeat in the terminal
            self._last_log = now
            mode = "calibrating" if self.calibration is not None else "running"
            print(f"[main] {mode} | tracker: {self.tracker.status or 'starting'}", flush=True)
        if settings.SHOW_CAMERA_PREVIEW:
            self.tracker.show_preview()

        if self.calibration is not None:
            self.calibration.update(feat, self.tracker.status)
        else:
            point = self.mapper.predict(feat)
            target = None
            if point is not None:
                self.gui.move_cursor(*point)
                target = self.mapper.locate(point, self.gui.regions())
            self.selection.update(target)

    def quit(self):
        if not self.running:
            return
        self.running = False
        if self.speech is not None:
            self.speech.shutdown()
        if self.tracker is not None:
            self.tracker.close()
        self.root.destroy()

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="akshiTales eye-tracking AAC")
    parser.add_argument("--recalibrate", action="store_true",
                        help="ignore saved calibration and calibrate again")
    parser.add_argument("--redownload-model", action="store_true",
                        help="delete the saved face model and download it again")
    args = parser.parse_args()
    App(force_calibration=args.recalibrate,
        redownload_model=args.redownload_model).run()

"""akshiTales - eye-tracking AAC communicator.

Loop:  look -> select (dwell) -> build sentence -> speak

Run:   python main.py              (reuses saved calibration if present)
       python main.py --recalibrate
Keys:  Esc = quit,  C = recalibrate (from the main screen)

The window opens immediately with a "Loading..." message; the heavy parts
(OpenCV, MediaPipe, camera, model download) load afterwards, and any error is
shown in the window as well as in the terminal.
"""
import argparse
import time
import tkinter as tk
import traceback

import settings

TICK_MS = 10


def format_sentence(words):
    """['I', 'Want', 'Water'] -> 'I want water'"""
    if not words:
        return ""
    text = " ".join(w if w == "I" else w.lower() for w in words)
    return text[0].upper() + text[1:]


class App:
    def __init__(self, force_calibration: bool, redownload_model: bool = False):
        self.force_calibration = force_calibration
        self.redownload_model = redownload_model
        self.words = []
        self.running = True
        self.calibration = None
        self._last_log = 0.0
        self.speech = self.tracker = self.mapper = self.gui = self.selection = None
        self._Calibration = None

        print("[main] creating window...", flush=True)
        self.root = tk.Tk()
        self.root.title(settings.WINDOW_TITLE)
        self.root.geometry("1100x700+80+60")
        self.root.configure(bg=settings.COLOR_BG)
        self.root.bind("<Escape>", lambda e: self.quit())
        self.root.protocol("WM_DELETE_WINDOW", self.quit)

        self.loading = tk.Label(
            self.root, bg=settings.COLOR_BG, fg=settings.COLOR_TEXT, justify="center",
            font=(settings.FONT_FAMILY, 20),
            text="Starting akshiTales...\n\nLoading camera and face detector.\n"
                 "The first run downloads a small model and can take a minute.")
        self.loading.pack(expand=True, fill="both")
        self._bring_to_front()
        self.root.update()
        print("[main] window is open, loading components...", flush=True)
        self.root.after(200, self._load)

    # ------------------------------------------------------------- startup
    def _bring_to_front(self):
        """Make sure the window is not hidden behind VS Code / the terminal."""
        self.root.lift()
        self.root.attributes("-topmost", True)
        self.root.after(800, lambda: self.root.attributes("-topmost", False))
        self.root.focus_force()

    def _status(self, text: str):
        print(f"[main] {text}", flush=True)
        if self.loading is not None:
            self.loading.config(text=text)
            self.root.update()

    def _load(self):
        try:
            self._status("Importing OpenCV and MediaPipe...")
            from calibration import Calibration
            from communication_gui import CommunicationGUI
            from eye_tracker import EyeTracker
            from gaze_mapper import GazeMapper
            from selection_handler import SelectionHandler
            from speech_engine import SpeechEngine
            self._Calibration = Calibration

            if self.redownload_model:
                import os
                import eye_tracker
                if os.path.exists(eye_tracker.MODEL_PATH):
                    os.remove(eye_tracker.MODEL_PATH)
                    print("[main] removed old face model, it will be downloaded again",
                          flush=True)

            self._status("Starting speech engine...")
            self.speech = SpeechEngine()

            self._status("Opening camera and loading face detector...\n"
                         "(first run downloads a ~4 MB model - see the terminal)")
            self.tracker = EyeTracker()

            self._status("Building the screen...")
            self.loading.destroy()
            self.loading = None
            if settings.FULLSCREEN:
                self.root.attributes("-fullscreen", True)
            self.root.update()

            self.mapper = GazeMapper(self.root.winfo_screenwidth(),
                                     self.root.winfo_screenheight())
            self.gui = CommunicationGUI(self.root, self.on_word, self.on_action)
            self.selection = SelectionHandler(self.gui.activate, self.gui.set_progress)
            self.root.bind("<c>", lambda e: self.start_calibration())
            self.root.update()
            self._bring_to_front()

            if self.force_calibration or not self.mapper.load():
                print("[main] starting calibration (Esc to skip)", flush=True)
                self.start_calibration()
            else:
                print("[main] loaded saved calibration", flush=True)
            print("[main] ready", flush=True)
            self.tick()
        except Exception as exc:                       # show the problem on screen
            traceback.print_exc()
            self._show_error(exc)

    def _show_error(self, exc: Exception):
        for child in self.root.winfo_children():
            child.destroy()
        tk.Label(self.root, bg=settings.COLOR_BG, fg="#c62828", justify="left",
                 wraplength=1000, font=(settings.FONT_FAMILY, 16),
                 text=f"akshiTales could not start.\n\n{type(exc).__name__}: {exc}\n\n"
                      "Details are in the terminal.  Press Esc to close."
                 ).pack(expand=True, fill="both", padx=30, pady=30)
        self.root.update()

    # ------------------------------------------------------- communication
    def _refresh_sentence(self):
        self.gui.set_sentence(format_sentence(self.words))

    def on_word(self, word: str):
        self.words.append(word)
        self._refresh_sentence()
        if settings.SPEAK_WORD_ON_SELECT:
            self.speech.speak(word)
  

    def on_action(self, action: str):
        if action == "Speak":
            self.speech.speak(format_sentence(self.words))
        elif action == "Delete":
            if self.words:
                self.words.pop()
            self._refresh_sentence()
        elif action == "Clear":
            self.words.clear()
            self.speech.stop()
            self._refresh_sentence()
    

    # ---------------------------------------------------------- calibration
    def start_calibration(self):
        if self.calibration is not None or self.gui is None:
            return
        self.selection.reset()
        self.gui.show_cursor(False)
        self.calibration = self._Calibration(self.root, self.mapper, self._calibration_done)

    def _calibration_done(self, ok: bool):
        self.calibration = None
        self.mapper.reset_smoothing()
        self.gui.show_cursor(True)
        if not ok and not self.mapper.calibrated:
            print("[main] calibration skipped - gaze selection disabled "
                  "(mouse clicks still work). Press C to calibrate.")
        self.root.focus_force()

    # ------------------------------------------------------------ main loop
    def tick(self):
        if not self.running:
            return
        try:
            self._tick_once()
        except Exception:
            traceback.print_exc()
        self.root.after(TICK_MS, self.tick)

    def _tick_once(self):
        feat = self.tracker.read()
        now = time.monotonic()
        if now - self._last_log > 2.0:                  # heartbeat in the terminal
            self._last_log = now
            mode = "calibrating" if self.calibration is not None else "running"
            print(f"[main] {mode} | tracker: {self.tracker.status or 'starting'}", flush=True)
        if settings.SHOW_CAMERA_PREVIEW:
            self.tracker.show_preview()

        if self.calibration is not None:
            self.calibration.update(feat, self.tracker.status)
        else:
            point = self.mapper.predict(feat)
            target = None
            if point is not None:
                self.gui.move_cursor(*point)
                target = self.mapper.locate(point, self.gui.regions())
            self.selection.update(target)

    def quit(self):
        if not self.running:
            return
        self.running = False
        if self.speech is not None:
            self.speech.shutdown()
        if self.tracker is not None:
            self.tracker.close()
        self.root.destroy()

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="akshiTales eye-tracking AAC")
    parser.add_argument("--recalibrate", action="store_true",
                        help="ignore saved calibration and calibrate again")
    parser.add_argument("--redownload-model", action="store_true",
                        help="delete the saved face model and download it again")
    args = parser.parse_args()
    App(force_calibration=args.recalibrate,
        redownload_model=args.redownload_model).run()
