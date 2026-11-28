
"""Offline text-to-speech using pyttsx3 in a worker thread."""

import queue
import threading
import settings


class SpeechEngine:
    def __init__(self):
        self._queue = queue.Queue()
        self._ready = threading.Event()
        self._engine = None
        self._error = None
        self._stopping = False

        self._thread = threading.Thread(
            target=self._worker,
            daemon=True
        )
        self._thread.start()

        # Wait until the speech engine has initialized.
        self._ready.wait(timeout=10)

        if self._error:
            print(f"[speech] Initialization failed: {self._error}")
        elif self._engine is not None:
            print("[speech] Engine initialized successfully.")

    def _worker(self):
        try:
            import pyttsx3

            # Initialize inside the worker thread.
            engine = pyttsx3.init("sapi5")

            engine.setProperty("rate", settings.SPEECH_RATE)
            engine.setProperty("volume", settings.SPEECH_VOLUME)

            self._engine = engine

        except Exception as exc:
            self._error = exc
            print(f"[speech] Initialization error: {exc}")

        finally:
            self._ready.set()

        if self._engine is None:
            return

        while True:
            text = self._queue.get()

            if text is None:
                break

            try:
                print(f"[speech] Speaking: {text}")
                self._engine.say(text)
                self._engine.runAndWait()

            except Exception as exc:
                print(f"[speech] Playback error: {exc}")

        try:
            self._engine.stop()
        except Exception:
            pass

    def _drain(self):
        while True:
            try:
                self._queue.get_nowait()
            except queue.Empty:
                break

    def speak(self, text: str):
        text = text.strip()

        if not text or self._stopping:
            return

        if not self._ready.wait(timeout=10):
            print("[speech] Engine initialization timed out.")
            return

        if self._engine is None:
            print("[speech] Engine unavailable.")
            return

        self._drain()
        self._queue.put(text)

    def stop(self):
        if self._stopping:
            return

        self._drain()

        # Do not call engine.stop() from the GUI thread.
        # The worker thread owns the engine.
        self._queue.put("")

    def shutdown(self):
        if self._stopping:
            return

        self._stopping = True
        self._drain()
        self._queue.put(None)

        self._thread.join(timeout=3)
