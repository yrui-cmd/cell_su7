"""Live Windows presentation surface. No screen capture, synthetic clicks or global hooks."""
from ctypes import byref, c_int, c_uint, c_void_p, memmove, sizeof, windll
from ctypes import Structure

import win32api
import win32con as con
import win32gui as gui

from path_speed import office_dpi_context


class BitmapHeader(Structure):
    _fields_ = [("size", c_uint), ("width", c_int), ("height", c_int),
                ("planes_and_depth", c_uint), ("compression", c_uint),
                ("byte_count", c_uint), ("xppm", c_int), ("yppm", c_int),
                ("colors", c_uint), ("important", c_uint)]

    def __init__(self, width, height):
        # Top-down BGRA, one plane, 32 bits per pixel.
        super().__init__(sizeof(type(self)), width, -height, (32 << 16) | 1)


def slide_rectangle(window, width, height):
    return (window.PointsToScreenPixelsX(0), window.PointsToScreenPixelsY(0),
            window.PointsToScreenPixelsX(width), window.PointsToScreenPixelsY(height))


class DesktopSurface:
    """Owned, non-activating, click-through window confined to the fitted slide."""

    def __init__(self, owner, window, width, height):
        self.owner = owner
        self.hwnd = self.dc = self.dib = self.old = None
        self.shown = False
        self.bounds = slide_rectangle(window, width, height)
        x, y, right, bottom = self.bounds
        self.size = (right - x, bottom - y)
        with office_dpi_context(owner):
            left, top, stop, edge = gui.GetWindowRect(owner)
            if (min(self.size) < 2 or max(self.size) > 16384 or
                    x < left - 3 or y < top - 3 or right > stop + 3 or bottom > edge + 3):
                raise ValueError("PowerPoint slide is not fitted inside the preview window")
            try:
                flags = (con.WS_EX_LAYERED | con.WS_EX_NOACTIVATE |
                         con.WS_EX_TRANSPARENT | con.WS_EX_TOOLWINDOW)
                self.hwnd = gui.CreateWindowEx(
                    flags, "STATIC", "SU7 Native Cursors", con.WS_POPUP, x, y,
                    *self.size, owner, 0, win32api.GetModuleHandle(None), None)
                self.dc = gui.CreateCompatibleDC(0)
                create = windll.gdi32.CreateDIBSection
                create.argtypes = [c_void_p, c_void_p, c_uint, c_void_p, c_void_p, c_uint]
                create.restype = c_void_p
                self.bits = c_void_p()
                self.dib = create(int(self.dc), byref(BitmapHeader(*self.size)), 0, byref(self.bits), None, 0)
                if not self.dib or not self.bits:
                    raise OSError("Cannot create the transparent cursor surface")
                self.old = gui.SelectObject(self.dc, self.dib)
                self.stretch = windll.gdi32.StretchDIBits
                self.stretch.argtypes = [c_void_p] + [c_int] * 8 + [c_void_p, c_void_p, c_uint, c_uint]
                self.stretch.restype = c_int
                windll.gdi32.SetStretchBltMode(c_void_p(int(self.dc)), 3)
            except Exception:
                self.close()
                raise

    def hide(self):
        if self.shown and gui.IsWindow(self.hwnd):
            gui.ShowWindow(self.hwnd, con.SW_HIDE)
        self.shown = False

    def present(self, image):
        # Use a single premultiplied buffer. No per-frame Office imports, files or history.
        foreground = gui.GetForegroundWindow()
        if not foreground or gui.GetAncestor(foreground, 2) != self.owner or gui.IsIconic(self.owner):
            self.hide()
            return
        raw = image.tobytes("raw", "BGRa")
        if image.size == self.size:
            memmove(self.bits, raw, len(raw))
        else:
            source = BitmapHeader(*image.size)
            copied = self.stretch(int(self.dc), 0, 0, *self.size, 0, 0, *image.size,
                                  raw, byref(source), 0, con.SRCCOPY)
            if copied <= 0:
                raise OSError("Could not transfer the cursor surface")
        with office_dpi_context(self.owner):
            gui.UpdateLayeredWindow(self.hwnd, 0, self.bounds[:2], self.size, self.dc, (0, 0),
                                    0, (con.AC_SRC_OVER, 0, 255, con.AC_SRC_ALPHA), con.ULW_ALPHA)
            if not self.shown:
                gui.ShowWindow(self.hwnd, con.SW_SHOWNOACTIVATE)
                self.shown = True
        gui.PumpWaitingMessages()

    def close(self):
        try:
            self.hide()
        finally:
            if self.hwnd and gui.IsWindow(self.hwnd):
                gui.DestroyWindow(self.hwnd)
            if self.dc and self.old:
                gui.SelectObject(self.dc, self.old)
            if self.dib:
                gui.DeleteObject(self.dib)
            if self.dc:
                gui.DeleteDC(self.dc)
            self.hwnd = self.dc = self.dib = self.old = None
