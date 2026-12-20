"""480 × 320 dashboard for Windows."""

import os
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

S = 2
BG, INK, SOFT, RULE = "#09121e", "#f4f8ff", "#abbfd1", "#24374a"
MINT, GOLD, PURPLE, BLUE = "#45e5c1", "#ffb759", "#ba9bff", "#64baff"
THEMES = {
    "classic": (MINT, GOLD, PURPLE, BLUE, "#103b3b", "#413121"),
    "ice": ("#69cdff", "#99b0ff", "#75ebdf", "#96bfff", "#14324b", "#202949"),
    "sunset": ("#ff9b70", "#ff87b3", "#ffc978", "#eea6fd", "#45272a", "#3e2036"),
}
DAYS = ["ПН", "ВТ", "СР", "ЧТ", "ПТ", "СБ", "ВС"]
MONTHS = [
    "ЯНВ",
    "ФЕВ",
    "МАР",
    "АПР",
    "МАЙ",
    "ИЮН",
    "ИЮЛ",
    "АВГ",
    "СЕН",
    "ОКТ",
    "НОЯ",
    "ДЕК",
]


@lru_cache(maxsize=32)
def face(size, weight):
    return ImageFont.truetype(
        str(Path(os.environ["WINDIR"]) / "Fonts" / f"{weight}.ttf"), size * S
    )


def render(data, theme="classic", bottom="net"):
    MINT, GOLD, PURPLE, BLUE, cpu_fill, gpu_fill = THEMES[theme]
    canvas = Image.new("RGB", (480 * S, 320 * S), BG)
    draw = ImageDraw.Draw(canvas)

    def label(x, y, text, size, color=INK, font="seguisb", anchor="lm"):
        draw.text(
            (x * S, y * S), str(text), font=face(size, font), fill=color, anchor=anchor
        )

    def line(points, color, width=1):
        draw.line(
            [(round(x * S), round(y * S)) for x, y in points],
            fill=color,
            width=round(width * S),
            joint="curve",
        )

    def box(x, y, w, h, color, radius=0):
        draw.rounded_rectangle(
            (x * S, y * S, (x + w) * S - 1, (y + h) * S - 1), radius * S, fill=color
        )

    def graph(left, values, color, shade):
        for y in (168, 186, 204):
            line([(left, y), (left + 204, y)], RULE)
        if not values:
            return
        coords = [
            (left + 201 - (len(values) - 1 - i) * 6.6, 203 - v * 0.35)
            for i, v in enumerate(values)
        ]
        if len(values) > 1:
            polygon = [(coords[0][0], 204), *coords, (coords[-1][0], 204)]
            draw.polygon([(round(x * S), round(y * S)) for x, y in polygon], fill=shade)
            line(coords, color, 2)
        x, y = coords[-1]
        draw.ellipse(((x - 3) * S, (y - 3) * S, (x + 3) * S, (y + 3) * S), fill=color)

    # Time and local calendar
    when = data["clock"]
    line(
        [(17, 28), (25, 28), (30, 17), (37, 38), (43, 24), (47, 28), (54, 28)], MINT, 3
    )
    label(67, 25, when.strftime("%H:%M"), 35, INK, "segoeuib")
    label(165, 28, when.strftime("%S"), 23, MINT, "consolab")
    label(
        461,
        26,
        f"{DAYS[when.weekday()]}   {when.day} {MONTHS[when.month - 1]}",
        21,
        SOFT,
        anchor="rm",
    )
    line([(0, 54), (480, 54)], RULE)
    line([(240, 68), (240, 204)], RULE)
    for x, name, model, key, color, shade in [
        (18, "CPU", f"× {len(data['threads'])}", "cpu", MINT, cpu_fill),
        (
            258,
            "GPU",
            "AMD ADL" if data["gpu"] is not None else "—",
            "gpu",
            GOLD,
            gpu_fill,
        ),
    ]:
        label(x, 78, name, 23, color, "segoeuib")
        label(x + 204, 79, model, 17, SOFT, anchor="rm")
        number = data[key]
        text = "–" if number is None else str(number)
        size = 49 if len(text) == 3 else 61
        label(x - 2, 125, text, size, INK, "segoeuib")
        width = face(size, "segoeuib").getlength(text) / S
        label(x + width + 1, 136, "%", 25, color, "segoeuib")
        graph(x, data[key + "_line"], color, shade)

    # Logical processor load, then GPU edge temperature and ASIC power
    threads = data["threads"]
    bars = min(16, len(threads))
    for i in range(bars):
        group = threads[i * len(threads) // bars : (i + 1) * len(threads) // bars]
        v = sum(group) / len(group)
        x = 132 + round(i * 88 / bars)
        h = max(2, round(38 * v / 100))
        box(x, 111, max(3, round(88 / bars) - 2), 38, RULE, 1)
        box(x, 149 - h, max(3, round(88 / bars) - 2), h, MINT, 1)
    temp, power = data["temp"], data["watts"]
    label(
        462,
        114,
        "– °C" if temp is None else f"{temp} °C",
        23,
        "#ff786b" if temp is not None and temp >= 85 else GOLD,
        "segoeuib",
        "rm",
    )
    label(462, 143, "– Вт" if power is None else f"{power} Вт", 18, SOFT, anchor="rm")
    line([(0, 218), (480, 218)], RULE)
    label(18, 242, "RAM", 21, PURPLE, "segoeuib")
    used, total = data["mem"], data["total"]
    for i in range(24):
        box(86 + 9 * i, 236, 7, 15, PURPLE if i < round(24 * used / total) else RULE, 1)
    label(
        462,
        242,
        f"{used:.1f} / {total} ГБ".replace(".", ","),
        17 if total >= 100 else 21,
        INK,
        anchor="rm",
    )
    box(0, 268, 480, 52, "#0e1e2e")
    line([(240, 279), (240, 309)], RULE)
    for x, key, sign, color in [(18, "down", 1, BLUE), (258, "up", -1, MINT)]:
        if bottom == "disk":
            drive = (
                list(data["drives"])[0 if sign == 1 else 1]
                if len(data["drives"]) > (0 if sign == 1 else 1)
                else ""
            )
            if not drive:
                label(x + 85, 292, "—", 20, SOFT)
                continue
            free = data["drives"].get(drive)
            label(x, 292, drive + ":", 24, color, "segoeuib")
            label(
                x + 204,
                292,
                "—" if free is None else f"{free:.0f} ГБ своб.",
                20,
                INK,
                anchor="rm",
            )
            continue
        if bottom == "gpu":
            value = data["hotspot"] if sign == 1 else data["rpm"]
            unit = "°C" if sign == 1 else "об/мин"
            label(x, 292, "Hotspot" if sign == 1 else "GPU", 18, color, "segoeuib")
            label(
                x + 204,
                292,
                "—" if value is None else f"{value} {unit}",
                20,
                INK,
                anchor="rm",
            )
            continue
        line([(x + 10, 294 - sign * 11), (x + 10, 294 + sign * 10)], color, 3)
        line(
            [(x + 1, 294 + sign), (x + 10, 294 + sign * 10), (x + 19, 294 + sign)],
            color,
            3,
        )
        rate = data[key]
        unit = "Мбит/с"
        if rate is None:
            value = "–"
        elif 0 < rate < 1:
            value, unit = str(round(rate * 1000)), "Кбит/с"
        else:
            value = f"{rate:.1f}".replace(".", ",")
        label(x + 34, 292, value, 29, INK, "segoeuib")
        label(x + 204, 294, unit, 18, SOFT, anchor="rm")
    return canvas.resize((480, 320), Image.Resampling.LANCZOS)
