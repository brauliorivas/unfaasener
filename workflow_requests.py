"""Send ImageProcessing requests and associate their IDs with an experiment run."""

import argparse
import json
import re
import subprocess
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen


def _now():
    return datetime.now(UTC).isoformat()


def _save(path, record):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def _gcloud(*args, timeout=30):
    return subprocess.run(
        ["gcloud", *args], check=True, capture_output=True, text=True, timeout=timeout
    ).stdout.strip()


def create_run(
    directory,
    *,
    project="serverless-research-espol",
    region="northamerica-northeast1",
    function="ImageProcessing_GetInput",
):
    """Create a new experiment folder. Refuse to overwrite an existing directory."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=False)
    (directory / "requests").mkdir()
    _save(
        directory / "run.json",
        {
            "run_id": uuid.uuid4().hex,
            "created_at": _now(),
            "project": project,
            "region": region,
            "function": function,
            "url": f"https://{region}-{project}.cloudfunctions.net/{function}",
        },
    )
    return directory


def send_request(run_directory, payload, *, identity_token=None, timeout=60):
    """POST once, save the response ID, and return the request record.

    Does not wait for workflow completion or log lookup, and never retries a POST.
    A replay caller can supply a fresh identity_token to avoid running gcloud for
    every send. Independent calls use separate files, so they can run concurrently.
    """
    if timeout <= 0:
        raise ValueError("timeout must be positive")
    directory = Path(run_directory)
    settings = json.loads((directory / "run.json").read_text())
    body = json.dumps(payload).encode("utf-8")
    token = identity_token or _gcloud("auth", "print-identity-token")
    request = Request(
        settings["url"],
        data=body,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    record = {
        "run_id": settings["run_id"],
        "submission_id": uuid.uuid4().hex,
        "payload": json.loads(body),
        "submitted_at": _now(),
        "execution_id": None,
        "reqID": None,
        "status": "submitting",
    }
    path = directory / "requests" / f"{record['submission_id']}.json"
    _save(path, record)
    try:
        with urlopen(request, timeout=timeout) as response:
            record["http_status"] = response.status
            record["execution_id"] = response.read().decode("utf-8").strip()
        record["status"] = "submitted"
    except HTTPError as error:
        record.update(
            status="http_error",
            http_status=error.code,
            error=error.read().decode("utf-8", errors="replace"),
        )
        raise
    except Exception as error:
        # A timeout/disconnect can happen after GCP accepted the request.
        record.update(status="submission_unknown", error=str(error))
        raise
    finally:
        record["response_at"] = _now()
        _save(path, record)
    return record


def resolve_request_id(run_directory, submission_id, *, timeout=90, poll_interval=2):
    """Find the workflow reqID in GetInput logs and update the saved record.

    This is separate from sending so delayed log ingestion cannot delay replay
    dispatch. A lookup timeout retains the submission with reqID=None; calling
    this function again only looks up logs, it never sends another request.
    """
    if timeout <= 0 or poll_interval <= 0:
        raise ValueError("timeout and poll_interval must be positive")
    if not re.fullmatch(r"[0-9a-f]{32}", submission_id):
        raise ValueError("Invalid submission_id")
    directory = Path(run_directory)
    settings = json.loads((directory / "run.json").read_text())
    path = directory / "requests" / f"{submission_id}.json"
    record = json.loads(path.read_text())
    if record["reqID"]:
        return record
    if record["status"] != "submitted" or not record["execution_id"]:
        raise ValueError(
            "This submission has no successful HTTP response ID to look up"
        )
    query = " AND ".join(
        [
            'resource.type="cloud_function"',
            f"resource.labels.function_name={json.dumps(settings['function'])}",
            f"resource.labels.region={json.dumps(settings['region'])}",
            f"labels.execution_id={json.dumps(record['execution_id'])}",
        ]
    )
    pattern = re.compile(
        re.escape(f"Handler entry: function={settings['function']} reqID=")
        + r"([0-9a-f]{32})\b"
    )
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            output = _gcloud(
                "logging",
                "read",
                query,
                f"--project={settings['project']}",
                "--limit=100",
                "--format=json",
                timeout=max(0.01, min(30, deadline - time.monotonic())),
            )
        except subprocess.TimeoutExpired:
            continue
        entries = json.loads(output)
        ids = {
            match.group(1)
            for entry in entries
            for match in pattern.finditer(entry.get("textPayload", ""))
        }
        if len(ids) > 1:
            raise ValueError("Multiple workflow IDs found for one execution ID")
        if ids:
            record["reqID"] = ids.pop()
            record["id_lookup"] = "resolved"
            _save(path, record)
            return record
        time.sleep(min(poll_interval, max(0, deadline - time.monotonic())))
    record["id_lookup"] = "timed_out"
    _save(path, record)
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", required=True, type=Path, help="Experiment folder")
    parser.add_argument(
        "--image", default="test.png", help="Existing input bucket object"
    )
    parser.add_argument(
        "--resolve",
        metavar="SUBMISSION_ID",
        help="Look up a previous submission without sending again",
    )
    args = parser.parse_args()
    try:
        if args.resolve:
            submission_id = args.resolve
        else:
            if not args.run.exists():
                create_run(args.run)
            record = send_request(args.run, {"message": args.image})
            submission_id = record["submission_id"]
            print(f"Submitted: {submission_id}", flush=True)
        record = resolve_request_id(args.run, submission_id)
        print(json.dumps(record, indent=2))
        return 0 if record["reqID"] else 2
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        parser.exit(1, f"{error}\nCheck {args.run}/requests before sending again.\n")


if __name__ == "__main__":
    raise SystemExit(main())
