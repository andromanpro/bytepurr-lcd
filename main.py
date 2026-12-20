"""BytePurr LCD. Windows 10/11, XuanFang A11."""

import argparse
import logging
import sys
import threading
import tkinter as tk
from logging.handlers import RotatingFileHandler

import win32api
import win32event
import winerror

from engine import ROOT, Options, Worker
from panel import Panel
from scenes import TITLES
from windows import Tray

logger = logging.getLogger(__name__)
NAME = r"Local\BytePurrLCD.1"


def active(handle):
    return win32event.WaitForSingleObject(handle, 0) == win32event.WAIT_OBJECT_0


def run(args, stop, show, changes):
    root = tk.Tk()
    root.withdraw()
    w = Worker(Options.load(), preview=args.preview)
    ui = Panel(root, w)
    tray = Tray(root, ui)
    thread = threading.Thread(target=w.run, name="Display", daemon=True)

    def update():
        if active(stop):
            root.quit()
            return
        if active(show):
            ui.show()
        for key, event in changes.items():
            if active(event):
                ui.choose(key)
        if w.visible:
            ui.update_status()
        root.after(300, update)

    def failed(kind, value, trace):
        logger.error("Interface error", exc_info=(kind, value, trace))
        root.quit()

    root.report_callback_exception = failed
    thread.start()
    try:
        if not args.tray:
            ui.show()
        root.after(100, update)
        root.mainloop()
    finally:
        w.stop()
        if ui.save_job is not None:
            ui.save()
        thread.join(timeout=8)
        tray.close()
        root.destroy()


def smoke():
    # An offline package check. No real port is opened and no startup entry is created.
    from scenes import scene
    from screen import rgb565
    from sensors import Sensors

    root = tk.Tk()
    root.withdraw()
    w = Worker(Options(), preview=True)
    ui = Panel(root, w)
    sensors = Sensors()
    try:
        for i, k in enumerate(TITLES):
            ui.choose(k)
            w.mode = k
            w.frame = scene(k, sensors.sample(), w.options, w.breaks, i, 0)
            ui.update_status()
            root.update_idletasks()
            if len(rgb565(w.frame)) != 307200 or root.state() != "withdrawn":
                raise ValueError("Frame or window error")
    finally:
        if ui.save_job is not None:
            root.after_cancel(ui.save_job)
        sensors.close()
        root.destroy()


def main():
    parser = argparse.ArgumentParser(description="BytePurr LCD")
    flags = parser.add_mutually_exclusive_group()
    flags.add_argument("--preview", action="store_true", help="Never open the COM port")
    flags.add_argument("--tray", action="store_true")
    flags.add_argument("--stop", action="store_true")
    flags.add_argument("--mode", choices=TITLES)
    flags.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        smoke()
        return
    stop = win32event.CreateEvent(None, True, False, NAME + ".stop")
    if args.stop:
        win32event.SetEvent(stop)
        return
    show = win32event.CreateEvent(None, False, False, NAME + ".show")
    changes = {
        k: win32event.CreateEvent(None, False, False, NAME + "." + k) for k in TITLES
    }
    if args.mode:
        win32event.SetEvent(changes[args.mode])
    mutex = win32event.CreateMutex(None, False, NAME)
    if win32api.GetLastError() == winerror.ERROR_ALREADY_EXISTS:
        if not args.tray and not args.mode:
            win32event.SetEvent(show)
        return
    win32event.ResetEvent(stop)
    ROOT.mkdir(parents=True, exist_ok=True)
    handlers = [
        RotatingFileHandler(
            ROOT / "monitor.log", maxBytes=65536, backupCount=1, encoding="utf-8"
        )
    ]
    if sys.stdout:
        handlers.append(logging.StreamHandler(sys.stdout))
    logging.basicConfig(
        level=logging.INFO, handlers=handlers, format="%(asctime)s %(message)s"
    )
    try:
        run(args, stop, show, changes)
    finally:
        mutex.Close()


if __name__ == "__main__":
    main()
