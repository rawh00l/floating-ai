"""Win32 utilities for always-on-top pinning, global hotkeys, and system tray icon."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import threading
import winreg
from typing import Callable

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
shell32 = ctypes.WinDLL("shell32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)

# 64-bit safe Win32 pointer-sized types
LRESULT = ctypes.c_ssize_t
WPARAM = ctypes.c_size_t
LPARAM = ctypes.c_ssize_t

# Window positioning constants
HWND_TOPMOST = wintypes.HWND(-1)
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOACTIVATE = 0x0010
GA_ROOT = 2

# Extended window styles
GWL_EXSTYLE = -20
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_APPWINDOW = 0x00040000
WS_EX_TOPMOST = 0x00000008

# Hotkey modifiers & messages
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000
WM_HOTKEY = 0x0312
WM_QUIT = 0x0012
WM_DESTROY = 0x0002
WM_COMMAND = 0x0111
WM_LBUTTONUP = 0x0202
WM_RBUTTONUP = 0x0205
WM_USER = 0x0400
WM_TRAYICON = WM_USER + 20
WM_SHOW_EXISTING = WM_USER + 21
ERROR_ALREADY_EXISTS = 183
AUTOSTART_REG_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
AUTOSTART_VALUE_NAME = "FloatingGeminiAI"
MUTEX_NAME = r"Local\FloatingGeminiAI_SingleInstance"
TRAY_CLASS_NAME = "FloatingGeminiTrayClass"
TRAY_WINDOW_NAME = "FloatingGeminiTray"

# Tray constants
NIM_ADD = 0x00000000
NIM_DELETE = 0x00000002
NIF_MESSAGE = 0x00000001
NIF_ICON = 0x00000002
NIF_TIP = 0x00000004
TPM_RIGHTBUTTON = 0x0002
TPM_RETURNCMD = 0x0100
TPM_NONOTIFY = 0x0080
MF_STRING = 0x00000000
MF_SEPARATOR = 0x00000800
IDI_APPLICATION = 32512

# Argtypes / Restypes
user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
user32.GetAncestor.restype = wintypes.HWND

user32.SetWindowPos.argtypes = [
    wintypes.HWND,
    wintypes.HWND,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    wintypes.UINT,
]
user32.SetWindowPos.restype = wintypes.BOOL

user32.GetForegroundWindow.argtypes = []
user32.GetForegroundWindow.restype = wintypes.HWND

user32.SetForegroundWindow.argtypes = [wintypes.HWND]
user32.SetForegroundWindow.restype = wintypes.BOOL

user32.BringWindowToTop.argtypes = [wintypes.HWND]
user32.BringWindowToTop.restype = wintypes.BOOL

user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.GetWindowThreadProcessId.restype = wintypes.DWORD

user32.AttachThreadInput.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.BOOL]
user32.AttachThreadInput.restype = wintypes.BOOL

user32.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t

user32.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
user32.SetWindowLongPtrW.restype = ctypes.c_ssize_t

user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
user32.RegisterHotKey.restype = wintypes.BOOL

user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
user32.UnregisterHotKey.restype = wintypes.BOOL

user32.PostThreadMessageW.argtypes = [wintypes.DWORD, wintypes.UINT, WPARAM, LPARAM]
user32.PostThreadMessageW.restype = wintypes.BOOL

user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, WPARAM, LPARAM]
user32.PostMessageW.restype = wintypes.BOOL

user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, WPARAM, LPARAM]
user32.DefWindowProcW.restype = LRESULT

user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
user32.FindWindowW.restype = wintypes.HWND

kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
kernel32.CreateMutexW.restype = wintypes.HANDLE

kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.CloseHandle.restype = wintypes.BOOL

WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, WPARAM, LPARAM)

SPECIAL_KEYS = {
    "SPACE": 0x20,
    "TAB": 0x09,
    "ENTER": 0x0D,
    "RETURN": 0x0D,
    "ESC": 0x1B,
    "ESCAPE": 0x1B,
    "BACKSPACE": 0x08,
    "UP": 0x26,
    "DOWN": 0x28,
    "LEFT": 0x25,
    "RIGHT": 0x27,
    "INSERT": 0x2D,
    "DELETE": 0x2E,
    "HOME": 0x24,
    "END": 0x23,
    "PAGEUP": 0x21,
    "PAGEDOWN": 0x22,
    "`": 0xC0,
    "TILDE": 0xC0,
    "/": 0xBF,
    "SLASH": 0xBF,
}
for _i in range(1, 13):
    SPECIAL_KEYS[f"F{_i}"] = 0x6F + _i


def acquire_single_instance() -> wintypes.HANDLE | None:
    """Ensure only one instance runs; wake the existing instance if already running."""
    handle = kernel32.CreateMutexW(None, False, MUTEX_NAME)
    err = ctypes.get_last_error()
    if err == ERROR_ALREADY_EXISTS:
        if handle:
            kernel32.CloseHandle(handle)
        existing = user32.FindWindowW(TRAY_CLASS_NAME, TRAY_WINDOW_NAME)
        if existing:
            user32.PostMessageW(existing, WM_SHOW_EXISTING, 0, 0)
        return None
    return handle


def set_windows_autostart(enabled: bool, command: str) -> None:
    """Enable or disable automatic startup on Windows sign-in (current user)."""
    with winreg.OpenKey(
        winreg.HKEY_CURRENT_USER, AUTOSTART_REG_PATH, 0, winreg.KEY_SET_VALUE
    ) as key:
        if enabled:
            winreg.SetValueEx(key, AUTOSTART_VALUE_NAME, 0, winreg.REG_SZ, command)
        else:
            try:
                winreg.DeleteValue(key, AUTOSTART_VALUE_NAME)
            except FileNotFoundError:
                pass


def is_windows_autostart_enabled() -> bool:
    """Return True if the HKCU Run entry for FloatingGeminiAI exists."""
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, AUTOSTART_REG_PATH, 0, winreg.KEY_READ
        ) as key:
            winreg.QueryValueEx(key, AUTOSTART_VALUE_NAME)
            return True
    except FileNotFoundError:
        return False


def get_root_hwnd(tk_winfo_id: int) -> int:
    """Resolve the true top-level HWND for a Tkinter window."""
    hwnd = user32.GetAncestor(wintypes.HWND(tk_winfo_id), GA_ROOT)
    return int(hwnd) if hwnd else tk_winfo_id


def configure_tool_window(hwnd: int) -> None:
    """Hide from Alt+Tab/taskbar clutter while remaining a topmost floating window."""
    ex_style = user32.GetWindowLongPtrW(wintypes.HWND(hwnd), GWL_EXSTYLE)
    ex_style = (ex_style | WS_EX_TOOLWINDOW | WS_EX_TOPMOST) & ~WS_EX_APPWINDOW
    user32.SetWindowLongPtrW(wintypes.HWND(hwnd), GWL_EXSTYLE, ex_style)
    force_topmost(hwnd)


def force_topmost(hwnd: int) -> None:
    """Re-assert HWND_TOPMOST without stealing focus from the active application."""
    user32.SetWindowPos(
        wintypes.HWND(hwnd),
        HWND_TOPMOST,
        0,
        0,
        0,
        0,
        SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE,
    )


def focus_window(hwnd: int) -> None:
    """Bring the floating window to foreground reliably even from another app."""
    target = wintypes.HWND(hwnd)
    fg = user32.GetForegroundWindow()
    cur_tid = kernel32.GetCurrentThreadId()
    fg_tid = user32.GetWindowThreadProcessId(fg, None) if fg else 0
    attached = False
    if fg_tid and fg_tid != cur_tid:
        attached = bool(user32.AttachThreadInput(fg_tid, cur_tid, True))
    try:
        force_topmost(hwnd)
        user32.BringWindowToTop(target)
        user32.SetForegroundWindow(target)
    finally:
        if attached:
            user32.AttachThreadInput(fg_tid, cur_tid, False)


def parse_hotkey(shortcut: str) -> tuple[int, int]:
    """Parse a shortcut string like 'Ctrl+Alt+G' into (modifiers, vk_code)."""
    parts = [p.strip().upper() for p in shortcut.split("+") if p.strip()]
    if not parts:
        raise ValueError("Empty shortcut")

    mods = 0
    key_part = None
    for part in parts:
        if part in ("CTRL", "CONTROL"):
            mods |= MOD_CONTROL
        elif part == "ALT":
            mods |= MOD_ALT
        elif part == "SHIFT":
            mods |= MOD_SHIFT
        elif part in ("WIN", "WINDOWS", "META"):
            mods |= MOD_WIN
        else:
            key_part = part

    if not key_part:
        raise ValueError(f"Missing key in shortcut: {shortcut}")

    if key_part in SPECIAL_KEYS:
        vk = SPECIAL_KEYS[key_part]
    elif len(key_part) == 1 and ("A" <= key_part <= "Z" or "0" <= key_part <= "9"):
        vk = ord(key_part)
    else:
        raise ValueError(f"Unsupported key '{key_part}' in shortcut: {shortcut}")

    return mods, vk


class GlobalHotkeyListener:
    """Registers a system-wide Windows hotkey on a dedicated message-loop thread."""

    def __init__(self, shortcut: str, on_trigger: Callable[[], None]) -> None:
        self._shortcut = shortcut
        self._on_trigger = on_trigger
        self._thread: threading.Thread | None = None
        self._thread_id: int | None = None
        self._ready = threading.Event()
        self._error: str | None = None

    @property
    def error(self) -> str | None:
        return self._error

    def start(self) -> bool:
        """Start listening; returns True if hotkey registration succeeded."""
        self.stop()
        self._error = None
        self._ready.clear()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        self._ready.wait(timeout=2.0)
        return self._error is None

    def stop(self) -> None:
        """Unregister the hotkey and stop the background thread."""
        if self._thread_id is not None:
            user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=1.0)
        self._thread = None
        self._thread_id = None

    def _run(self) -> None:
        self._thread_id = int(kernel32.GetCurrentThreadId())
        try:
            mods, vk = parse_hotkey(self._shortcut)
        except ValueError as exc:
            self._error = str(exc)
            self._ready.set()
            return

        if not user32.RegisterHotKey(None, 1, mods | MOD_NOREPEAT, vk):
            err = ctypes.get_last_error()
            self._error = f"Could not register '{self._shortcut}' (WinError {err}). Try another shortcut."
            self._ready.set()
            return

        self._ready.set()
        msg = wintypes.MSG()
        try:
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                if msg.message == WM_HOTKEY and msg.wParam == 1:
                    self._on_trigger()
        finally:
            user32.UnregisterHotKey(None, 1)


class WNDCLASSEXW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.UINT),
        ("style", wintypes.UINT),
        ("lpfnWndProc", WNDPROC),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", wintypes.HINSTANCE),
        ("hIcon", wintypes.HICON),
        ("hCursor", wintypes.HANDLE),
        ("hbrBackground", wintypes.HBRUSH),
        ("lpszMenuName", wintypes.LPCWSTR),
        ("lpszClassName", wintypes.LPCWSTR),
        ("hIconSm", wintypes.HICON),
    ]


class NOTIFYICONDATAW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("hWnd", wintypes.HWND),
        ("uID", wintypes.UINT),
        ("uFlags", wintypes.UINT),
        ("uCallbackMessage", wintypes.UINT),
        ("hIcon", wintypes.HICON),
        ("szTip", wintypes.WCHAR * 128),
        ("dwState", wintypes.DWORD),
        ("dwStateMask", wintypes.DWORD),
        ("szInfo", wintypes.WCHAR * 256),
        ("uVersion", wintypes.UINT),
        ("szInfoTitle", wintypes.WCHAR * 64),
        ("dwInfoFlags", wintypes.DWORD),
        ("guidItem", ctypes.c_byte * 16),
        ("hBalloonIcon", wintypes.HICON),
    ]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD),
        ("biWidth", wintypes.LONG),
        ("biHeight", wintypes.LONG),
        ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD),
        ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD),
        ("biXPelsPerMeter", wintypes.LONG),
        ("biYPelsPerMeter", wintypes.LONG),
        ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]


class ICONINFO(ctypes.Structure):
    _fields_ = [
        ("fIcon", wintypes.BOOL),
        ("xHotspot", wintypes.DWORD),
        ("yHotspot", wintypes.DWORD),
        ("hbmMask", wintypes.HBITMAP),
        ("hbmColor", wintypes.HBITMAP),
    ]


def _create_tray_icon_handle() -> wintypes.HICON:
    """Create a crisp 16x16 indigo circle icon in memory without external files."""
    size = 16
    pixels = (ctypes.c_uint32 * (size * size))()
    center = 7.5
    for y in range(size):
        for x in range(size):
            dx = x - center
            dy = y - center
            dist_sq = dx * dx + dy * dy
            if dist_sq <= 42.0:
                # Indigo/sky circle (BGRA in 32-bit DIB)
                if dist_sq <= 10.0:
                    pixels[y * size + x] = 0xFFE8F4FF  # bright core
                else:
                    pixels[y * size + x] = 0xFF6366F1  # indigo ring
            else:
                pixels[y * size + x] = 0x00000000

    bmi = BITMAPINFOHEADER()
    bmi.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    bmi.biWidth = size
    bmi.biHeight = -size
    bmi.biPlanes = 1
    bmi.biBitCount = 32
    bmi.biCompression = 0

    hdc = user32.GetDC(None)
    bits_ptr = ctypes.c_void_p()
    hbm_color = gdi32.CreateDIBSection(
        hdc, ctypes.byref(bmi), 0, ctypes.byref(bits_ptr), None, 0
    )
    user32.ReleaseDC(None, hdc)
    if not hbm_color:
        return user32.LoadIconW(None, IDI_APPLICATION)

    ctypes.memmove(bits_ptr, pixels, ctypes.sizeof(pixels))
    hbm_mask = gdi32.CreateBitmap(size, size, 1, 1, None)

    icon_info = ICONINFO()
    icon_info.fIcon = True
    icon_info.hbmMask = hbm_mask
    icon_info.hbmColor = hbm_color
    hicon = user32.CreateIconIndirect(ctypes.byref(icon_info))

    gdi32.DeleteObject(hbm_color)
    gdi32.DeleteObject(hbm_mask)
    return hicon if hicon else user32.LoadIconW(None, IDI_APPLICATION)


class TrayIcon:
    """System tray icon so the user can restore, reset opacity, or quit anytime."""

    CMD_TOGGLE = 1001
    CMD_RESET_OPACITY = 1002
    CMD_QUIT = 1003

    def __init__(
        self,
        tooltip: str,
        on_toggle: Callable[[], None],
        on_show: Callable[[], None],
        on_reset_opacity: Callable[[], None],
        on_quit: Callable[[], None],
    ) -> None:
        self._tooltip = tooltip[:127]
        self._on_toggle = on_toggle
        self._on_show = on_show
        self._on_reset_opacity = on_reset_opacity
        self._on_quit = on_quit
        self._hwnd: wintypes.HWND | None = None
        self._thread: threading.Thread | None = None
        self._wndproc_ref: WNDPROC | None = None
        self._hicon: wintypes.HICON | None = None

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        if self._hwnd:
            user32.PostMessageW(self._hwnd, WM_DESTROY, 0, 0)
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.0)

    def _run(self) -> None:
        hinst = kernel32.GetModuleHandleW(None)
        class_name = TRAY_CLASS_NAME

        def wndproc(hwnd, msg, wparam, lparam):
            if msg == WM_TRAYICON:
                if lparam == WM_LBUTTONUP:
                    self._on_toggle()
                elif lparam == WM_RBUTTONUP:
                    self._show_menu(hwnd)
                return 0
            if msg == WM_SHOW_EXISTING:
                self._on_show()
                return 0
            if msg == WM_DESTROY:
                self._remove_icon(hwnd)
                user32.PostQuitMessage(0)
                return 0
            return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

        self._wndproc_ref = WNDPROC(wndproc)
        wc = WNDCLASSEXW()
        wc.cbSize = ctypes.sizeof(WNDCLASSEXW)
        wc.lpfnWndProc = self._wndproc_ref
        wc.hInstance = hinst
        wc.lpszClassName = class_name
        user32.RegisterClassExW(ctypes.byref(wc))

        self._hwnd = user32.CreateWindowExW(
            0, class_name, TRAY_WINDOW_NAME, 0, 0, 0, 0, 0, None, None, hinst, None
        )
        if not self._hwnd:
            return

        self._hicon = _create_tray_icon_handle()
        nid = NOTIFYICONDATAW()
        nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
        nid.hWnd = self._hwnd
        nid.uID = 1
        nid.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
        nid.uCallbackMessage = WM_TRAYICON
        nid.hIcon = self._hicon
        nid.szTip = self._tooltip
        shell32.Shell_NotifyIconW(NIM_ADD, ctypes.byref(nid))

        msg = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))

    def _remove_icon(self, hwnd: wintypes.HWND) -> None:
        nid = NOTIFYICONDATAW()
        nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
        nid.hWnd = hwnd
        nid.uID = 1
        shell32.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(nid))
        if self._hicon:
            user32.DestroyIcon(self._hicon)
            self._hicon = None

    def _show_menu(self, hwnd: wintypes.HWND) -> None:
        menu = user32.CreatePopupMenu()
        user32.AppendMenuW(menu, MF_STRING, self.CMD_TOGGLE, "Show / Hide")
        user32.AppendMenuW(menu, MF_STRING, self.CMD_RESET_OPACITY, "Reset Transparency (10%)")
        user32.AppendMenuW(menu, MF_SEPARATOR, 0, None)
        user32.AppendMenuW(menu, MF_STRING, self.CMD_QUIT, "Quit")

        pt = wintypes.POINT()
        user32.GetCursorPos(ctypes.byref(pt))
        user32.SetForegroundWindow(hwnd)
        cmd = user32.TrackPopupMenu(
            menu,
            TPM_RIGHTBUTTON | TPM_RETURNCMD | TPM_NONOTIFY,
            pt.x,
            pt.y,
            0,
            hwnd,
            None,
        )
        user32.DestroyMenu(menu)

        if cmd == self.CMD_TOGGLE:
            self._on_toggle()
        elif cmd == self.CMD_RESET_OPACITY:
            self._on_reset_opacity()
        elif cmd == self.CMD_QUIT:
            self._on_quit()
