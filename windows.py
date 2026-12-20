"""Windows notification area and opt-in per-user startup."""

import subprocess
import sys
from pathlib import Path

import win32api
import win32con as wc
import win32gui as gui
from PIL import Image
from win32com.shell import shell, shellcon

ROOT = Path(__file__).resolve().parent
ICON = ROOT / "bytepurr.ico"
STARTUP = (
    Path(shell.SHGetFolderPath(0, shellcon.CSIDL_STARTUP, None, 0)) / "BytePurr LCD.lnk"
)


def icon():
    with Image.open(ICON) as picture:
        return picture.convert("RGBA")


def autostart(enabled):
    import win32com.client

    link = win32com.client.Dispatch("WScript.Shell").CreateShortcut(str(STARTUP))
    if STARTUP.exists() and link.Description != "BytePurr LCD":
        raise OSError("Занято имя ярлыка")
    if not enabled:
        STARTUP.unlink(missing_ok=True)
        return
    frozen = getattr(sys, "frozen", False)
    executable = Path(sys.executable)
    link.TargetPath = str(executable if frozen else executable.with_name("pythonw.exe"))
    link.Arguments = subprocess.list2cmdline(
        ["--tray"] if frozen else ["-B", str(ROOT / "main.py"), "--tray"]
    )
    link.Description = "BytePurr LCD"
    link.WorkingDirectory = str(executable.parent if frozen else ROOT)
    link.Save()


class Tray:
    """The Tk event loop also pumps messages for this hidden Win32 window."""

    def __init__(self, root, panel):
        self.root = root
        self.panel = panel
        self.restart = gui.RegisterWindowMessage("TaskbarCreated")
        self.callback = wc.WM_APP + 51
        self.hicon = gui.LoadImage(
            None, str(ICON), wc.IMAGE_ICON, 32, 32, wc.LR_LOADFROMFILE
        )
        cls = gui.WNDCLASS()
        cls.lpszClassName = "BytePurrLCD.Tray"
        cls.hInstance = win32api.GetModuleHandle(None)
        cls.lpfnWndProc = self.proc
        self.atom = gui.RegisterClass(cls)
        self.hwnd = gui.CreateWindow(
            self.atom, "BytePurr LCD", 0, 0, 0, 0, 0, 0, 0, cls.hInstance, None
        )
        self.put()

    def put(self):
        flags = gui.NIF_ICON | gui.NIF_MESSAGE | gui.NIF_TIP
        gui.Shell_NotifyIcon(
            gui.NIM_ADD,
            (self.hwnd, 1, flags, self.callback, self.hicon, "BytePurr LCD"),
        )

    def proc(self, hwnd, msg, wp, lp):
        if msg == self.restart:
            self.put()
        elif msg == self.callback:
            if lp == wc.WM_LBUTTONDBLCLK:
                self.root.after_idle(self.panel.show)
            elif lp == wc.WM_RBUTTONUP:
                self.popup()
        elif msg == wc.WM_CLOSE:
            self.root.quit()
        else:
            return gui.DefWindowProc(hwnd, msg, wp, lp)
        return 0

    def popup(self):
        from scenes import TITLES

        p = self.panel
        options = [("Управление", p.show), None]
        for tag, title in TITLES.items():
            options.append(
                (
                    ("✓  " if p.w.options.mode == tag else "    ") + title,
                    lambda mode=tag: p.choose(mode),
                )
            )
        options.extend(
            [
                None,
                ("Размяться сейчас", lambda: p.w.cue("now")),
                ("Через 5 минут", lambda: p.w.cue("later")),
                ("Завершить разминку", lambda: p.w.cue("done")),
            ]
        )
        if not p.w.preview:
            options.extend(
                [
                    None,
                    ("Выключить экран" if p.w.enabled else "Включить экран", p.switch),
                    ("Подключить заново", p.w.retry),
                ]
            )
        options.extend([None, ("Выйти", self.root.quit)])
        menu = gui.CreatePopupMenu()
        try:
            for n, item in enumerate(options, 1):
                if item:
                    gui.AppendMenu(menu, wc.MF_STRING, n, item[0])
                else:
                    gui.AppendMenu(menu, wc.MF_SEPARATOR, 0, None)
            x, y = gui.GetCursorPos()
            gui.SetForegroundWindow(self.hwnd)
            picked = gui.TrackPopupMenu(
                menu, wc.TPM_RETURNCMD | wc.TPM_RIGHTBUTTON, x, y, 0, self.hwnd, None
            )
            gui.PostMessage(self.hwnd, wc.WM_NULL, 0, 0)
            if picked:
                self.root.after_idle(options[picked - 1][1])
        finally:
            gui.DestroyMenu(menu)

    def close(self):
        gui.Shell_NotifyIcon(gui.NIM_DELETE, (self.hwnd, 1))
        gui.DestroyWindow(self.hwnd)
        gui.DestroyIcon(self.hicon)
        gui.UnregisterClass(self.atom, win32api.GetModuleHandle(None))
