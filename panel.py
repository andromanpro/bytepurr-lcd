"""Control window. All Tk operations run on the main thread."""

import logging
import tkinter as tk

from PIL import ImageTk

import windows
from scenes import TITLES

logger = logging.getLogger(__name__)
ABOUT = {
    "retro": (
        "Терминал",
        "Загрузка CPU, GPU и памяти в стиле DOS. Графики хранят до 31 замера. RX и TX показывают входящий и исходящий поток в Кбит/с или Мбит/с.",
    ),
    "pet": (
        "Байт",
        "У кота три состояния. Он реагирует на нагрузку и засыпает после двух минут без ввода. Хвост, пар и моргание обновляются отдельно.",
    ),
    "move": (
        "Тихие напоминания",
        "Подсказка на экране длится 90 секунд. Две минуты без мыши и клавиатуры начинают отсчёт заново. За нажатиями программа не следит.",
    ),
    "night": (
        "Ночные часы",
        "Подсветка ограничена 9 %. Положение часов немного меняется каждую минуту. При смене режима обычная яркость вернётся.",
    ),
}


BG, CARD, FILL = "#0b111c", "#131e2d", "#213044"
INK, DIM, MINT, ALERT = "#f2f7ff", "#abc0d5", "#55e6c6", "#ffbc70"


def text(parent, value, size=15, color=INK, bold=False, **kw):
    return tk.Label(
        parent,
        text=value,
        bg=parent["bg"],
        fg=color,
        bd=0,
        padx=0,
        pady=0,
        font=("Segoe UI", -size, "bold" if bold else "normal"),
        **kw,
    )


def button(parent, value, command, bg=FILL, fg=INK, **kw):
    return tk.Button(
        parent,
        text=value,
        command=command,
        bg=bg,
        fg=fg,
        activebackground="#91f4e3",
        activeforeground=BG,
        cursor="hand2",
        relief="flat",
        bd=0,
        highlightthickness=0,
        padx=10,
        pady=7,
        font=("Segoe UI", -14, "bold"),
        **kw,
    )


class Panel:
    def __init__(self, root, worker):
        self.root, self.w = root, worker
        self.last_frame = self.photo = None
        self.save_job = None
        self.issue = ""
        self.groups = {}
        root.title("BytePurr LCD  •  XuanFang A11")
        root.configure(bg=BG)
        root.resizable(False, False)
        root.iconbitmap(str(windows.ICON))
        root.protocol("WM_DELETE_WINDOW", self.hide)
        root.bind("<Escape>", lambda e: self.hide())

        header = tk.Frame(root, bg=BG)
        header.pack(fill="x", padx=24, pady=(19, 17))
        self.logo = ImageTk.PhotoImage(windows.icon().resize((38, 38)))
        tk.Label(header, image=self.logo, bd=0, bg=BG).pack(side="left")
        text(header, "BytePurr LCD", 25, bold=True).pack(side="left", padx=(12, 15))
        text(header, "A11    /    480 × 320", 15, DIM).pack(side="left", pady=(5, 0))
        self.connection = text(header, "●   Подключение", 15, MINT, True)
        self.connection.pack(side="right")

        modes = tk.Frame(root, bg=BG)
        modes.pack(fill="x", padx=24, pady=(0, 14))
        self.mode_shown = None
        self.mode_buttons = {}
        for i, (tag, title) in enumerate(TITLES.items()):
            modes.columnconfigure(i, weight=1)
            item = button(modes, title, lambda value=tag: self.choose(value))
            item.grid(column=i, row=0, padx=(5 if i else 0, 0), sticky="ew")
            self.mode_buttons[tag] = item

        body = tk.Frame(root, bg=BG)
        body.pack(fill="both", padx=24)
        left = tk.Frame(body, bg=CARD, padx=16, pady=16)
        left.pack(side="left", fill="y")
        top = tk.Frame(left, bg=CARD)
        top.pack(fill="x", pady=(0, 12))
        text(top, "Предпросмотр", 18, bold=True).pack(side="left")
        self.rotation = text(top, "", 14, DIM)
        self.rotation.pack(side="right")
        self.image = tk.Canvas(
            left, width=480, height=320, bg="#09121e", highlightthickness=0
        )
        self.image.pack()
        self.tile = self.image.create_image(0, 0, anchor="nw")
        self.detail = text(
            left, "", 14, DIM, anchor="w", wraplength=478, justify="left"
        )
        self.detail.pack(fill="x", pady=(13, 0))
        self.right = tk.Frame(body, bg=CARD, padx=18, pady=16, width=330)
        self.right.pack(side="right", fill="both", padx=(16, 0), expand=True)
        light = tk.Frame(self.right, bg=CARD)
        light.pack(fill="x")
        text(light, "Яркость", 16, bold=True).pack(side="left")
        self.light_label = text(light, "", 16, MINT, True)
        self.light_label.pack(side="right")
        self.light = tk.Scale(
            self.right,
            from_=1,
            to=100,
            orient="horizontal",
            showvalue=False,
            width=9,
            length=300,
            sliderlength=19,
            bd=0,
            highlightthickness=0,
            relief="flat",
            bg=MINT,
            activebackground="white",
            cursor="hand2",
            troughcolor=FILL,
        )
        self.light.set(max(1, round(worker.options.brightness * 100 / 255)))
        self.light.configure(command=self.set_light)
        self.light.pack(fill="x", pady=(11, 3), ipady=3)
        self.group(
            "Ориентация", "rotate180", [("Обычная", False), ("Поворот 180°", True)]
        )
        self.extra = tk.Frame(self.right, bg=CARD, width=308, height=263)
        self.extra.pack(fill="x")
        self.extra.pack_propagate(False)

        rest = tk.Frame(root, bg=BG)
        rest.pack(fill="x", padx=24, pady=(14, 0))
        text(rest, "Разминка", 15, DIM, True).pack(side="left", padx=(0, 12))
        self.groups["reminder"] = {}
        for k in (0, 30, 45, 60, 90):
            btn = button(
                rest, f"{k} мин" if k else "Выкл.", lambda x=k: self.apply(reminder=x)
            )
            btn.pack(side="left", padx=(0, 4))
            self.groups["reminder"][k] = btn
        button(rest, "Через 5 мин", lambda: self.w.cue("later")).pack(side="right")
        button(rest, "Размяться сейчас", lambda: self.w.cue("now")).pack(
            side="right", padx=8
        )
        footer = tk.Frame(root, bg=BG)
        footer.pack(fill="x", padx=24, pady=18)
        self.start_var = tk.BooleanVar(value=windows.STARTUP.exists())
        self.start_box = tk.Checkbutton(
            footer,
            text="Запускать при входе в Windows",
            variable=self.start_var,
            command=self.set_startup,
            cursor="hand2",
            font=("Segoe UI", -14),
            fg=INK,
            bg=BG,
            selectcolor=FILL,
            activebackground=BG,
            activeforeground=MINT,
            highlightthickness=0,
            bd=0,
            padx=6,
        )
        self.start_box.pack(side="left")
        button(footer, "Свернуть в трей", self.hide, MINT, BG).pack(side="right")
        self.toggle = button(footer, "", self.switch)
        self.toggle.pack(side="right", padx=10)
        button(footer, "Подключить заново", self.w.retry).pack(side="right")
        if worker.preview:
            self.toggle.configure(state="disabled")
            self.start_box.configure(state="disabled")
        self.refresh_choices()
        self.update_status()
        root.update_idletasks()
        root.minsize(root.winfo_reqwidth() + 8, root.winfo_reqheight())
        root.geometry(
            f"+{max(0, (root.winfo_screenwidth() - root.winfo_reqwidth()) // 2)}"
            f"+{max(0, (root.winfo_screenheight() - root.winfo_reqheight()) // 2 - 24)}"
        )

    def choose(self, mode):
        self.apply(mode=mode, cycle=0)

    def mode_controls(self):
        for widget in self.extra.winfo_children():
            widget.destroy()
        self.groups = {
            k: v for k, v in self.groups.items() if k in ("rotate180", "reminder")
        }
        mode = self.w.options.mode
        self.mode_shown = mode
        if mode == "system":
            self.group(
                "Цвета",
                "theme",
                [("Контраст", "classic"), ("Лёд", "ice"), ("Закат", "sunset")],
                self.extra,
            )
            self.group(
                "Нижняя строка",
                "bottom",
                [("Сеть", "net"), ("Диски", "disk"), ("Датчики GPU", "gpu")],
                self.extra,
            )
            self.group(
                "Обновлять каждые",
                "interval",
                [("2 с", 2), ("3 с", 3), ("5 с", 5)],
                self.extra,
            )
            return
        title, help_text = ABOUT[mode]
        text(self.extra, title, 17, MINT, True).pack(anchor="w", pady=(18, 5))
        text(self.extra, help_text, 14, DIM, wraplength=302, justify="left").pack(
            anchor="w", fill="x"
        )
        if mode == "move":
            button(self.extra, "Начать разминку", lambda: self.w.cue("now")).pack(
                fill="x", pady=(12, 6)
            )
            button(self.extra, "Готово", lambda: self.w.cue("done")).pack(fill="x")
        elif mode in ("pet", "retro"):
            self.group(
                "Смена экранов каждые",
                "cycle",
                [("Выкл.", 0), ("30 с", 30), ("1 м", 60), ("2 м", 120)],
                self.extra,
            )
            text(self.extra, "Система  →  Терминал  →  Питомец", 14, DIM).pack(
                anchor="w", pady=(6, 0)
            )
        elif mode == "night":
            button(self.extra, "Вернуть терминал", lambda: self.choose("retro")).pack(
                fill="x", pady=(14, 0)
            )

    def group(self, title, key, values, parent=None):
        parent = self.right if parent is None else parent
        text(parent, title, 16, bold=True).pack(anchor="w", pady=(14, 6))
        row = tk.Frame(parent, bg=CARD)
        row.pack(fill="x")
        self.groups[key] = {}
        for i, (name, value) in enumerate(values):
            control = button(row, name, lambda k=key, v=value: self.apply(**{k: v}))
            row.columnconfigure(i, weight=1)
            control.grid(column=i, row=0, sticky="ew", padx=(4 if i else 0, 0))
            self.groups[key][value] = control

    def refresh_choices(self):
        opt = self.w.options
        if self.mode_shown != opt.mode:
            self.mode_controls()
        for tag, item in self.mode_buttons.items():
            item.configure(
                bg=MINT if tag == opt.mode else FILL, fg=BG if tag == opt.mode else INK
            )
        for key, choices in self.groups.items():
            for value, item in choices.items():
                selected = getattr(opt, key) == value
                item.configure(
                    bg="#174742" if selected else FILL, fg=MINT if selected else INK
                )
        self.rotation.configure(
            text="Развёрнут на 180°" if opt.rotate180 else "Обычная ориентация"
        )
        self.light_label.configure(
            text=f"{max(1, round(opt.brightness * 100 / 255))} %"
        )
        self.toggle.configure(
            text="Выключить экран" if self.w.enabled else "Включить экран"
        )

    def set_light(self, value):
        self.apply(brightness=round(float(value) * 255 / 100))

    def apply(self, **changes):
        self.w.change(**changes)
        self.refresh_choices()
        if self.save_job is not None:
            self.root.after_cancel(self.save_job)
        self.save_job = self.root.after(350, self.save)

    def save(self):
        self.save_job = None
        try:
            self.w.options.save()
            self.issue = ""
        except OSError:
            self.issue = "Настройки не сохранились. Проверьте доступ к папке."
            logger.exception("Сохранение настроек")

    def set_startup(self):
        try:
            windows.autostart(self.start_var.get())
            self.issue = ""
        except Exception:
            self.start_var.set(windows.STARTUP.exists())
            self.issue = "Windows не удалось изменить автозагрузку."
            logger.exception("Автозагрузка")

    def switch(self):
        self.w.toggle()
        self.refresh_choices()

    def update_status(self):
        state, message, detail = self.w.status
        if state == "on":
            detail = TITLES[self.w.mode] + "   ·   " + detail
        self.connection.configure(
            text="●   " + message, fg={"on": MINT, "off": DIM}.get(state, ALERT)
        )
        self.detail.configure(
            text=self.issue or detail,
            fg=ALERT if self.issue or state == "error" else DIM,
        )
        frame = self.w.frame
        if frame is not None and frame is not self.last_frame:
            self.photo = ImageTk.PhotoImage(frame)
            self.image.itemconfigure(self.tile, image=self.photo)
            self.last_frame = frame

    def show(self):
        self.w.visible = True
        self.w.wake.set()
        self.update_status()
        self.root.deiconify()
        self.root.lift()

    def hide(self):
        self.w.visible = False
        self.root.withdraw()
