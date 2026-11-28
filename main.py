"""akshiTales - eye-tracking AAC communicator.

Loop:  look -> select (dwell) -> build sentence -> speak

Run:   python main.py              (reuses saved calibration if present)
       python main.py --recalibrate
Keys:  Esc = quit,  C = recalibrate (from the main screen)
"""
import argparse
import tkinter as tk

import settings
from calibration import Calibration
from communication_gui import CommunicationGUI
from eye_tracker import EyeTracker
from gaze_mapper import GazeMapper
from selection_handler import SelectionHandler
from speech_engine import SpeechEngine

TICK_MS = 10


def format_sentence(words):
    """['I', 'Want', 'Water'] -> 'I want water'"""
    if not words:
        return ""
    text = " ".join(w if w == "I" else w.lower() for w in words)
    return text[0].upper() + text[1:]


class App:
    def __init__(self, force_calibration: bool):
        self.root = tk.Tk()
        self.root.title(settings.WINDOW_TITLE)
        if settings.FULLSCREEN:
            self.root.attributes("-fullscreen", True)
        else:
            self.root.geometry("1100x700")

        self.words = []
        self.running = True
        self.calibration = None

        print("[main] starting akshiTales...", flush=True)
        self.speech = SpeechEngine()
        self.tracker = EyeTracker()
        self.mapper = GazeMapper(self.root.winfo_screenwidth(), self.root.winfo_screenheight())
        self.gui = CommunicationGUI(self.root, self.on_word, self.on_action)
        self.selection = SelectionHandler(self.gui.activate, self.gui.set_progress)

        self.root.bind("<Escape>", lambda e: self.quit())
        self.root.bind("<c>", lambda e: self.start_calibration())
        self.root.protocol("WM_DELETE_WINDOW", self.quit)
        self.root.update()

        if force_calibration or not self.mapper.load():
            print("[main] starting calibration (Esc to skip)", flush=True)
            self.start_calibration()
        else:
            print("[main] loaded saved calibration", flush=True)
        print("[main] ready", flush=True)
        self.tick()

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
        if self.calibration is not None:
            return
        self.selection.reset()
        self.gui.show_cursor(False)
        self.calibration = Calibration(self.root, self.mapper, self._calibration_done)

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
        feat = self.tracker.read()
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

        self.root.after(TICK_MS, self.tick)

    def quit(self):
        if not self.running:
            return
        self.running = False
        self.speech.shutdown()
        self.tracker.close()
        self.root.destroy()

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="akshiTales eye-tracking AAC")
    parser.add_argument("--recalibrate", action="store_true",
                        help="ignore saved calibration and calibrate again")
    args = parser.parse_args()
    App(force_calibration=args.recalibrate).run()
