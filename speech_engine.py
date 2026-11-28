
"""Offline text-to-speech using pyttsx3 and Windows SAPI5."""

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

        self._ready.wait(timeout=15)

        if self._engine is not None:
            print("[speech] Engine initialized successfully.")
        else:
            print(f"[speech] Engine unavailable: {self._error}")

    def _worker(self):
        import pythoncom

        com_initialized = False

        try:
            # Initialize COM in this worker thread.
            pythoncom.CoInitialize()
            com_initialized = True

            import pyttsx3

            engine = pyttsx3.init("sapi5")
            engine.setProperty("rate", settings.SPEECH_RATE)
            engine.setProperty("volume", settings.SPEECH_VOLUME)

            self._engine = engine

            print("[speech] SAPI5 engine ready.")

        except Exception as exc:
            self._error = exc
            print(f"[speech] Initialization error: {exc}")

        finally:
            self._ready.set()

        if self._engine is None:
            if com_initialized:
                pythoncom.CoUninitialize()
            return

        try:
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

        finally:
            try:
                self._engine.stop()
            except Exception:
                pass

            if com_initialized:
                pythoncom.CoUninitialize()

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

        if not self._ready.wait(timeout=15):
            print("[speech] Initialization timed out.")
            return

        if self._engine is None:
            print("[speech] Cannot speak: engine unavailable.")
            return

        self._drain()
        print(f"[speech] Queued: {text}")
        self._queue.put(text)

    def stop(self):
        if self._stopping:
            return

        self._drain()

    def shutdown(self):
        if self._stopping:
            return

        self._stopping = True
        self._drain()
        self._queue.put(None)
        self._thread.join(timeout=5)
