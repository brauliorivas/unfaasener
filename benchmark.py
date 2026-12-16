"""Analyze one ImageProcessing experiment from exported GCP and VM records."""

import argparse
import csv
import json
import math
import re
import statistics
from bisect import bisect_left
from datetime import datetime, timezone
from itertools import pairwise
from pathlib import Path

from sample_vm_cpu import CPU_LOG_NAME, CpuSample

GET_INPUT = "ImageProcessing_GetInput"
WORKERS = tuple(
    f"ImageProcessing_{name}"
    for name in ("Flip", "Rotate", "Filter", "Greyscale", "Resize")
)
RESIZE = WORKERS[-1]
TIMESTAMPS = ("T0_ns", "T1_ns", "T2_ns")
PUBLISH_FIELDS = (
    "function", "reqID", "placement", "attempt", "T2_ns",
    "handler_entry_unix_ns", "pubsub_publish_time", "pubsub_message_id",
    "publish_to_entry_ms",
)
EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)
CPU_AT_ENTRY = "vm_cpu_percent_at_entry"


def read_cpu_samples(path):
    with path.open(newline="", encoding="utf-8") as stream:
        reader = csv.DictReader(stream)
        if not set(CpuSample._fields).issubset(reader.fieldnames or ()):
            raise ValueError(f"Expected VM CPU sampler columns in {path}")
        try:
            samples = [
                CpuSample(*(int(row[field]) for field in CpuSample._fields))
                for row in reader
            ]
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Invalid VM CPU sample in {path} on line {reader.line_num}") from exc
    for earlier, later in pairwise(samples):
        busy = later.busy_ticks - earlier.busy_ticks
        total = later.total_ticks - earlier.total_ticks
        if later.perf_counter_ns <= earlier.perf_counter_ns or total <= 0 or not 0 <= busy <= total:
            raise ValueError(f"VM CPU samples in {path} have invalid timestamps or counter deltas")
    return samples


def cpu_percent(earlier, later):
    busy = later.busy_ticks - earlier.busy_ticks
    total = later.total_ticks - earlier.total_ticks
    return 100 * busy / total


def cpu_at_entry(samples, entered_ns):
    if not entered_ns or not entered_ns.isdecimal():
        return ""
    timestamp = int(entered_ns)
    if not samples[0].perf_counter_ns < timestamp <= samples[-1].perf_counter_ns:
        return ""
    index = bisect_left(samples, timestamp, lo=1, key=lambda sample: sample.perf_counter_ns)
    return f"{cpu_percent(samples[index - 1], samples[index]):.3f}"


def summarize_cpu(samples):
    heading = "\n## Offloaded VM CPU usage\n\n"
    if samples is None:
        return heading + f"No {CPU_LOG_NAME} was found alongside the first GCP log.\n"
    if len(samples) < 2:
        return heading + "At least two CPU samples are needed to calculate utilization.\n"

    first, last = samples[0], samples[-1]
    start = datetime.fromtimestamp(first.unix_ns / 1e9, tz=timezone.utc)
    end = datetime.fromtimestamp(last.unix_ns / 1e9, tz=timezone.utc)
    duration = (last.perf_counter_ns - first.perf_counter_ns) / 1e9
    peak = max(cpu_percent(earlier, later) for earlier, later in pairwise(samples))
    return (
        heading
        + f"**Average CPU usage {cpu_percent(first, last):.2f}%**. Peak sampled interval {peak:.2f}%.\n\n"
        + f"Capture from {start.isoformat(timespec='seconds')} to {end.isoformat(timespec='seconds')} "
        + f"({duration:.1f} seconds, {len(samples) - 1} intervals). "
        + "Usage is measured across all VM CPUs.\n"
    )


def log_fields(line):
    return dict(field.split("=", 1) for field in line.split() if "=" in field)


def gcp_handler_entries(paths):
    seen = set()
    for path in paths:
        entries = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(entries, list):
            raise ValueError(f"Expected a JSON array of Cloud Logging entries in {path}")
        for entry in entries:
            payload = entry.get("textPayload") or entry.get("jsonPayload", {}).get("message") or ""
            for line in payload.splitlines():
                if not line.startswith("Handler entry: "):
                    continue
                fields = log_fields(line)
                if not re.fullmatch(r"[0-9a-f]{32}", fields.get("reqID", "")):
                    continue
                fields["attempt"] = entry.get("labels", {}).get("execution_id", "")
                key = tuple(fields.get(name) for name in ("function", "reqID", "attempt", "T2_ns"))
                if key not in seen:
                    seen.add(key)
                    yield fields


def publish_measurement(fields, placement):
    row = {name: fields.get(name, "") for name in PUBLISH_FIELDS}
    row["placement"] = placement
    publish_time = row["pubsub_publish_time"]
    try:
        published = datetime.fromisoformat(publish_time.replace("Z", "+00:00"))
        if published.tzinfo is None:
            return row
        elapsed = published - EPOCH
        submicroseconds = re.search(r"\.(\d{7,9})", publish_time)
        publish_ns = (
            (elapsed.days * 86400 + elapsed.seconds) * 10**9
            + elapsed.microseconds * 1000
        )
        if submicroseconds:
            publish_ns += int(submicroseconds[1][6:].ljust(3, "0"))
        elapsed_ns = int(row["handler_entry_unix_ns"]) - publish_ns
    except ValueError:
        return row
    if elapsed_ns >= 0:
        row["publish_to_entry_ms"] = elapsed_ns / 1e6
    return row


def write_csv(path, columns, rows):
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def estimate_sample_size(startup_times, confidence=0.95, relative_margin=0.05):
    """Approximate valid observations needed to estimate the mean, using pilot SD."""
    if len(startup_times) < 2:
        return None
    mean = statistics.mean(startup_times)
    sd = statistics.stdev(startup_times)
    if mean <= 0 or sd == 0:
        return None
    z = statistics.NormalDist().inv_cdf((1 + confidence) / 2)
    return max(2, math.ceil((z * sd / (relative_margin * mean)) ** 2))


def vm_durations(row):
    try:
        t0, t1, t2 = (int(row[key]) for key in TIMESTAMPS)
    except (TypeError, ValueError):
        return None
    if row["status"] == "valid" and t0 <= t1 <= t2:
        return (t1 - t0) / 1e6, (t2 - t1) / 1e6, (t2 - t0) / 1e6
    return None


def mean_median(values):
    if not values:
        return "— / —"
    return f"{statistics.mean(values):.3f} / {statistics.median(values):.3f}"


def summarize(experiment_id, count, completed, vm_rows, publish_rows, confidence, relative_margin):
    lines = [
        f"# Experiment {experiment_id}",
        "",
        f"Workflows found in GetInput logs: {count}. Completion observed: {len(completed)}.",
        f"Completion not observed: {count - len(completed)}. Statistics use completed workflows.",
        "",
        "## VM startup",
        "",
        "Durations are in milliseconds. Preparation = T1 − T0, Python startup = T2 − T1, and total = T2 − T0.",
        "A missing VM row can also indicate that a worker ran on GCP.",
        "",
        "| Worker | Valid | Excluded | Workflows without a VM row | Preparation mean / median | Python mean / median | Startup mean / median | Startup SD | Estimated valid samples needed |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    estimates = []
    for worker in WORKERS:
        samples = [
            row for row in vm_rows if row["function"] == worker and row["reqID"] in completed
        ]
        valid = [durations for row in samples if (durations := vm_durations(row)) is not None]
        preparation, python_startup, startup = zip(*valid) if valid else ([], [], [])
        spread = f"{statistics.stdev(startup):.3f}" if len(startup) > 1 else "—"
        missing = len(completed - {row["reqID"] for row in samples})
        estimate = estimate_sample_size(startup, confidence, relative_margin)
        estimates.append(estimate)
        lines.append(
            f"| {worker} | {len(valid)} | {len(samples) - len(valid)} | {missing} | "
            f"{mean_median(preparation)} | {mean_median(python_startup)} | "
            f"{mean_median(startup)} | {spread} | {estimate if estimate is not None else 'N/A'} |"
        )
    lines += [
        "",
        f"Sample-size estimates use {confidence:.0%} confidence and a ±{relative_margin:.0%} relative margin around the mean.",
        "N/A means fewer than two valid samples, a nonpositive mean or zero observed variance.",
    ]
    if all(estimate is not None for estimate in estimates):
        lines.append(
            f"**Estimated total for a new run: {max(estimates)} workflows**, "
            "assuming comparable conditions and one independent valid VM measurement per worker per workflow."
        )
    else:
        lines.append("An overall request target requires an estimate for every VM worker.")
    lines += [
        "",
        "## Pub/Sub publish to handler entry",
        "",
        "Durations are in milliseconds, grouped by where each worker ran. "
        "These measurements use wall clocks and depend on clock synchronization.",
        "",
        "| Worker | Placement | Valid | Excluded | Mean / median |",
        "|---|---|---:|---:|---:|",
    ]
    for worker in WORKERS:
        for placement in ("gcp", "vm"):
            samples = [
                row["publish_to_entry_ms"] for row in publish_rows
                if row["function"] == worker and row["placement"] == placement
                and row["reqID"] in completed
            ]
            if samples:
                durations = [sample for sample in samples if sample != ""]
                lines.append(
                    f"| {worker} | {placement} | {len(durations)} | "
                    f"{len(samples) - len(durations)} | {mean_median(durations)} |"
                )
    return "\n".join(lines) + "\n"


def collect(args):
    entries = list(gcp_handler_entries(args.gcp_logs))
    if args.experiment_id is None:
        experiment_ids = {
            fields["experiment_id"] for fields in entries
            if fields.get("function") == GET_INPUT and fields.get("experiment_id")
        }
        if not experiment_ids:
            raise ValueError("No experiment ID found in GetInput logs.")
        if len(experiment_ids) > 1:
            choices = ", ".join(sorted(experiment_ids))
            raise ValueError(f"Multiple experiment IDs found ({choices}). Select one with --experiment-id.")
        args.experiment_id = next(iter(experiment_ids))

    requests = {
        fields["reqID"]: fields for fields in entries
        if fields.get("function") == GET_INPUT and fields.get("experiment_id") == args.experiment_id
    }
    if not requests:
        raise ValueError(f"No GetInput log entries found for experiment {args.experiment_id!r}.")

    publish_rows = [
        publish_measurement(fields, "gcp") for fields in entries
        if fields.get("function") in WORKERS and fields["reqID"] in requests
    ]
    if args.vm_log:
        with args.vm_log.open(encoding="utf-8", errors="replace") as stream:
            for line in stream:
                _, marker, fields_text = line.partition("Startup timing: ")
                if marker:
                    fields = log_fields(fields_text)
                    if fields.get("reqID") in requests and fields.get("function") in WORKERS:
                        publish_rows.append(publish_measurement(fields, "vm"))

    vm_rows = []
    vm_columns = ["function", "reqID", "attempt", *TIMESTAMPS, "status"]
    if args.vm_timings:
        with args.vm_timings.open(newline="", encoding="utf-8") as stream:
            reader = csv.DictReader(stream)
            if not set(vm_columns).issubset(reader.fieldnames or ()):
                raise ValueError(f"Expected startupMeasurements.csv columns in {args.vm_timings}")
            vm_columns = reader.fieldnames
            vm_rows = [row for row in reader if row["reqID"] in requests]

    completed = {
        row["reqID"] for row in [*publish_rows, *vm_rows]
        if row["function"] == RESIZE and (row.get("T2_ns") or "").isdecimal()
    }
    if args.outputs:
        # Flip adds the workflow ID to the filename carried through to Resize.
        with args.outputs.open(encoding="utf-8") as stream:
            for line in stream:
                name = line.strip().rsplit("/", 1)[-1]
                if name.startswith("resized-"):
                    match = re.search(r"([0-9a-f]{32})flip-left-right-", name)
                    if match and match[1] in requests:
                        completed.add(match[1])

    summary = summarize(
        args.experiment_id, len(requests), completed, vm_rows, publish_rows,
        args.confidence, args.relative_margin,
    )
    publish_columns = PUBLISH_FIELDS
    cpu_path = args.gcp_logs[0].with_name(CPU_LOG_NAME)
    cpu_samples = None
    if not args.no_cpu:
        if cpu_path.exists():
            cpu_samples = read_cpu_samples(cpu_path)
            vm_columns = [*vm_columns, CPU_AT_ENTRY]
            publish_columns = (*PUBLISH_FIELDS, CPU_AT_ENTRY)
            if len(cpu_samples) >= 2:
                for row in vm_rows:
                    row[CPU_AT_ENTRY] = cpu_at_entry(cpu_samples, row["T2_ns"])
                for row in publish_rows:
                    if row["placement"] == "vm":
                        row[CPU_AT_ENTRY] = cpu_at_entry(cpu_samples, row["T2_ns"])
        summary += summarize_cpu(cpu_samples)

    args.run.mkdir(parents=True, exist_ok=False)
    config = {
        key: str(value) if isinstance(value, Path) else value for key, value in vars(args).items()
    }
    config["gcp_logs"] = [str(path) for path in args.gcp_logs]
    if cpu_samples is not None:
        config["vm_cpu"] = str(cpu_path)
    (args.run / "config.json").write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
    outcomes = [
        {**fields, "status": "completed" if req_id in completed else "completion_not_observed"}
        for req_id, fields in sorted(requests.items())
    ]
    (args.run / "requests.json").write_text(json.dumps(outcomes, indent=2) + "\n", encoding="utf-8")
    write_csv(args.run / "measurements.csv", vm_columns, vm_rows)
    write_csv(args.run / "publish-to-entry.csv", publish_columns, publish_rows)
    (args.run / "summary.md").write_text(summary, encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", nargs="?", type=Path,
                        help="Experiment files directory. Writes results to its report/ subdirectory.")
    parser.add_argument("--experiment-id", help="Experiment ID. Inferred when the directory contains one.")
    parser.add_argument("--gcp-logs", action="append", type=Path,
                        help="Cloud Logging JSON export. Repeat for multiple files.")
    parser.add_argument("--vm-timings", type=Path, help="Optional startupMeasurements.csv")
    parser.add_argument("--vm-log", type=Path, help="Optional executionLogs.log")
    parser.add_argument("--no-cpu", action="store_true",
                        help=f"Skip analysis of {CPU_LOG_NAME} beside the first GCP log")
    parser.add_argument("--outputs", type=Path, help="Optional list of final Storage object names")
    parser.add_argument("--run", type=Path, help="New results directory. Defaults to DIRECTORY/report.")
    parser.add_argument("--confidence", type=float, default=0.95)
    parser.add_argument("--relative-margin", type=float, default=0.05)
    args = parser.parse_args()
    if not 0 < args.confidence < 1 or not 0 < args.relative_margin < 1:
        parser.error("Confidence and relative margin must be between 0 and 1.")
    try:
        if args.directory is not None:
            if not args.directory.is_dir():
                raise ValueError(f"Experiment directory does not exist: {args.directory}")
            if args.gcp_logs is None:
                args.gcp_logs = [args.directory / "getinput.json"]
                workers = args.directory / "workers.json"
                if workers.exists():
                    args.gcp_logs.append(workers)
            vm_timings = args.directory / "startupMeasurements.csv"
            if args.vm_timings is None and vm_timings.exists():
                args.vm_timings = vm_timings
            vm_log = args.directory / "executionLogs.log"
            if args.vm_log is None and vm_log.exists():
                args.vm_log = vm_log
            args.run = args.run or args.directory / "report"
        elif args.experiment_id is None or args.gcp_logs is None or args.run is None:
            raise ValueError("Pass an experiment directory or supply --experiment-id, --gcp-logs, and --run.")

        collect(args)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(f"Results: {args.run.resolve()}")


if __name__ == "__main__":
    main()
