"""List Azure app/function pairs and export an ImageProcessing replay config."""

import argparse
import csv
import json
import math
from collections import Counter
from itertools import pairwise
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TRACE_DIR = ROOT / "trace"
SOURCE = TRACE_DIR / "AzureFunctionsInvocationTraceForTwoWeeksJan2021.txt"
INVENTORY = TRACE_DIR / "app-functions.csv"
FIELDS = ["app", "func", "end_timestamp", "duration"]


def trace_rows():
    with SOURCE.open(newline="", encoding="utf-8") as stream:
        rows = csv.reader(stream)
        if next(rows, None) != FIELDS:
            raise ValueError(f"Unexpected Azure trace columns in {SOURCE}.")
        yield from rows


def list_pairs():
    counts = Counter((app, func) for app, func, _, _ in trace_rows())
    ordered = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    with INVENTORY.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(["pair_id", "app", "func", "invocations"])
        for pair_id, ((app, func), count) in enumerate(ordered, start=1):
            writer.writerow([pair_id, app, func, count])
    print(f"Wrote {len(ordered)} app/function pairs to {INVENTORY}")


def find_pair(pair_id):
    with INVENTORY.open(newline="", encoding="utf-8") as stream:
        for row in csv.DictReader(stream):
            if row["pair_id"] == str(pair_id):
                return row["app"], row["func"]
    raise ValueError(f"Pair {pair_id} is not in {INVENTORY}.")


def export_replay(pair_id, start, end, limit, speed=1.0):
    app, func = find_pair(pair_id)
    starts = []
    for row_app, row_func, end_time, duration in trace_rows():
        if row_app != app or row_func != func:
            continue
        timestamp = float(end_time) - float(duration)
        if (start is None or timestamp >= start) and (end is None or timestamp < end):
            starts.append(timestamp)
    starts.sort()
    if limit is not None:
        starts = starts[:limit]
    if not starts:
        raise ValueError(f"Pair {pair_id} has no invocations in the selected window.")

    origin = starts[0] if start is None else start
    # FaaSProfiler excludes events at t=0. Shift the whole schedule by one second.
    gaps = [1 + (starts[0] - origin) / speed]
    gaps.extend((later - earlier) / speed for earlier, later in pairwise(starts))
    scheduled_end = sum(gaps)
    if not math.isfinite(scheduled_end):
        raise ValueError("--speed is too small for the selected trace.")

    config = json.loads((ROOT / "trace.json").read_text(encoding="utf-8"))
    config["test_name"] = f"imageprocessing-replay-{pair_id}"
    duration_seconds = math.ceil(scheduled_end) + 1
    days, remainder = divmod(duration_seconds, 86400)
    hours, remainder = divmod(remainder, 3600)
    minutes, seconds = divmod(remainder, 60)
    config["test_duration_in_seconds"] = duration_seconds
    config["estimated_test_duration"] = f"{days:02d}:{hours:02d}:{minutes:02d}:{seconds:02d}"
    config["instances"]["image_processing"]["interarrivals_list"] = gaps
    config["azure_trace"] = {
        "file": SOURCE.name,
        "app": app,
        "func": func,
        "start": start,
        "end": end,
        "limit": limit,
        "speed": speed,
    }
    output = TRACE_DIR / f"replay-{pair_id}.json"
    output.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {len(gaps)} scheduled requests to {output}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list", help="Write trace/app-functions.csv")
    export = commands.add_parser("export", help="Write trace/replay-PAIR_ID.json")
    export.add_argument("pair_id", type=int, help="Pair ID from app-functions.csv")
    export.add_argument(
        "--start",
        type=float,
        help="Include estimated starts at or after this trace second",
    )
    export.add_argument(
        "--end", type=float, help="Include estimated starts before this trace second"
    )
    export.add_argument(
        "--limit", type=int, help="Keep only the earliest N invocations in the window"
    )
    export.add_argument(
        "--speed",
        type=float,
        default=1.0,
        help="Replay rate multiplier (default: 1.0, use 2.0 for twice the rate)",
    )
    args = parser.parse_args()

    try:
        if args.command == "list":
            list_pairs()
        else:
            if args.limit is not None and args.limit < 1:
                parser.error("--limit must be positive.")
            if any(
                value is not None and not math.isfinite(value)
                for value in (args.start, args.end)
            ):
                parser.error("--start and --end must be finite.")
            if (
                args.start is not None
                and args.end is not None
                and args.start >= args.end
            ):
                parser.error("--end must be later than --start.")
            if not math.isfinite(args.speed) or args.speed <= 0:
                parser.error("--speed must be finite and greater than zero.")
            export_replay(args.pair_id, args.start, args.end, args.limit, args.speed)
    except (OSError, ValueError, KeyError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
