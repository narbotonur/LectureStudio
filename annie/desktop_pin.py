"""Optional Windows desktop attachment with full 32-bit per-pixel alpha antialiasing.

Uses top-level desktop ownership (GWLP_HWNDPARENT -> Explorer desktop host) plus
HWND_BOTTOM Z-order and WS_EX_NOACTIVATE, rather than cross-process WS_CHILD
SetParent. That keeps the widget strictly below application windows and visible
on the desktop while preserving DWM-composited WS_EX_LAYERED smooth rounded corners.
Explorer's own windows are never modified.
"""
import ctypes
import sys

GWLP_HWNDPARENT = -8
WS_EX_NOACTIVATE = 0x08000000
HWND_BOTTOM = 1


def enable_widget_dpi():
    """Call before QApplication: match modern Explorer's per-monitor-v2 mode."""
    if sys.platform == 'win32':
        try:
            user32 = ctypes.WinDLL('user32', use_last_error=True)
            user32.SetProcessDpiAwarenessContext.argtypes = [ctypes.c_void_p]
            user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
        except (AttributeError, OSError):
            pass  # An existing app/older Windows can already have set its mode.


def find_desktop_host(gui=None):
    if gui is None:
        import win32gui as gui
    found = []

    def visit(hwnd, _):
        if gui.GetClassName(hwnd) not in ('Progman', 'WorkerW'):
            return
        view = gui.FindWindowEx(hwnd, 0, 'SHELLDLL_DefView', None)
        if view and gui.IsWindowVisible(hwnd):
            left, top, right, bottom = gui.GetClientRect(hwnd)
            if right > left and bottom > top:
                found.append(hwnd)

    gui.EnumWindows(visit, None)
    return found[0] if found else None


def _set_owner(user32, hwnd, owner):
    fn = getattr(user32, 'SetWindowLongPtrW', None) or getattr(user32, 'SetWindowLongW')
    fn.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p]
    fn.restype = ctypes.c_void_p
    fn(ctypes.c_void_p(hwnd), GWLP_HWNDPARENT, ctypes.c_void_p(owner))


class DesktopPin:
    def __init__(self, widget):
        self.widget = widget
        self.hwnd = self.host = None
        self.original = None

    @property
    def attached(self):
        if not self.hwnd or not self.host or sys.platform != 'win32':
            return False
        import win32con as con
        import win32gui as gui
        return (gui.IsWindow(self.hwnd) and gui.IsWindow(self.host)
                and gui.GetWindow(self.hwnd, con.GW_OWNER) == self.host)

    def attach(self):
        if sys.platform != 'win32':
            raise RuntimeError('Desktop pinning is available on Windows. Floating mode still works here.')
        if self.attached:
            return
        import win32con as con
        import win32gui as gui
        import win32process
        import psutil

        host = find_desktop_host(gui)
        if not host:
            raise RuntimeError('Windows desktop is unavailable. The widget stays floating; try pinning again.')
        pid = win32process.GetWindowThreadProcessId(host)[1]
        if psutil.Process(pid).name().lower() != 'explorer.exe':
            raise RuntimeError('Desktop host is not Windows Explorer. Pinning was not applied.')

        hwnd = int(self.widget.winId())
        if not gui.IsWindow(hwnd):
            self.widget.destroy()
            hwnd = int(self.widget.winId())
            self.widget.show()

        user32 = ctypes.WinDLL('user32', use_last_error=True)
        user32.GetWindowDpiAwarenessContext.argtypes = [ctypes.c_void_p]
        user32.GetWindowDpiAwarenessContext.restype = ctypes.c_void_p
        user32.AreDpiAwarenessContextsEqual.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        if not user32.AreDpiAwarenessContextsEqual(user32.GetWindowDpiAwarenessContext(hwnd),
                                                   user32.GetWindowDpiAwarenessContext(host)):
            raise RuntimeError('Desktop DPI mode differs. Restart the prayer widget before pinning.')

        self.detach()
        extended = gui.GetWindowLong(hwnd, con.GWL_EXSTYLE)
        original_owner = gui.GetWindow(hwnd, con.GW_OWNER)
        self.hwnd, self.host = hwnd, host
        self.original = (original_owner, extended)
        try:
            _set_owner(user32, hwnd, host)
            gui.SetWindowLong(
                hwnd, con.GWL_EXSTYLE,
                (extended | con.WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE)
                & ~con.WS_EX_APPWINDOW & ~con.WS_EX_TOPMOST,
            )
            gui.SetWindowPos(
                hwnd, HWND_BOTTOM, 0, 0, 0, 0,
                con.SWP_NOMOVE | con.SWP_NOSIZE | con.SWP_NOACTIVATE
                | con.SWP_FRAMECHANGED | con.SWP_SHOWWINDOW,
            )
            if not self.attached:
                raise RuntimeError('Windows did not attach the widget to the desktop.')
        except Exception:
            self.detach()
            raise

    def lower_to_desktop(self):
        if not self.attached:
            return
        import win32con as con
        import win32gui as gui
        gui.SetWindowPos(
            self.hwnd, HWND_BOTTOM, 0, 0, 0, 0,
            con.SWP_NOMOVE | con.SWP_NOSIZE | con.SWP_NOACTIVATE,
        )

    def detach(self):
        if not self.hwnd or not self.original or sys.platform != 'win32':
            return
        import win32con as con
        import win32gui as gui
        hwnd, (original_owner, extended) = self.hwnd, self.original
        if gui.IsWindow(hwnd):
            user32 = ctypes.WinDLL('user32', use_last_error=True)
            _set_owner(user32, hwnd, original_owner if original_owner and gui.IsWindow(original_owner) else 0)
            gui.SetWindowLong(hwnd, con.GWL_EXSTYLE, extended)
            gui.SetWindowPos(
                hwnd, con.HWND_NOTOPMOST, 0, 0, 0, 0,
                con.SWP_NOMOVE | con.SWP_NOSIZE | con.SWP_NOACTIVATE | con.SWP_FRAMECHANGED,
            )
        self.hwnd = self.host = self.original = None
