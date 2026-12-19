"""Put a window behind the desktop icons, as the wallpaper (the technique live-wallpaper apps use),
and tell whether the wallpaper is currently covered by another window.

Windows 11 24H2+ keeps the wallpaper layer (WorkerW) as a child of Progman: our window goes into
Progman, between the icons (SHELLDLL_DefView) and WorkerW. Older builds keep WorkerW as a top-level
window behind the icons' WorkerW: our window becomes its child."""
import ctypes

import win32api
import win32con
import win32gui

SPAWN_WORKERW = 0x052C  # undocumented Progman message that creates the wallpaper layer


def dpi_aware() -> None:
    """Work in physical pixels (the screen is 1920x1200 at 125 % scaling)."""
    ctypes.windll.shcore.SetProcessDpiAwareness(2)


def screen_size() -> tuple[int, int]:
    return win32api.GetSystemMetrics(win32con.SM_CXSCREEN), win32api.GetSystemMetrics(win32con.SM_CYSCREEN)


def attach(hwnd: int) -> str:
    """Make hwnd the wallpaper, full screen. Returns which method worked."""
    progman = win32gui.FindWindow("Progman", None)
    win32gui.SendMessageTimeout(progman, SPAWN_WORKERW, 0xD, 0x1, win32con.SMTO_NORMAL, 1000)
    w, h = screen_size()
    # The taskbar only drops a window's button when it is hidden while its style changes;
    # both branches below show it again.
    win32gui.ShowWindow(hwnd, win32con.SW_HIDE)
    style = win32gui.GetWindowLong(hwnd, win32con.GWL_STYLE)
    style = (style & ~(win32con.WS_CAPTION | win32con.WS_THICKFRAME | win32con.WS_POPUP
                       | win32con.WS_SYSMENU | win32con.WS_MINIMIZEBOX | win32con.WS_MAXIMIZEBOX)) | win32con.WS_CHILD
    win32gui.SetWindowLong(hwnd, win32con.GWL_STYLE, style)
    ex = win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE) & ~win32con.WS_EX_APPWINDOW
    win32gui.SetWindowLong(hwnd, win32con.GWL_EXSTYLE, ex | win32con.WS_EX_TOOLWINDOW | win32con.WS_EX_NOACTIVATE)

    child_workerw = win32gui.FindWindowEx(progman, 0, "WorkerW", None)
    if child_workerw:  # Windows 11 24H2 and later
        icons = win32gui.FindWindowEx(progman, 0, "SHELLDLL_DefView", None)
        win32gui.SetParent(hwnd, progman)
        flags = win32con.SWP_NOACTIVATE | win32con.SWP_SHOWWINDOW | win32con.SWP_FRAMECHANGED
        win32gui.SetWindowPos(hwnd, icons, 0, 0, w, h, flags)  # just below the icons
        win32gui.SetWindowPos(child_workerw, hwnd, 0, 0, 0, 0,
                              win32con.SWP_NOACTIVATE | win32con.SWP_NOMOVE | win32con.SWP_NOSIZE)
        return "progman (24H2+)"

    found = []  # older builds: the WorkerW that comes after the one holding the icons

    def look(top, _):
        if win32gui.FindWindowEx(top, 0, "SHELLDLL_DefView", None):
            found.append(win32gui.FindWindowEx(0, top, "WorkerW", None))
    win32gui.EnumWindows(look, None)
    if not found or not found[0]:
        raise RuntimeError("could not find the desktop wallpaper layer")
    win32gui.SetParent(hwnd, found[0])
    win32gui.SetWindowPos(hwnd, 0, 0, 0, w, h, win32con.SWP_NOACTIVATE | win32con.SWP_SHOWWINDOW | win32con.SWP_FRAMECHANGED)
    return "workerw (classic)"


def refresh_wallpaper() -> None:
    """Repaint the normal wallpaper (after the HUD window is gone)."""
    path = ctypes.create_unicode_buffer(260)
    ctypes.windll.user32.SystemParametersInfoW(0x0073, 260, path, 0)  # SPI_GETDESKWALLPAPER
    ctypes.windll.user32.SystemParametersInfoW(0x0014, 0, path, 0x2)  # SPI_SETDESKWALLPAPER, notify


def covered() -> bool:
    """True when the foreground window is an app filling (nearly) the whole screen, so the
    wallpaper cannot be seen and need not animate."""
    fg = win32gui.GetForegroundWindow()
    if not fg or win32gui.GetClassName(fg) in ("Progman", "WorkerW", "Shell_TrayWnd"):
        return False
    if win32gui.IsIconic(fg):
        return False
    left, top, right, bottom = win32gui.GetWindowRect(fg)
    w, h = screen_size()
    return (right - left) * (bottom - top) >= 0.9 * w * h
