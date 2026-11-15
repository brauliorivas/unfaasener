"""Run sequential ImageProcessing workflows and collect their startup measurements."""

import argparse
import csv
import io
import json
import math
import re
import statistics
import subprocess
import sys
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

WORKERS = [
    f"ImageProcessing_{name}"
    for name in ("Flip", "Rotate", "Filter", "Greyscale", "Resize")
]


def now():
    return datetime.now(UTC).isoformat()


def command(*args, timeout=60, **kwargs):
    return subprocess.run(
        args, check=True, capture_output=True, text=True, timeout=timeout, **kwargs
    ).stdout.strip()


def save(path, value):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, indent=2) + "\n")
    temporary.replace(path)


def send_request(config, payload):
    """Send once and return the HTTP execution ID; never retry a submission."""
    token = command("gcloud", "auth", "print-identity-token")
    request = Request(
        config["url"],
        json.dumps(payload).encode(),
        {"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
    )
    with urlopen(request, timeout=60) as response:
        return response.read().decode().strip()


def find_request(config, execution_id):
    """Look up one submission's workflow ID and route, without waiting internally."""
    query = (
        'resource.type="cloud_function" AND '
        'resource.labels.function_name="ImageProcessing_GetInput" AND '
        f"labels.execution_id={json.dumps(execution_id)}"
    )
    entries = json.loads(
        command(
            "gcloud",
            "logging",
            "read",
            query,
            f"--project={config['project']}",
            "--limit=100",
            "--format=json",
        )
    )
    text = "\n".join(entry.get("textPayload", "") for entry in entries)
    ids = set(
        re.findall(
            r"Handler entry: function=ImageProcessing_GetInput reqID=([0-9a-f]{32})\b",
            text,
        )
    )
    routes = set(re.findall(r"Routing:::::\s*([0A-Z]+)", text))
    if len(ids) > 1:
        raise RuntimeError("Ambiguous workflow request ID in GetInput logs")
    return {
        "reqID": next(iter(ids), None),
        "route": next(iter(routes)) if len(routes) == 1 else None,
        "getinput_logs": entries,
    }


def check_completion(config, request_ids):
    """Check a list of workflow IDs in one bucket listing; no waiting or sending."""
    if any(not re.fullmatch(r"[0-9a-f]{32}", req_id) for req_id in request_ids):
        raise ValueError("Expected resolved workflow request IDs")
    token = command("gcloud", "auth", "print-access-token")
    names, page = [], ""
    while True:
        query = urlencode(
            {
                "prefix": "resized-",
                "pageToken": page,
                "fields": "items(name),nextPageToken",
            }
        )
        url = (
            f"https://storage.googleapis.com/storage/v1/b/{config['bucket']}/o?{query}"
        )
        with urlopen(
            Request(url, headers={"Authorization": f"Bearer {token}"}), timeout=30
        ) as response:
            listing = json.load(response)
        names.extend(item["name"] for item in listing.get("items", []))
        page = listing.get("nextPageToken")
        if not page:
            break
    checked_at = now()
    results = {}
    for req_id in request_ids:
        matches = [name for name in names if req_id in name]
        results[req_id] = {
            "status": "completed" if matches else "output_not_found",
            "checked_at": checked_at,
            "outputs": [f"gs://{config['bucket']}/{name}" for name in matches],
        }
    return results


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


def collect(config, folder, requests):
    """Save this run's timing rows and write a readable report."""
    host, remote = config["host"], "~/unfaasener"
    raw = command(
        "ssh",
        "-o",
        "BatchMode=yes",
        host,
        f"cat {remote}/host-agents/execution-agent/data/startupMeasurements.csv",
    )
    reader = csv.DictReader(io.StringIO(raw))
    ids = {request["reqID"] for request in requests if request.get("reqID")}
    rows = [row for row in reader if row["reqID"] in ids]
    with (folder / "measurements.csv").open("w") as stream:
        writer = csv.DictWriter(stream, fieldnames=reader.fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    completed = sum(r["status"] == "completed" for r in requests)
    completed_ids = {r["reqID"] for r in requests if r["status"] == "completed" and r.get("reqID")}
    confidence = config.get("confidence", 0.95)
    relative_margin = config.get("relative_margin", 0.05)
    estimates = []
    lines = [
        f"# Benchmark: {folder.name}",
        "",
        f"Requested: {config['requests']}; submissions recorded: {len(requests)}; completed: {completed}.",
        f"Unresolved workflow IDs: {sum(not r.get('reqID') for r in requests)}.",
        f"Workflows not observed completed: {len(requests) - completed}; excluded from the analysis below.",
        "Statistics, missing-row counts and sample-size estimates use only completed workflows.",
        "",
        "Times are milliseconds. Preparation = T1 - T0; Python = T2 - T1; startup = T2 - T0. Startup SD is the sample standard deviation of startup times; n=1 has no estimate.",
        "",
        f"Sample-size targets: {confidence:.0%} confidence per worker (significance level alpha = {1-confidence:.0%}), with a ±{relative_margin:.0%} relative margin around the mean startup time.",
        "",
        "| Worker | Valid | Excluded | Requests without a row | Preparation mean | Python mean | Startup mean | Startup SD | Estimated valid samples needed |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for worker in WORKERS:
        samples = [row for row in rows if row["function"] == worker and row["reqID"] in completed_ids]
        valid = []
        for row in samples:
            try:
                t0, t1, t2 = (int(row[key]) for key in ("T0_ns", "T1_ns", "T2_ns"))
                if row["status"] == "valid" and t0 <= t1 <= t2:
                    valid.append(((t1 - t0) / 1e6, (t2 - t1) / 1e6, (t2 - t0) / 1e6))
            except ValueError, TypeError:
                pass
        means = [
            f"{statistics.mean(s[i] for s in valid):.3f}" if valid else "—"
            for i in range(3)
        ]
        spread = (
            f"{statistics.stdev(s[2] for s in valid):.3f}" if len(valid) > 1 else "—"
        )
        missing = len(completed_ids - {row["reqID"] for row in samples})
        estimate = estimate_sample_size([s[2] for s in valid], confidence, relative_margin)
        estimates.append(estimate)
        lines.append(
            f"| {worker} | {len(valid)} | {len(samples) - len(valid)} | {missing} | {' | '.join(means)} | {spread} | {estimate if estimate is not None else 'N/A'} |"
        )
    lines += [
        "",
        "Estimate: N = ceil((z × SD / (relative margin × mean))²), minimum 2. At 95% confidence, z ≈ 1.96.",
        "N/A: fewer than two valid observations, nonpositive mean, or zero observed SD. More pilot data is needed.",
        "",
    ]
    if all(n is not None for n in estimates):
        lines.append(f"**Estimated target for a new run: {max(estimates)} whole-workflow requests**, "
                     "using the largest worker estimate, provided each request yields one valid observation per worker.")
    else:
        lines.append("**No overall request target yet:** at least one worker lacks an estimable sample size.")
    lines += [
        "This is the total for a new run, not an additional count. Missing/excluded measurements may require more submissions.",
        "Significance sets confidence; relative margin sets precision. This estimates a mean, not power for a comparison test.",
        "Approximate, not guaranteed: assumes independent samples, stable conditions and a normal approximation. Estimate separately by state/session when conditions differ.",
        "Formula reference: [NIST sample-size guidance](https://www.itl.nist.gov/div898/handbook/ppc/section3/ppc333.htm).",
        "",
        "Missing rows do not prove a host failure. Completion is checked independently in Storage.",
        "This run lets container state evolve; it is not a controlled four-state comparison.",
    ]
    (folder / "summary.md").write_text("\n".join(lines) + "\n")


def run_benchmark(config, folder):
    """Run one sequential experiment. An existing folder is never overwritten."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=False)
    save(folder / "config.json", config)
    requests, error = [], None
    save(folder / "requests.json", requests)
    try:
        for index in range(config["requests"]):
            record = {
                "number": index + 1,
                "submitted_at": now(),
                "reqID": None,
                "execution_id": None,
                "status": "submitting",
            }
            requests.append(record)
            save(folder / "requests.json", requests)
            try:
                deadline = time.monotonic() + config["timeout"]
                record["execution_id"] = send_request(config, {"message": config["image"]})
                record["status"] = "submitted"
                save(folder / "requests.json", requests)
                while time.monotonic() < deadline:
                    if not record.get("reqID"):
                        record.update(find_request(config, record["execution_id"]))
                    if record.get("reqID"):
                        try:
                            record.update(
                                check_completion(config, [record["reqID"]])[record["reqID"]]
                            )
                        except (TimeoutError, URLError) as exc:
                            if isinstance(exc, URLError) and not isinstance(exc.reason, TimeoutError):
                                raise
                            record["last_check_error"] = str(exc)
                            record["last_check_error_at"] = now()
                            print("Image check timed out; will check again within the workflow deadline.", flush=True)
                    save(folder / "requests.json", requests)
                    if record["status"] == "completed":
                        break
                    time.sleep(
                        min(config["poll_interval"], max(0, deadline - time.monotonic()))
                    )
                else:
                    record["status"] = (
                        "not_completed_within_deadline"
                        if record["reqID"]
                        else "request_id_unresolved"
                    )
                    record["error"] = f"Workflow completion was not observed within {config['timeout']} seconds."
            except Exception as exc:  # noqa: BLE001 -- Record this request's failure and continue.
                record["status"] = "failed"
                record["error"] = str(exc)
            save(folder / "requests.json", requests)
            print(
                f"{index + 1}/{config['requests']} {record['status']}: {record['reqID'] or 'unknown request ID'}",
                flush=True,
            )

    except (Exception, KeyboardInterrupt) as exc:  # noqa: BLE001 -- Always preserve partial runs.
        error = str(exc) or "Interrupted"
        if requests:
            requests[-1]["error"] = error
    finally:
        save(folder / "requests.json", requests)
        if requests:
            try:
                time.sleep(3)  # Allow the final handler output to reach the host CSV.
                collect(config, folder, requests)
            except Exception as exc:  # noqa: BLE001 -- Record collection failures too.
                error = f"{error or ''} Collection error: {exc}".strip()
        save(
            folder / "result.json",
            {
                "finished_at": now(),
                "error": error,
                "status": "partial" if error else "completed",
            },
        )
    if error:
        print(error, file=sys.stderr)
    print(f"Results: {folder.resolve()}")
    return 1 if error else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--host",
        required=True,
        help="SSH user@host for collecting measurements",
    )
    parser.add_argument("--run", required=True, type=Path, help="New result folder")
    parser.add_argument("--requests", type=int, default=100)
    parser.add_argument("--image", default="test.png")
    parser.add_argument(
        "--timeout",
        type=float,
        default=1200,
        help="Completion timeout per request, seconds",
    )
    parser.add_argument("--poll-interval", type=float, default=60)
    parser.add_argument("--confidence", type=float, default=0.95,
                        help="Confidence level for sample-size estimates (default: 0.95)")
    parser.add_argument("--relative-margin", type=float, default=0.05,
                        help="Relative margin for the estimated mean (default: 0.05 = 5%%)")
    args = parser.parse_args()
    if not 0 < args.confidence < 1 or not 0 < args.relative_margin < 1:
        parser.error("Confidence and relative margin must be between 0 and 1")
    config = vars(args).copy()
    del config["run"]
    config.update(
        project="serverless-research-espol",
        url="https://northamerica-northeast1-serverless-research-espol.cloudfunctions.net/ImageProcessing_GetInput",
        bucket="serverless-research-espol-imageprocessingworkflowstorage",
        created_at=now(),
        run_id=uuid.uuid4().hex,
        sender_python=sys.version,
        sender_gcloud=command("gcloud", "version"),
    )
    try:
        return run_benchmark(config, args.run)
    except FileExistsError:
        parser.error("Run folder already exists; choose a new folder")


if __name__ == "__main__":
    raise SystemExit(main())
