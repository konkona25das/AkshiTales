"""Operating-system actions used by computer-control mode.

Windows: implemented with ctypes only (no extra packages). Coordinates stay
consistent with Tkinter because both live in the same DPI context.
macOS / Linux: best effort through pyautogui (pip install pyautogui).

Everything that touches a *window* (minimize, maximize, close) acts on the
current foreground window - the control toolbar never takes focus, so that is
the application the user was last working in.
"""
import os
import sys
import time

IS_WIN = sys.platform.startswith("win")
IS_MAC = sys.platform == "darwin"

if IS_WIN:
    import ctypes
    from ctypes import wintypes

    _u = ctypes.windll.user32
    _u.GetForegroundWindow.restype = wintypes.HWND
    _u.GetParent.restype = wintypes.HWND
    _u.GetParent.argtypes = [wintypes.HWND]
    _u.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    _u.IsZoomed.argtypes = [wintypes.HWND]
    _u.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    _u.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    _u.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    _u.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
    _u.GetWindowLongW.restype = ctypes.c_long
    _u.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long]
    _u.mouse_event.argtypes = [wintypes.DWORD] * 4 + [ctypes.c_size_t]
    _u.keybd_event.argtypes = [wintypes.BYTE, wintypes.BYTE, wintypes.DWORD, ctypes.c_size_t]

SW_MAXIMIZE, SW_MINIMIZE, SW_RESTORE = 3, 6, 9
WM_CLOSE = 0x0010
GWL_EXSTYLE = -20
WS_EX_TRANSPARENT, WS_EX_TOOLWINDOW, WS_EX_NOACTIVATE = 0x20, 0x80, 0x08000000
MOUSEEVENTF = {"left": (0x0002, 0x0004), "right": (0x0008, 0x0010)}
MOUSEEVENTF_WHEEL = 0x0800
VK = {"alt": 0x12, "tab": 0x09, "win": 0x5B, "d": 0x44, "left": 0x25}
_PROTECTED_CLASSES = {"Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"}

# pyautogui hotkeys for non-Windows systems (best effort)
_HOTKEYS = {
    "mac":   {"minimize": ("command", "m"), "maximize": ("ctrl", "command", "f"),
              "close": ("command", "w"), "switch": ("command", "tab"),
              "desktop": ("fn", "f11"), "back": ("command", "[")},
    "linux": {"minimize": ("super", "h"), "maximize": ("super", "up"),
              "close": ("alt", "f4"), "switch": ("alt", "tab"),
              "desktop": ("super", "d"), "back": ("alt", "left")},
}


def _style_window(win, extra_style: int):
    """Add extended window styles to a Tk toplevel (Windows only)."""
    if not IS_WIN:
        return
    win.update_idletasks()
    handles = {win.winfo_id()}
    parent = _u.GetParent(win.winfo_id())
    if parent:
        handles.add(parent)
    for h in handles:
        style = _u.GetWindowLongW(h, GWL_EXSTYLE)
        _u.SetWindowLongW(h, GWL_EXSTYLE, style | extra_style)


def make_noactivate(win):
    """Clicks/gaze on this window never steal focus from the user's app."""
    _style_window(win, WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW)


def make_clickthrough(win):
    """Mouse clicks pass straight through this window."""
    _style_window(win, WS_EX_TRANSPARENT | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW)


class SystemActions:
    def __init__(self):
        self._pg = None
        if not IS_WIN:
            try:
                import pyautogui
            except ImportError:
                raise RuntimeError("Computer control on this system needs pyautogui: "
                                   "pip install pyautogui")
            pyautogui.FAILSAFE = False      # gaze in a corner must not abort
            pyautogui.PAUSE = 0
            self._pg = pyautogui
            self._keys = _HOTKEYS["mac" if IS_MAC else "linux"]

    # ------------------------------------------------------------- mouse
    def move(self, x: float, y: float):
        if IS_WIN:
            _u.SetCursorPos(int(x), int(y))
        else:
            self._pg.moveTo(int(x), int(y), _pause=False)

    def click(self, x: float, y: float, button: str = "left", double: bool = False):
        self.move(x, y)
        for i in range(2 if double else 1):
            if IS_WIN:
                down, up = MOUSEEVENTF[button]
                _u.mouse_event(down, 0, 0, 0, 0)
                time.sleep(0.02)
                _u.mouse_event(up, 0, 0, 0, 0)
            else:
                self._pg.click(button=button, _pause=False)
            if double and i == 0:
                time.sleep(0.06)

    def scroll(self, notches: int):
        """Positive = scroll up, negative = scroll down."""
        if IS_WIN:
            _u.mouse_event(MOUSEEVENTF_WHEEL, 0, 0, (notches * 120) & 0xFFFFFFFF, 0)
        else:
            self._pg.scroll(notches * 3, _pause=False)

    # ----------------------------------------------------------- hotkeys
    def _win_hotkey(self, *names):
        codes = [VK[n] for n in names]
        for c in codes:
            _u.keybd_event(c, 0, 0, 0)
        for c in reversed(codes):
            _u.keybd_event(c, 0, 2, 0)

    def _hotkey(self, action: str, win_keys):
        if IS_WIN:
            self._win_hotkey(*win_keys)
        else:
            self._pg.hotkey(*self._keys[action])

    def switch_window(self):
        self._hotkey("switch", ("alt", "tab"))

    def show_desktop(self):
        self._hotkey("desktop", ("win", "d"))

    def back(self):
        self._hotkey("back", ("alt", "left"))

    # ----------------------------------------------------------- windows
    def _target_window(self):
        """Foreground window, unless it is ours or part of the desktop shell."""
        hwnd = _u.GetForegroundWindow()
        if not hwnd:
            return None
        pid = wintypes.DWORD()
        _u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value == os.getpid():
            return None
        buf = ctypes.create_unicode_buffer(256)
        _u.GetClassNameW(hwnd, buf, 256)
        if buf.value in _PROTECTED_CLASSES:
            return None
        return hwnd

    def minimize(self):
        if IS_WIN:
            hwnd = self._target_window()
            if hwnd:
                _u.ShowWindow(hwnd, SW_MINIMIZE)
        else:
            self._hotkey("minimize", ())

    def toggle_maximize(self):
        if IS_WIN:
            hwnd = self._target_window()
            if hwnd:
                _u.ShowWindow(hwnd, SW_RESTORE if _u.IsZoomed(hwnd) else SW_MAXIMIZE)
        else:
            self._hotkey("maximize", ())

    def close_window(self):
        if IS_WIN:
            hwnd = self._target_window()
            if hwnd:
                _u.PostMessageW(hwnd, WM_CLOSE, 0, 0)   # polite close, apps can ask to save
        else:
            self._hotkey("close", ())
