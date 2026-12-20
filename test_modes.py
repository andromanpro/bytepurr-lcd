"""Mode and data checks, no live API requests or hardware access."""

import tkinter as tk
import unittest
from datetime import datetime
from unittest.mock import patch

import scenes
import screen
from breaks import Breaks
from engine import Options, Worker
from panel import Panel
from test_app import VirtualScreen, sample


class Modes(unittest.TestCase):
    def test_reminder_and_idle(self):
        pauses = Breaks()
        for t in range(1, 1801):
            self.assertFalse(pauses.tick(30, True, t, 10))
        self.assertTrue(pauses.tick(30, True, 1801, 10))
        pauses.action = "later"
        self.assertFalse(pauses.tick(30, True, 1802, 20))
        for t in range(1803, 2102):
            self.assertFalse(pauses.tick(30, True, t, 0))
        self.assertTrue(pauses.tick(30, True, 2102, 1))
        self.assertFalse(pauses.tick(30, True, 2192, 1))
        self.assertEqual(pauses.active, 0)
        pauses.tick(30, True, 2195, 0)
        self.assertGreater(pauses.active, 0)
        self.assertFalse(pauses.tick(30, True, 2196, 130))
        self.assertEqual(pauses.active, 0)

    def test_manual(self):
        pauses = Breaks(action="now")
        self.assertTrue(pauses.tick(0, True, 10, 0))
        self.assertFalse(pauses.tick(0, True, 100, 0))
        self.assertFalse(pauses.tick(0, True, 3986, 0))
        self.assertFalse(pauses.tick(45, False, 5000, 2))

    def test_rotation_preserves_manual_choice(self):
        w = Worker(Options(mode="retro", cycle=30))
        self.assertEqual(
            [w.select_mode(w.since + i * 30, 0) for i in range(4)],
            ["retro", "pet", "system", "retro"],
        )
        w.change(mode="night")
        self.assertEqual(w.select_mode(w.since + 600, 0), "night")
        w.cue("now")
        self.assertEqual(w.select_mode(w.since + 601, 0), "move")
        w.cue("done")
        self.assertEqual(w.select_mode(w.since + 602, 0), "night")

    @patch("screen.time.sleep")
    def test_all_modes(self, delay):
        screens = set()
        for mode in scenes.TITLES:
            pause = Breaks()
            frame = scenes.scene(mode, sample(), Options(), pause, 4, 0)
            self.assertEqual(frame.size, (480, 320))
            self.assertEqual(frame.mode, "RGB")
            screens.add(frame.tobytes())
            sim = VirtualScreen()
            screen.show(sim, frame, True)
            new = scenes.scene(
                mode,
                sample(cpu=55, clock=datetime(2026, 12, 20)),
                Options(),
                pause,
                7,
                130,
            )
            screen.show(sim, new, True, frame)
            self.assertIsNone(sim.target)
            check = VirtualScreen()
            screen.show(check, new, True)
            self.assertEqual(sim.pixels.tobytes(), check.pixels.tobytes())
        self.assertEqual(len(screens), 5)

    def test_controls(self):
        root = tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        w = Worker(Options())
        ui = Panel(root, w)
        for key in scenes.TITLES:
            ui.mode_buttons[key].invoke()
            root.update_idletasks()
            self.assertEqual(key, w.options.mode)
            self.assertEqual(root.state(), "withdrawn")
            ui.update_status()
        ui.groups["reminder"][30].invoke()
        self.assertEqual(w.options.reminder, 30)
        root.after_cancel(ui.save_job)


if __name__ == "__main__":
    unittest.main()
