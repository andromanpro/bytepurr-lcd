"""Break hints use only the Windows idle timer. No keyboard hooks, sound or popups."""

import ctypes as C
import time
from dataclasses import dataclass


class LastInput(C.Structure):
    _fields_ = [("size", C.c_uint32), ("tick", C.c_uint32)]


def idle_seconds():
    event = LastInput(C.sizeof(LastInput))
    if not C.windll.user32.GetLastInputInfo(C.byref(event)):
        return None
    return ((C.windll.kernel32.GetTickCount() - event.tick) & 0xFFFFFFFF) / 1000


PROMPTS = [
    ("Встань на минуту", "Пройдись до кухни и обратно.", "Можно взять стакан воды."),
    ("Дай глазам паузу", "Посмотри вдаль на 20 секунд.", "Расслабь плечи и кисти."),
    ("Смени позу", "Встань, если тебе удобно.", "Медленно потянись вверх."),
    (
        "Разомни плечи",
        "Плавно отведи плечи назад.",
        "Сделай несколько спокойных вдохов.",
    ),
]


@dataclass
class Breaks:
    active: float = 0
    last: float = 0
    until: float = 0
    count: int = 0
    action: str = ""
    snooze: float = 0
    manual: bool = False
    paused: bool = False

    def tick(self, interval, enabled, now=None, idle=None):
        now = time.monotonic() if now is None else now
        dt = now - self.last if self.last else 0
        self.last = now
        action, self.action = self.action, ""
        if not enabled or dt > 120:
            self.active = self.until = self.snooze = 0
            self.manual = False
            return False
        if action == "later":
            self.snooze = now + 300
            self.until = 0
            self.manual = False
        if action == "done":
            self.count += 1
            self.active = self.until = self.snooze = 0
            self.manual = False
        if action == "now":
            self.manual = True
            self.until = now + 90
            self.snooze = 0
        if not interval and not self.manual:
            self.active = self.until = self.snooze = 0
        if self.until and now >= self.until:
            self.until = self.active = self.snooze = 0
            self.manual = False
            self.count += 1
            dt = 0
        self.paused = idle is None or idle >= 120
        if self.paused:
            if not self.manual:
                self.active = self.until = self.snooze = 0
        elif interval and not self.until and not action:
            self.active += dt
            if (self.snooze and now >= self.snooze) or (
                not self.snooze and self.active >= interval * 60
            ):
                self.until = now + 90
        return bool(self.until)
