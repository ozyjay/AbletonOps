"""Best-effort sampling of workstation counters during a trial."""
import csv
import os
import subprocess
from threading import Event, Thread
from time import monotonic

GPU = ("gpu_used_mib", "gpu_total_mib", "gpu_percent", "gpu_celsius", "gpu_watts")
WINDOWS = ("cpu_percent", "ram_available_bytes", "ram_committed_bytes",
           "pages_input_per_second", "pages_output_per_second")
COUNTERS = (r"\Processor(_Total)\% Processor Time", r"\Memory\Available Bytes",
            r"\Memory\Committed Bytes", r"\Memory\Pages Input/sec", r"\Memory\Pages Output/sec")


def read_counters(command, fields, *, timestamp=False):
    values = dict.fromkeys(fields)
    try:
        output = subprocess.check_output(command, text=True, stderr=subprocess.DEVNULL, timeout=3)
    except (OSError, subprocess.SubprocessError, UnicodeError):
        return values
    for row in csv.reader(output.splitlines(), skipinitialspace=True):
        data = row[1:] if timestamp else row
        if len(data) == len(fields) and (not timestamp or "/" in row[0]):
            for field, value in zip(fields, data, strict=True):
                try:
                    values[field] = float(value)
                except ValueError:
                    pass
            break
    return values


class Samples:
    def __init__(self):
        self.rows = []
        self.stop = Event()
        self.thread = Thread(target=self.collect, daemon=True)

    def collect(self):
        while not self.stop.is_set():
            start = monotonic()
            gpu = read_counters(["nvidia-smi",
                                 "--query-gpu=memory.used,memory.total,utilization.gpu,temperature.gpu,power.draw",
                                 "--format=csv,noheader,nounits"], GPU)
            host = (read_counters(["typeperf", *COUNTERS, "-sc", "1"], WINDOWS, timestamp=True)
                    if os.name == "nt" else dict.fromkeys(WINDOWS))
            self.rows.append({"sample_start": start, "sample_end": monotonic()} | gpu | host)
            self.stop.wait(max(0, 1.0 - (monotonic() - start)))

    def __enter__(self):
        self.thread.start()
        return self.rows

    def __exit__(self, *_):
        self.stop.set()
        self.thread.join()
