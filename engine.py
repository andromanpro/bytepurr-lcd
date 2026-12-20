"""Settings and USB worker. Only the worker touches the serial port."""

import json
import logging
import os
import threading
import time
from contextlib import ExitStack
from dataclasses import asdict, dataclass, replace
from pathlib import Path

from breaks import Breaks, idle_seconds
from dashboard import THEMES
from scenes import TITLES, scene
from screen import brightness, connect, show
from sensors import Sensors

logger = logging.getLogger(__name__)
ROOT = Path(os.environ["LOCALAPPDATA"]) / "BytePurrLCD"
PROFILE = ROOT / "settings.json"


@dataclass(frozen=True)
class Options:
    brightness: int = 114
    rotate180: bool = False
    theme: str = "classic"
    bottom: str = "net"
    interval: int = 2
    mode: str = "pet"
    reminder: int = 45
    cycle: int = 0

    def __post_init__(self):
        if (
            self.mode not in TITLES
            or self.reminder not in (0, 30, 45, 60, 90)
            or self.cycle not in (0, 30, 60, 120)
        ):
            raise ValueError("mode/reminder/cycle")
        if type(self.brightness) is not int or not 1 <= self.brightness <= 255:
            raise ValueError("brightness")
        if type(self.rotate180) is not bool or self.theme not in THEMES:
            raise ValueError("rotate180/theme")
        if self.bottom not in ("net", "disk", "gpu") or self.interval not in (2, 3, 5):
            raise ValueError("bottom/interval")

    @classmethod
    def load(cls, path=PROFILE):
        if not path.is_file():
            return cls()
        try:
            return cls(**json.loads(path.read_text(encoding="utf-8-sig")))
        except (OSError, ValueError, TypeError):
            logger.warning(
                "Не удалось прочитать настройки. Применены значения по умолчанию."
            )
            return cls()

    def save(self, path=PROFILE):
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(asdict(self), indent=2) + "\n", encoding="utf-8")
        tmp.replace(path)


class Worker:
    def __init__(self, options, preview=False):
        self.preview = preview
        self.options = options
        self.quit = threading.Event()
        self.wake = threading.Event()
        self.reconnect = threading.Event()
        self.enabled = True
        self.visible = False
        self.frame = None
        self.status = ("wait", "Подключение", "Ищу XuanFang A11 по USB…")
        self.frames = 0
        self.breaks = Breaks()
        self.mode = options.mode
        self.since = time.monotonic()

    def cue(self, action):
        self.breaks.action = action
        self.wake.set()

    def select_mode(self, now, idle):
        opt = self.options
        if self.breaks.tick(opt.reminder, self.enabled, now, idle):
            return "move"
        if opt.cycle and opt.mode in ("system", "retro", "pet"):
            order = ("system", "retro", "pet")
            return order[
                (order.index(opt.mode) + int((now - self.since) / opt.cycle)) % 3
            ]
        return opt.mode

    def change(self, **values):
        if "mode" in values or "cycle" in values:
            self.since = time.monotonic()
            if "mode" in values and self.breaks.until:
                self.breaks.action = "later"
        self.options = replace(self.options, **values)
        self.wake.set()

    def toggle(self):
        self.enabled = not self.enabled
        self.wake.set()

    def retry(self):
        self.reconnect.set()
        self.wake.set()

    def stop(self):
        self.quit.set()
        self.wake.set()

    def run(self):
        try:
            self._stream()
        except Exception:
            logger.exception("Ошибка обновления")
            self.status = (
                "error",
                "Сбой монитора",
                "Перезапустите приложение. Подробности в monitor.log.",
            )

    def _stream(self):
        sensors = Sensors()
        link = previous = applied = None
        next_try = 0
        problem = None
        count = 0
        last_mode = last_light = None
        tick = 0
        with ExitStack() as session:
            try:
                while not self.quit.is_set():
                    self.wake.clear()
                    start = time.monotonic()
                    opt = self.options
                    if self.reconnect.is_set():
                        self.reconnect.clear()
                        session.close()
                        link = None
                        next_try = 0
                        self.status = ("wait", "Подключение", "Заново открываю порт…")
                    idle = idle_seconds()
                    self.mode = mode = self.select_mode(start, idle)
                    light = (
                        min(24, opt.brightness)
                        if opt.mode == "night"
                        else opt.brightness
                    )
                    if self.enabled or self.visible or self.frame is None:
                        data = sensors.sample(opt.bottom if mode == "system" else "net")
                        self.frame = scene(
                            mode, data, opt, self.breaks, tick, idle or 0
                        )
                        tick += 1
                    try:
                        if self.preview:
                            self.status = (
                                "wait",
                                "Предпросмотр",
                                "Демонстрация на ПК. USB отключён.",
                            )
                        elif not self.enabled:
                            if link is not None:
                                brightness(link, 0)
                                session.close()
                                link = None
                            self.status = (
                                "off",
                                "Экран выключен",
                                "Предпросмотр обновляется, USB-порт свободен.",
                            )
                        elif not link and start >= next_try:
                            link = session.enter_context(connect())
                            applied = previous = None
                            count = 0
                            logger.info("Связь с A11 через %s", link.port)
                            self.status = (
                                "wait",
                                link.port,
                                "Экран ответил. Передаю первый кадр…",
                            )
                        if link:
                            if applied is None or light != last_light:
                                brightness(link, light)
                                last_light = light
                            if applied and (
                                mode != last_mode
                                or opt.rotate180 != applied.rotate180
                                or (mode == "system" and opt.theme != applied.theme)
                            ):
                                previous = None
                            changed = previous is None
                            show(link, self.frame, opt.rotate180, previous)
                            previous, applied, last_mode = self.frame, opt, mode
                            count += 1
                            self.frames += 1
                            elapsed = time.monotonic() - start
                            if count in (1, 3, 10, 30) or count % 300 == 0 or changed:
                                logger.info(
                                    "%s • %s • кадр %d за %.2f с",
                                    link.port,
                                    mode,
                                    count,
                                    elapsed,
                                )
                            self.status = (
                                "on",
                                f"Подключён   ·   {link.port}",
                                f"Кадр {count}   ·   {time.strftime('%H:%M:%S')}   ·   {elapsed:.1f} с",
                            )
                            problem = None
                    except OSError as exc:
                        link = None
                        session.close()
                        next_try = time.monotonic() + 4
                        if problem != str(exc):
                            logger.warning("Нет связи: %s", exc)
                            problem = str(exc)
                        if (
                            "Access is denied" in problem
                            or "Отказано в доступе" in problem
                        ):
                            reason = (
                                "Порт занят. Закройте ExtendScreen или другой клиент."
                            )
                        elif "не найден" in problem:
                            reason = "Экран не найден. Проверьте кабель и гнездо USB."
                        else:
                            reason = "Проверьте модель и порт. Повтор через несколько секунд."
                        self.status = ("error", "Нет связи", reason)
                    delay = {"pet": 0.75, "move": 1, "night": 5}.get(mode, opt.interval)
                    if not self.enabled and not self.visible:
                        delay = 30
                    self.wake.wait(max(0.05, delay - (time.monotonic() - start)))
            finally:
                if link is not None:
                    try:
                        brightness(link, 0)
                    except OSError:
                        pass
                sensors.close()
