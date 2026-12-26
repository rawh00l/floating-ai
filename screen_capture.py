"""Zero-dependency Windows screen & region capture with PNG encoding and change detection."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import struct
import zlib

user32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)

SRCCOPY = 0x00CC0020
DIB_RGB_COLORS = 0
MONITOR_DEFAULTTONEAREST = 2
SM_XVIRTUALSCREEN = 76
SM_YVIRTUALSCREEN = 77
SM_CXVIRTUALSCREEN = 78
SM_CYVIRTUALSCREEN = 79


class MONITORINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", wintypes.RECT),
        ("rcWork", wintypes.RECT),
        ("dwFlags", wintypes.DWORD),
    ]


user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
user32.MonitorFromWindow.restype = wintypes.HMONITOR
user32.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.POINTER(MONITORINFO)]
user32.GetMonitorInfoW.restype = wintypes.BOOL


def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + chunk_type + data + struct.pack(">I", crc)


def _encode_png(rgb_bytes: bytes, width: int, height: int) -> bytes:
    """Encode tight RGB24 buffer into a valid PNG image."""
    stride = width * 3
    raw_rows = b"".join(
        b"\x00" + rgb_bytes[y * stride : (y + 1) * stride] for y in range(height)
    )
    compressed = zlib.compress(raw_rows, level=6)
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", compressed)
        + _png_chunk(b"IEND", b"")
    )


def get_monitor_rect(hwnd: int | None = None) -> tuple[int, int, int, int]:
    """Return (x, y, width, height) for the monitor containing hwnd, or primary screen."""
    if hwnd:
        hmon = user32.MonitorFromWindow(wintypes.HWND(hwnd), MONITOR_DEFAULTTONEAREST)
        if hmon:
            info = MONITORINFO()
            info.cbSize = ctypes.sizeof(MONITORINFO)
            if user32.GetMonitorInfoW(hmon, ctypes.byref(info)):
                r = info.rcMonitor
                w = r.right - r.left
                h = r.bottom - r.top
                if w > 0 and h > 0:
                    return int(r.left), int(r.top), int(w), int(h)
    w = int(user32.GetSystemMetrics(0))
    h = int(user32.GetSystemMetrics(1))
    return 0, 0, w, h


def get_virtual_screen_rect() -> tuple[int, int, int, int]:
    """Return (x, y, width, height) spanning all connected monitors."""
    vx = int(user32.GetSystemMetrics(SM_XVIRTUALSCREEN))
    vy = int(user32.GetSystemMetrics(SM_YVIRTUALSCREEN))
    vw = int(user32.GetSystemMetrics(SM_CXVIRTUALSCREEN))
    vh = int(user32.GetSystemMetrics(SM_CYVIRTUALSCREEN))
    if vw > 0 and vh > 0:
        return vx, vy, vw, vh
    return get_monitor_rect(None)


def _grab_bgra(x: int, y: int, width: int, height: int) -> bytes:
    """Capture a screen rectangle as top-down 32-bit BGRA bytes."""
    if width <= 0 or height <= 0:
        raise RuntimeError("Invalid screen dimensions for capture.")

    hdc_screen = user32.GetDC(None)
    if not hdc_screen:
        raise RuntimeError("Could not acquire screen DC.")

    hdc_mem = None
    hbm = None
    old_obj = None
    try:
        hdc_mem = gdi32.CreateCompatibleDC(hdc_screen)
        hbm = gdi32.CreateCompatibleBitmap(hdc_screen, width, height)
        if not hdc_mem or not hbm:
            raise RuntimeError("Failed to create compatible bitmap for screen capture.")

        old_obj = gdi32.SelectObject(hdc_mem, hbm)
        if not gdi32.BitBlt(hdc_mem, 0, 0, width, height, hdc_screen, x, y, SRCCOPY):
            raise RuntimeError("BitBlt screen capture failed.")

        bmi = struct.pack(
            "<IiiHHIIiiII",
            40,
            width,
            -height,
            1,
            32,
            0,
            width * height * 4,
            0,
            0,
            0,
            0,
        )
        buf = ctypes.create_string_buffer(width * height * 4)
        rows_copied = gdi32.GetDIBits(hdc_mem, hbm, 0, height, buf, bmi, DIB_RGB_COLORS)
        if rows_copied == 0:
            raise RuntimeError("GetDIBits failed during screen capture.")
        return buf.raw
    finally:
        if hdc_mem and old_obj:
            gdi32.SelectObject(hdc_mem, old_obj)
        if hbm:
            gdi32.DeleteObject(hbm)
        if hdc_mem:
            gdi32.DeleteDC(hdc_mem)
        user32.ReleaseDC(None, hdc_screen)


def capture_region_png(x: int, y: int, width: int, height: int) -> bytes:
    """Capture a specific screen rectangle to PNG bytes."""
    bgra = _grab_bgra(x, y, width, height)
    rgb = bytearray(width * height * 3)
    rgb[0::3] = bgra[2::4]
    rgb[1::3] = bgra[1::4]
    rgb[2::3] = bgra[0::4]
    return _encode_png(bytes(rgb), width, height)


def capture_screen_png(hwnd: int | None = None) -> bytes:
    """Capture the current monitor to PNG bytes."""
    x, y, width, height = get_monitor_rect(hwnd)
    return capture_region_png(x, y, width, height)


def capture_region_signature(x: int, y: int, width: int, height: int) -> bytes:
    """Return a dense strided pixel signature (<2ms) that catches even 1-line text changes."""
    bgra = _grab_bgra(x, y, width, height)
    # Green channel every 5th pixel + Blue channel every 15th pixel
    return bgra[1::20] + bgra[0::60]


def signatures_differ(sig_a: bytes, sig_b: bytes) -> bool:
    """Compare dense signatures in fast C-speed chunks; trigger on >=25 changed samples."""
    if not sig_a or not sig_b or len(sig_a) != len(sig_b):
        return True
    if sig_a == sig_b:
        return False

    diff_pts = 0
    total_len = len(sig_a)
    for i in range(0, total_len, 512):
        c1 = sig_a[i : i + 512]
        c2 = sig_b[i : i + 512]
        if c1 != c2:
            diff_pts += sum(1 for a, b in zip(c1, c2) if abs(a - b) > 12)
            if diff_pts >= 25:
                return True
    return False
