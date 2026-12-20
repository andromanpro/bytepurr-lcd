"""Independent 480×320 scenes. Static backgrounds and small moving regions."""

import math
import os
import random
import time
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from breaks import PROMPTS
from dashboard import DAYS, MONTHS, render

TITLES = {
    "system": "Система",
    "retro": "Терминал",
    "pet": "Питомец",
    "move": "Разминка",
    "night": "Ночь",
}
INK = "#eff6ff"
SOFT = "#aabbd1"
MINT = "#53e7b6"
GOLD = "#ffbb6c"
BG = "#091322"
FONT = "seguisb"
BOLD = "segoeuib"
MONO = "consolab"


@lru_cache(maxsize=62)
def font(size, family):
    return ImageFont.truetype(
        str(Path(os.environ["WINDIR"]) / "Fonts" / (family + ".ttf")), size
    )


class Page:
    def __init__(self, color=BG, base=None):
        self.im = Image.new("RGB", (480, 320), color) if base is None else base.copy()
        self.d = ImageDraw.Draw(self.im)

    def label(self, x, y, t, n=18, color=INK, family=FONT, anchor="lm", maxw=None):
        t = str(t)
        if maxw:
            probe = font(n, family)
            while n > 13 and probe.getlength(t) > maxw:
                n -= 1
                probe = font(n, family)
            if probe.getlength(t) > maxw:
                t = t[: int(maxw / 5)]
                while t and probe.getlength(t + "…") > maxw:
                    t = t[:-1]
                t = t + "…"
        self.d.text((x, y), t, font=font(n, family), fill=color, anchor=anchor)

    def rect(self, x, y, w, h, fill, r=0):
        if w > 0 and h > 0:
            self.d.rounded_rectangle((x, y, x + w - 1, y + h - 1), r, fill=fill)

    def header(self, title, at, c=MINT):
        self.rect(20, 19, 5, 21, c, 2)
        self.label(36, 28, title, 19, c, BOLD)
        self.label(460, 28, at.strftime("%H:%M"), 21, INK, MONO, "rm")
        self.rect(20, 54, 440, 1, "#24364d")

    def flow(self, text, y, n, lines, maxw=432, color=INK, family=BOLD):
        words = " ".join((text or "").split()).split()
        face = font(n, family)
        for i in range(lines):
            if not words:
                break
            row = words.pop(0)
            while words and face.getlength(row + " " + words[0]) < maxw:
                row += " " + words.pop(0)
            if i == lines - 1 and words:
                row += "…"
            while len(row) > 1 and face.getlength(row) > maxw:
                row = row[:-2] + "…"
            self.label(22, y, row, n, color, family)
            y += n + 6


def rate(v):
    if v is None:
        return "—"
    return f"{v:.1f}M" if v >= 1 else f"{v * 1000:.0f}K"


def terminal(data, tick):
    p = Page("#07170f")
    bright, mid, shadow = "#baff9d", "#65ed8f", "#25462e"
    p.rect(10, 9, 460, 30, mid)
    p.label(19, 24, "BYTEPURR   //   SYS.MON", 18, "#07170f", MONO)
    p.label(459, 24, data["clock"].strftime("%H:%M:%S"), 19, "#07170f", MONO, "rm")
    p.label(17, 59, r"C:\BYTE> status -live", 18, bright, MONO)
    p.label(18, 85, "DEVICE        LOAD                HISTORY", 17, "#63b77a", MONO)
    p.rect(18, 98, 443, 1, shadow)
    for i, (tag, value, hist) in enumerate(
        [
            ("CPU", data["cpu"], data["cpu_line"]),
            ("GPU", data["gpu"], data["gpu_line"]),
            ("RAM", round(data["mem"] / data["total"] * 100), None),
        ]
    ):
        y = 120 + i * 38
        p.label(18, y, tag, 22, bright, MONO)
        p.label(
            112, y, "--" if value is None else str(value) + "%", 21, mid, MONO, "rm"
        )
        for j in range(20):
            p.rect(
                130 + j * 8,
                y - 9,
                6,
                18,
                mid if value and j < round(value / 5) else shadow,
            )
        if hist is not None:
            for j, v in enumerate(reversed(hist)):
                h = round(v * 0.25) + 2
                p.rect(455 - j * 4, y + 11 - h, 3, h, bright)
        else:
            p.label(
                460, y, f"{data['mem']:.1f}/{data['total']} GB", 18, bright, MONO, "rm"
            )
    p.rect(18, 218, 443, 1, shadow)
    p.label(
        18, 241, "RX " + rate(data["down"]) + "  TX " + rate(data["up"]), 18, mid, MONO
    )
    temp = data["temp"]
    p.label(
        460, 241, "GPU --" if temp is None else f"GPU {temp}°C", 19, bright, MONO, "rm"
    )
    p.label(18, 282, r"C:\BYTE>", 21, bright, MONO)
    if tick % 2 == 0:
        p.rect(114, 273, 11, 20, mid)
    return p.im


@lru_cache(maxsize=1)
def skyline():
    # Pixel-art desk by the window. Fixed seed keeps the USB background static.
    p = Page("#100d29")
    r = random.Random(18)
    for y in range(58):
        p.rect(0, y * 4, 480, 4, (18 + y * 2, 16 + y // 3, 51 + y))
    for _ in range(65):
        p.rect(
            r.randrange(0, 120) * 4,
            r.randrange(0, 37) * 4,
            2,
            2,
            r.choice(["#ac99de", "#695895", "#ffffff"]),
        )
    for x, y in [(96, 69), (329, 37), (188, 94), (267, 47)]:
        p.rect(x - 4, y, 10, 2, "#efe0ff")
        p.rect(x, y - 4, 2, 10, "#efe0ff")
    for radius, c in [(36, "#654771"), (31, "#a86885"), (26, "#ffb28e")]:
        p.d.ellipse((392 - radius, 74 - radius, 392 + radius, 74 + radius), fill=c)
    for y in (78, 86, 94):
        p.rect(366, y, 54, 3, "#9b547d")
    for front in (False, True):
        x = -8
        while x < 480:
            w = r.randrange(6, 14) * 4
            y = r.randrange(28, 45) * 4 + (32 if front else 0)
            c = "#251843" if front else "#452d66"
            p.rect(x, y, w, 242 - y, c)
            p.rect(x + 8, y - 7, 12, 8, c)
            if r.random() < 0.36:
                p.rect(x + 12, y - 25, 2, 23, c)
                p.rect(x + 11, y - 26, 4, 4, "#ff8093")
            for i in range(x + 4, x + w - 3, 8):
                for j in range(y + 5, 230, 12):
                    if r.random() < 0.42:
                        p.rect(
                            i,
                            j,
                            4,
                            6,
                            r.choice(["#cf82a4", "#ab83ed", "#786bd3", "#ffbb77"]),
                        )
            x += w + 4
    p.rect(0, 226, 480, 9, "#17102c")
    p.rect(0, 235, 480, 31, "#64426c")
    p.rect(0, 235, 480, 3, "#e093a3")
    p.rect(0, 258, 480, 7, "#3b214c")
    p.rect(0, 265, 480, 55, "#130f26")
    # CRT and steaming mug
    p.rect(27, 156, 98, 84, "#21152f", 6)
    p.rect(31, 157, 90, 75, "#ad8999", 5)
    p.rect(36, 162, 80, 54, "#432d51", 4)
    p.rect(40, 166, 72, 46, "#123c48", 3)
    p.label(76, 187, ">_", 24, "#65f7c4", MONO, "mm")
    p.rect(100, 222, 10, 4, "#62f2b1")
    p.rect(49, 240, 94, 5, "#342241")
    p.rect(375, 214, 21, 19, "#ffba8d", 5)
    p.rect(376, 218, 16, 11, "#3b2249", 3)
    p.rect(349, 209, 36, 32, "#ffba8d", 5)
    p.rect(349, 211, 36, 4, "#fff0c1")
    p.rect(357, 220, 4, 13, "#fff0c1")
    return p.im


CAT = [
    "..xx..............xx..",
    "..xoxx..........xxox..",
    "..xppoxxxxxxxxxxoppx..",
    "..xppoooyoyoyoyooopx..",
    ".xxooooyyoyoyoyyoooxx.",
    ".xoooooyoooooooooyoox.",
    "xxoyooooooooooooooyoxx",
    "xooooxxoooooooxxooooox",
    "xooyoxxoooooooxxoyooox",
    "xoooppooowwwwwooppooox",
    "xxooooowwwpxwwwwooooxx",
    ".xxoowwwwwxxwwwwwwoox.",
    "..xxowwwwwwwwwwwwoxx..",
    "...xxooowwwwwwoooox...",
    "...xoyooowwwwoooyox...",
    "..xxoyooowwwwoooyoxx..",
    "..xooowwwwxxwwwwooox..",
    "..xxxxxxxxxxxxxxxxxx..",
]
COL = {"x": "#261434", "o": "#ffaf56", "y": "#da6231", "p": "#ff827d", "w": "#ffebc4"}


def cat(p, x, y, s, tick, asleep):
    flick = tick % 8
    path = [
        (18, 15),
        (20, 15),
        (22, 15),
        (23, 14),
        (24, 13),
        (24, 12),
        (24 + flick // 3, 11),
        (23 + flick // 3, 10),
    ]
    for dx, dy in path:
        p.rect(x + dx * s, y + dy * s, s * 3, s * 3, COL["x"])
    for i, (dx, dy) in enumerate(path):
        p.rect(
            x + dx * s + s // 2,
            y + dy * s + s // 2,
            2 * s,
            2 * s,
            COL["w" if i == 7 else "o" if i % 3 else "y"],
        )
    blink = asleep or tick % 11 == 7
    for iy, row in enumerate(CAT):
        for ix, col in enumerate(row):
            if col == ".":
                continue
            if blink and iy == 7 and ix in (5, 6, 14, 15):
                col = "o"
            p.rect(x + ix * s, y + iy * s, s, s, COL[col])
    if asleep:
        p.label(x + 23 * s, y + 12 - tick % 3 * 3, "zZ", 17, INK, MONO)


def pet(data, tick, idle):
    p = Page(base=skyline())
    p.label(19, 29, "БАЙТ", 22, "#ffcd9d", BOLD)
    p.label(461, 29, data["clock"].strftime("%H:%M"), 22, INK, MONO, "rm")
    busy = data["cpu"] >= 68 or (data["gpu"] or 0) >= 65
    asleep = idle >= 120
    cat(p, 174, 132, 6, tick, asleep)
    for i in range(3):
        p.rect(359 + 8 * ((tick + i) % 2), 198 - 7 * i, 5, 4, "#d7bdff")
    state = (
        "Спит на посту"
        if asleep
        else "Мотор урчит!"
        if busy
        else "Держит ритм"
        if data["cpu"] > 35
        else "Всё под контролем"
    )
    p.label(19, 291, state, 19, "#ffe2bc", BOLD)
    p.label(
        462,
        292,
        f"CPU {data['cpu']}%   GPU {data['gpu'] if data['gpu'] is not None else '–'}%",
        17,
        "#c7abff",
        MONO,
        "rm",
    )
    return p.im


def night(data):
    p = Page("#050609")
    at = data["clock"]
    shift = (at.minute % 5 - 2) * 3
    x = 240 + shift
    p.d.ellipse((x - 18, 38, x + 18, 74), fill="#d28a54")
    p.d.ellipse((x - 9, 32, x + 25, 66), fill="#050609")
    p.label(x, 145, at.strftime("%H:%M"), 114, "#ffc28b", MONO, "mm")
    p.label(
        x,
        226,
        f"{DAYS[at.weekday()]}   {at.day} {MONTHS[at.month - 1]}   {at.year}",
        23,
        "#c18c73",
        FONT,
        "mm",
    )
    p.rect(123 + shift, 269, 234, 3, "#2c201f")
    p.rect(123 + shift, 269, round(at.minute / 60 * 234), 3, "#ae6c45")
    return p.im


def movement(data, pause, interval):
    p = Page("#111c22")
    now = time.monotonic()
    hint = pause.until > now
    p.header(
        "ВРЕМЯ ДВИГАТЬСЯ" if hint else "ПАУЗА ДЛЯ СЕБЯ",
        data["clock"],
        GOLD if hint else MINT,
    )
    remaining = math.ceil(
        max(
            0,
            (pause.until - now)
            if hint
            else (pause.snooze - now)
            if pause.snooze
            else interval * 60 - pause.active,
        )
    )
    title, row1, row2 = PROMPTS[pause.count % len(PROMPTS)]
    p.d.ellipse((21, 82, 175, 236), fill="#1d333b")
    if remaining:
        p.d.arc(
            (21, 82, 175, 236),
            -90,
            -90
            + min(
                360,
                remaining
                * 360
                / max(1, 90 if hint else 300 if pause.snooze else interval * 60),
            ),
            fill=GOLD if hint else MINT,
            width=8,
        )
    timer = f"{remaining // 60:02}:{remaining % 60:02}" if interval or hint else "—"
    p.label(98, 158, timer, 37, INK, MONO, "mm")
    p.label(
        195,
        109,
        title if hint else "До разминки" if interval else "Без таймера",
        24,
        INK,
        BOLD,
        maxw=272,
    )
    if hint:
        p.label(195, 150, row1, 17, SOFT, maxw=272)
        p.label(195, 182, row2, 16, SOFT, maxw=272)
    else:
        p.label(
            195,
            149,
            "Отдых засчитан"
            if interval and pause.paused
            else "По кнопке в трее"
            if not interval
            else "Время за компьютером",
            17,
            SOFT,
        )
        p.label(195, 185, "Встать • пройтись • вода", 17, MINT)
    p.rect(20, 267, 440, 1, "#27424a")
    p.label(
        240,
        291,
        "В трее можно отложить на 5 минут"
        if hint
        else "Две минуты без ввода дают паузу",
        16,
        SOFT,
        FONT,
        "mm",
    )
    return p.im


def scene(mode, data, opt, pause, tick, idle):
    if mode == "retro":
        return terminal(data, tick)
    if mode == "night":
        return night(data)
    if mode == "pet":
        return pet(data, tick, idle)
    if mode == "move":
        return movement(data, pause, opt.reminder)
    return render(data, opt.theme, opt.bottom)
