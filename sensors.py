"""Local read-only sensors for Windows. AMD PMLog indices follow adl_defines.h."""

import ctypes as C
import os
import time
from collections import deque
from datetime import datetime
from pathlib import Path

import psutil


class Sensor(C.Structure):
    _fields_ = [("supported", C.c_int), ("value", C.c_int)]


class Metrics(C.Structure):
    _fields_ = [("size", C.c_int), ("sensors", Sensor * 256)]


class Radeon:
    def __init__(self):
        self.adl = C.WinDLL(
            str(Path(os.environ["SystemRoot"]) / "System32/atiadlxx.dll")
        )
        self.ctx = C.c_void_p()
        self.alloc = C.CFUNCTYPE(C.c_void_p, C.c_int)(("malloc", C.CDLL("msvcrt.dll")))
        if self.adl.ADL2_Main_Control_Create(self.alloc, 1, C.byref(self.ctx)):
            raise OSError("AMD ADL")
        count = C.c_int()
        self.adl.ADL2_Adapter_NumberOfAdapters_Get(self.ctx, C.byref(count))
        self.index = next(
            (i for i in range(count.value) if 19 in self.read_at(i)), None
        )
        if self.index is None:
            self.close()
            raise OSError("Radeon PMLog")

    def read(self):
        return self.read_at(self.index)

    def read_at(self, i):
        m = Metrics(C.sizeof(Metrics))
        r = self.adl.ADL2_New_QueryPMLogData_Get(self.ctx, i, C.byref(m))
        if not r:
            return {k: x.value for k, x in enumerate(m.sensors) if x.supported}
        return {}

    def close(self):
        self.adl.ADL2_Main_Control_Destroy(self.ctx)


class Sensors:
    def __init__(self):
        try:
            self.gpu = Radeon()
        except (OSError, AttributeError):
            self.gpu = None
        self.cpu_history = deque(maxlen=31)
        self.gpu_history = deque(maxlen=31)
        self.volumes = [
            p.mountpoint[0]
            for p in psutil.disk_partitions()
            if "fixed" in p.opts.lower() and p.mountpoint[1:2] == ":"
        ][:2]
        self.net = self.network()
        self.t0 = time.monotonic()
        psutil.cpu_percent(percpu=True)

    @staticmethod
    def network():
        return psutil.net_io_counters()

    def sample(self, bottom="net"):
        now = time.monotonic()
        dt = max(0.01, now - self.t0)
        self.t0 = now
        net = self.network()
        down = up = None
        if net and self.net:
            down = max(0, net.bytes_recv - self.net.bytes_recv) * 8e-6 / dt
            up = max(0, net.bytes_sent - self.net.bytes_sent) * 8e-6 / dt
        self.net = net
        if dt > 8:
            self.cpu_history.clear()
            self.gpu_history.clear()
        threads = psutil.cpu_percent(percpu=True)
        cpu = round(sum(threads) / len(threads))
        gpu = self.gpu.read() if self.gpu else {}
        load = gpu.get(19)
        if load is not None and not 0 <= load <= 100:
            load = None
        self.cpu_history.append(cpu)
        if load is None:
            self.gpu_history.clear()
        else:
            self.gpu_history.append(load)
        ram = psutil.virtual_memory()
        drives = {}
        if bottom == "disk":
            for drive in self.volumes:
                try:
                    drives[drive] = psutil.disk_usage(drive + ":/").free / 2**30
                except OSError:
                    drives[drive] = None
        return {
            "clock": datetime.now(),
            "cpu": cpu,
            "threads": threads,
            "gpu": load,
            "hotspot": gpu.get(27),
            "rpm": gpu.get(14),
            "drives": drives,
            "temp": gpu.get(8),
            "watts": gpu.get(23),
            "cpu_line": list(self.cpu_history),
            "gpu_line": list(self.gpu_history),
            "mem": (ram.total - ram.available) / 2**30,
            "total": round(ram.total / 2**30),
            "down": down,
            "up": up,
        }

    def close(self):
        if self.gpu:
            self.gpu.close()
