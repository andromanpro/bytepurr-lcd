"""XuanFang A11 USB CDC transport. Only the matching HELLO reply enables drawing."""

import struct
import time
import winreg
from contextlib import contextmanager

from PIL import Image, ImageChops
from serial import Serial
from serial.tools.list_ports import comports

VID_PID = (0x1A86, 0x5722)
SIZE = (480, 320)
DEVICE = (
    r"SYSTEM\CurrentControlSet\Enum\USB\VID_1A86&PID_5722\2017-2-25\Device Parameters"
)


def find_port():
    ports = [p.device for p in comports() if (p.vid, p.pid) == VID_PID]
    if not ports:
        return None
    if len(ports) != 1:
        raise OSError("Найдено несколько устройств 1A86:5722")
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, DEVICE) as key:
        name, _ = winreg.QueryValueEx(key, "PortName")
    if name != ports[0]:
        raise OSError("Порт не соответствует XuanFang")
    return name


@contextmanager
def connect():
    port = find_port()
    if not port:
        raise OSError("Экран не найден")
    with Serial(port, 115200, timeout=1.5, write_timeout=2, rtscts=True) as device:
        device.reset_input_buffer()
        device.write(bytes.fromhex("ca 48 45 4c 4c 4f 00 00 00 ca"))
        if device.read(10) != bytes.fromhex("ca 48 45 4c 4c 4f 0a 11 00 ca"):
            raise OSError("Ожидался XuanFang A11")
        device.write(bytes.fromhex("cb 01 00 00 00 00 00 00 00 cb"))
        yield device


def brightness(link, level):
    link.write(struct.pack(">BB7xB", 0xCE, level, 0xCE))


def rgb565(image):
    """Build the two bytes of each 5:6:5 pixel with Pillow channel lookup tables."""
    red, green, blue = image.split()
    high = ImageChops.add(
        red.point([n & 248 for n in range(256)]),
        green.point([n >> 5 for n in range(256)]),
    )
    low = ImageChops.add(
        green.point([(n & 28) << 3 for n in range(256)]),
        blue.point([n >> 3 for n in range(256)]),
    )
    buf = bytearray(image.width * image.height * 2)
    buf[::2] = high.tobytes()
    buf[1::2] = low.tobytes()
    return buf


def updates(frame, previous):
    if previous is None:
        yield (0, 0, *SIZE)
        return
    changes = ImageChops.difference(frame, previous)
    for y0, y1, step in [
        (0, 56, 240),
        (56, 216, 240),
        (216, 268, 480),
        (268, 320, 240),
    ]:
        for x in range(0, 480, step):
            box = changes.crop((x, y0, x + step, y1)).getbbox()
            if box:
                # A row spans an integral number of 64-byte USB packets.
                left, t, r, b = box
                yield ((x + left) // 32 * 32, y0 + t, (x + r + 31) // 32 * 32, y0 + b)


def show(link, frame, flip=False, previous=None):
    if frame.size != SIZE or frame.mode != "RGB":
        raise ValueError("Expected RGB 480x320")
    for left, t, r, b in updates(frame, previous):
        tile = frame.crop((left, t, r, b))
        if flip:
            tile = tile.transpose(Image.Transpose.ROTATE_180)
            left, t, r, b = 480 - r, 320 - b, 480 - left, 320 - t
        payload = memoryview(rgb565(tile))
        link.write(struct.pack(">B4HB", 204, left, t, r - 1, b - 1, 204))
        for offset in range(0, len(payload), 3840):
            link.write(payload[offset : offset + 3840])
        # Let the controller finish drawing before issuing the next command.
        time.sleep(0.055)
