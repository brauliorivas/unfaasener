"""Record whole-VM CPU counters on the Linux host running offloaded workers."""

import argparse
import csv
import signal
import time
from pathlib import Path
from typing import NamedTuple

CPU_LOG_NAME = "vm-cpu.csv"


class CpuSample(NamedTuple):
    unix_ns: int
    perf_counter_ns: int
    busy_ticks: int
    total_ticks: int


def sample_cpu():
    with open("/proc/stat", encoding="ascii") as stream:
        fields = stream.readline().split()
    if len(fields) < 9 or fields[0] != "cpu":
        raise ValueError("Expected aggregate CPU counters in /proc/stat.")
    # Guest time is already included in user and nice. I/O wait and steal
    # consume elapsed CPU capacity without executing work inside the VM.
    user, nice, system, idle, iowait, irq, softirq, steal = map(int, fields[1:9])
    busy = user + nice + system + irq + softirq
    return CpuSample(time.time_ns(), time.perf_counter_ns(), busy, busy + idle + iowait + steal)


def record_cpu(path):
    stopped = False

    def stop(signum, frame):
        nonlocal stopped
        stopped = True

    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", newline="", encoding="utf-8") as output:
        writer = csv.writer(output)
        writer.writerow(CpuSample._fields)
        writer.writerow(sample_cpu())
        output.flush()
        print(f"Recording VM CPU in {path}. Press Ctrl+C after the experiment finishes.", flush=True)
        while not stopped:
            time.sleep(1)
            writer.writerow(sample_cpu())
            output.flush()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", nargs="?", type=Path, default=Path(CPU_LOG_NAME))
    args = parser.parse_args()
    try:
        record_cpu(args.output)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
