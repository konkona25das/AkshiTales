import os
import queue
import subprocess
import sys
import threading

import settings

IS_WINDOWS = sys.platform.startswith("win")


class SpeechEngine:
    def __init__(self):
        self._queue: "queue.Queue[str | None]" = queue.Queue()
        self._engine = None                
        self._proc = None                  
        self._lock = threading.Lock()
        self._killed = False                
        self._stopping = False

        cfg = getattr(settings, "SPEECH_BACKEND", "auto")
        self._auto = cfg == "auto"
        if self._auto:
            self._backend = "powershell" if IS_WINDOWS else "pyttsx3"
        else:
            self._backend = cfg
        if self._backend == "powershell" and not IS_WINDOWS:
            print("[speech] 'powershell' backend is Windows-only, using pyttsx3")
            self._backend = "pyttsx3"
        print(f"[speech] backend: {self._backend}", flush=True)

        self._thread = threading.Thread(target=self._worker, daemon=True)
        self._thread.start()
    def _ps_command(self):
        rate = max(-10, min(10, round((settings.SPEECH_RATE - 170) / 20)))
        volume = max(0, min(100, int(settings.SPEECH_VOLUME * 100)))
        script = (
            "Add-Type -AssemblyName System.Speech; "
            "[Console]::InputEncoding = New-Object System.Text.UTF8Encoding($false); "
            "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
            f"$s.Rate = {rate}; $s.Volume = {volume}; "
            "while (($l = [Console]::In.ReadLine()) -ne $null) { "
            "if ($l.Trim().Length -gt 0) { $s.Speak($l) }; "
            "[Console]::Out.WriteLine('done'); [Console]::Out.Flush() }"
        )
        return ["powershell", "-NoProfile", "-NonInteractive", "-Command", script]

    def _ps_ensure(self):
        with self._lock:
            if self._proc is not None and self._proc.poll() is None:
                return self._proc
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            self._proc = subprocess.Popen(
                self._ps_command(), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL, text=True, encoding="utf-8", bufsize=1,
                creationflags=flags)
            self._killed = False
            return self._proc

    def _say_powershell(self, text: str):
        proc = self._ps_ensure()
        text = " ".join(text.split())            
        try:
            proc.stdin.write(text + "\n")
            proc.stdin.flush()
            reply = proc.stdout.readline()     
        except (OSError, ValueError):
            reply = ""
        if reply == "":                          
            with self._lock:
                if self._proc is proc:
                    self._proc = None
            if not self._killed:
                raise RuntimeError("the PowerShell voice process ended unexpectedly")

    def _say_pyttsx3(self, text: str):
        import pyttsx3
        engine = pyttsx3.init("sapi5") if IS_WINDOWS else pyttsx3.init()
        self._engine = engine
        try:
            engine.setProperty("rate", settings.SPEECH_RATE)
            engine.setProperty("volume", settings.SPEECH_VOLUME)
            engine.say(text)
            engine.runAndWait()
        finally:
            try:
                engine.stop()
            except Exception:
                pass
            self._engine = None
            del engine

    def _say(self, text: str):
        if self._backend == "powershell":
            self._say_powershell(text)
        else:
            self._say_pyttsx3(text)

    def _worker(self):
        pythoncom = None
        if IS_WINDOWS:                
            try:
                import pythoncom
                pythoncom.CoInitialize()
            except Exception:
                pythoncom = None
        try:
            if self._backend == "powershell":
                try:
                    self._ps_ensure()       
                except Exception as exc:
                    self._fallback(exc)
            self._loop()
        finally:
            if pythoncom is not None:
                pythoncom.CoUninitialize()

    def _fallback(self, exc) -> bool:
        print(f"[speech] {self._backend} failed: {type(exc).__name__}: {exc}", flush=True)
        if self._auto and self._backend == "powershell":
            print("[speech] switching to pyttsx3", flush=True)
            self._backend = "pyttsx3"
            return True
        return False

    def _loop(self):
        while True:
            text = self._queue.get()
            if text is None:
                break
            try:
                print(f"[speech] speaking ({self._backend}): {text}", flush=True)
                self._say(text)
                print("[speech] finished", flush=True)
            except Exception as exc:
                if self._fallback(exc):
                    try:
                        self._say(text)
                        continue
                    except Exception as exc2:
                        print(f"[speech] pyttsx3 failed too: {exc2}", flush=True)
                print(f"[speech] (would say) {text}", flush=True)

    def _drain(self):
        try:
            while True:
                self._queue.get_nowait()
        except queue.Empty:
            pass
    def speak(self, text: str):
        """Speak a word or sentence (replaces anything still queued)."""
        text = text.strip()
        if not text or self._stopping:
            return
        self._drain()
        print(f"[speech] queued: {text}", flush=True)
        self._queue.put(text)

    def stop(self):
        """Cancel queued speech and interrupt the current utterance."""
        self._drain()
        with self._lock:
            proc, self._proc = self._proc, None
            if proc is not None:
                self._killed = True
        if proc is not None:
            try:
                proc.kill()
            except Exception:
                pass
        engine = self._engine
        if engine is not None:
            try:
                engine.stop()
            except Exception:
                pass

    def shutdown(self):
        if self._stopping:
            return
        self._stopping = True
        self.stop()
        self._queue.put(None)
        self._thread.join(timeout=3)


if __name__ == "__main__":
    import time
    print("Speech self-test - turn your volume up and listen.")
    eng = SpeechEngine()
    for phrase in ("Hello, this is akshi tales.", "I want water", "Help", "Yes"):
        print(f"requesting: {phrase!r}", flush=True)
        eng.speak(phrase)
        time.sleep(4)
    eng.shutdown()
    print("Done. If you heard all four phrases, speech works.")
