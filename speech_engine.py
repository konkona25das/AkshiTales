"""Offline text-to-speech with pyttsx3.

pyttsx3 blocks while speaking, so a worker thread owns the engine and the GUI
stays responsive. A new request replaces any request still waiting.
"""
import queue
import threading

import settings


class SpeechEngine:
    def __init__(self):
        self._queue: "queue.Queue[str | None]" = queue.Queue()
        self._engine = None
        self._thread = threading.Thread(target=self._worker, daemon=True)
        self._thread.start()

    def _worker(self):
        try:
            import pyttsx3
            engine = pyttsx3.init()
            engine.setProperty("rate", settings.SPEECH_RATE)
            engine.setProperty("volume", settings.SPEECH_VOLUME)
            self._engine = engine
        except Exception as exc:                       # no TTS backend available
            print(f"[speech] text-to-speech unavailable: {exc}")
            engine = None

        while True:
            text = self._queue.get()
            if text is None:
                break
            if engine is None:
                print(f"[speech] (would say) {text}")
                continue
            try:
                engine.say(text)
                engine.runAndWait()
            except Exception as exc:
                print(f"[speech] error: {exc}")

    def _drain(self):
        try:
            while True:
                self._queue.get_nowait()
        except queue.Empty:
            pass

    def speak(self, text: str):
        """Speak a word or sentence (replaces anything still queued)."""
        text = text.strip()
        if not text:
            return
        self._drain()
        self._queue.put(text)

    def stop(self):
        """Cancel queued speech and interrupt the current utterance."""
        self._drain()
        if self._engine is not None:
            try:
                self._engine.stop()
            except Exception:
                pass

    def shutdown(self):
        self.stop()
        self._queue.put(None)
