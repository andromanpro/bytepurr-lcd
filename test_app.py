"""Offline checks. No serial port or startup settings are changed."""

import struct
import unittest
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image

import screen
from dashboard import render
from engine import Options


def sample(**changes):
    data = {
        "clock": datetime(2026, 12, 19, 23, 59, 59),
        "cpu": 100,
        "gpu": 100,
        "cpu_line": list(range(70, 101)),
        "gpu_line": [100, 0, 100, 0],
        "threads": [25, 50, 75, 100] * 4,
        "temp": 100,
        "watts": 149,
        "mem": 31.9,
        "total": 32,
        "up": 999.7,
        "down": 0.245,
        "hotspot": 110,
        "rpm": 2345,
        "drives": {"C": 22, "D": 987},
    }
    return dict(data, **changes)


class VirtualScreen:
    """Decode the actual byte stream, including inclusive rectangle coordinates."""

    def __init__(self):
        self.pixels = Image.new("RGB", (480, 320))
        self.pending = bytearray()
        self.target = None
        self.count = 0

    def write(self, data):
        if self.target is None:
            code, x, y, x1, y1, end = struct.unpack(">B4HB", data)
            assert code == end == 0xCC and x <= x1 < 480 and y <= y1 < 320
            self.target = (x, y, x1 + 1, y1 + 1)
            self.expected = (x1 + 1 - x) * (y1 + 1 - y) * 2
        else:
            self.pending.extend(data)
            assert len(self.pending) <= self.expected
            if len(self.pending) == self.expected:
                x, y, x1, y1 = self.target
                rgb = bytearray()
                for (v,) in struct.iter_unpack(">H", self.pending):
                    rgb.extend(((v >> 8) & 248, (v >> 3) & 252, (v << 3) & 248))
                self.pixels.paste(
                    Image.frombytes("RGB", (x1 - x, y1 - y), bytes(rgb)), (x, y)
                )
                self.target = None
                self.count += 1
                self.pending = bytearray()


class TestMonitor(unittest.TestCase):
    @patch("screen.time.sleep")
    def test_partial_frames(self, _sleep):
        a = render(sample())
        b = render(
            sample(
                cpu=3,
                gpu=0,
                clock=datetime(2026, 12, 20),
                up=0.02,
                down=52.31,
                mem=9,
                temp=49,
                threads=[0] * 16,
                cpu_line=[3, 5],
                gpu_line=[40, 0],
            )
        )
        c = render(sample(gpu=None, temp=None, watts=None, rpm=None), "ice", "gpu")
        d = render(sample(drives={}), "sunset", "disk")
        for flip in (False, True):
            sim = VirtualScreen()
            previous = None
            for frame in [a, b, c, d, d]:
                before = sim.count
                screen.show(sim, frame, flip, previous)
                self.assertIsNone(sim.target)
                if frame is previous:
                    self.assertEqual(sim.count, before)
                rgb = frame.point(
                    [i & 248 for i in range(256)]
                    + [i & 252 for i in range(256)]
                    + [i & 248 for i in range(256)]
                )
                if flip:
                    rgb = rgb.transpose(Image.Transpose.ROTATE_180)
                self.assertEqual(sim.pixels.tobytes(), rgb.tobytes())

    @patch("screen.time.sleep")
    def test_primaries(self, _sleep):
        sim = VirtualScreen()
        img = Image.new("RGB", (480, 320))
        for i, col in enumerate(("red", "lime", "blue")):
            img.paste(col, (i, 0, i + 1, 1))
        screen.show(sim, img)
        self.assertEqual(
            [sim.pixels.getpixel((x, 0)) for x in range(3)],
            [(248, 0, 0), (0, 252, 0), (0, 0, 248)],
        )

    @patch("screen.Serial")
    @patch("screen.comports")
    def test_wrong_device(self, ports, opening):
        foreign = SimpleNamespace(vid=0x1234, pid=0x1234, device="COM7")
        a11 = SimpleNamespace(vid=0x1A86, pid=0x5722, device="COM8")
        for devices in ([], [foreign], [a11, a11]):
            ports.return_value = devices
            with self.assertRaises(OSError), screen.connect():
                self.fail()
        opening.assert_not_called()

    @patch("screen.Serial")
    @patch("screen.find_port", return_value="COM7")
    def test_handshake(self, name, opening):
        pipe = opening.return_value.__enter__.return_value
        for bad in [b"", b"bad", b"\xcaHELLO\x0a\x01\x00\xca"]:
            pipe.read.return_value = bad
            pipe.write.reset_mock()
            with self.assertRaises(OSError), screen.connect():
                self.fail()
            pipe.write.assert_called_once_with(b"\xcaHELLO\0\0\0\xca")
        pipe.read.return_value = b"\xcaHELLO\x0a\x11\x00\xca"
        with screen.connect() as link:
            self.assertIs(link, pipe)
            screen.brightness(link, 114)
            pipe.write.assert_called_with(b"\xce\x72" + bytes(7) + b"\xce")

    def test_invalid_settings(self):
        for wrong in [
            {"brightness": 256},
            {"rotate180": 1},
            {"interval": 0},
            {"bottom": "unknown"},
            {"theme": "unknown"},
        ]:
            with self.assertRaises(ValueError):
                Options(**wrong)

    def test_reconnect_after_unplug(self):
        from contextlib import contextmanager

        from engine import Worker

        w = Worker(Options())
        opened, closed, frames = [], [], []

        @contextmanager
        def fake_link():
            name = "COM7" if not opened else "COM9"
            opened.append(name)
            try:
                yield SimpleNamespace(port=name)
            finally:
                closed.append(name)

        def transmit(link, frame, flip, previous):
            frames.append((link.port, previous))
            if len(frames) == 1:
                w.retry()
                raise OSError("USB disconnected in test")
            w.stop()

        with (
            patch("engine.connect", fake_link),
            patch("engine.show", transmit),
            patch("engine.brightness"),
            patch("engine.Sensors") as sensors,
            self.assertLogs(level="WARNING"),
        ):
            sensors.return_value.sample.return_value = sample()
            w._stream()
        self.assertEqual(opened, ["COM7", "COM9"])
        self.assertEqual(closed, opened)
        self.assertEqual(frames, [("COM7", None), ("COM9", None)])
        self.assertEqual(w.frames, 1)

    def test_controls_withdrawn(self):
        import tkinter as tk

        from engine import Worker
        from panel import Panel

        root = tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        w = Worker(Options())
        w.frame = render(sample())
        ui = Panel(root, w)
        root.update_idletasks()
        self.assertEqual(root.state(), "withdrawn")
        self.assertEqual((ui.photo.width(), ui.photo.height()), (480, 320))
        for group, buttons in ui.groups.items():
            for value, button in buttons.items():
                button.invoke()
                self.assertEqual(getattr(w.options, group), value)
        ui.set_light("100")
        self.assertEqual(w.options.brightness, 255)
        ui.toggle.invoke()
        self.assertFalse(w.enabled)
        self.assertTrue(w.wake.is_set())
        root.after_cancel(ui.save_job)
        self.assertEqual(root.state(), "withdrawn")


if __name__ == "__main__":
    unittest.main()
