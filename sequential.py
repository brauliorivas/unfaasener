"""Send ImageProcessing workflows one at a time and wait for their final images."""

import argparse
import json
import math
import re
import subprocess
import time
import uuid
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

PROJECT = "serverless-research-espol"
FUNCTION = "ImageProcessing_GetInput"
URL = f"https://northamerica-northeast1-{PROJECT}.cloudfunctions.net/{FUNCTION}"
BUCKET = f"{PROJECT}-imageprocessingworkflowstorage"


def gcloud(*args):
    return subprocess.run(
        ["gcloud", *args], check=True, capture_output=True, text=True, timeout=60
    ).stdout.strip()


def send_request(image, experiment_id):
    token = gcloud("auth", "print-identity-token")
    request = Request(
        URL,
        json.dumps({"message": image}).encode(),
        {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "X-Experiment-ID": experiment_id,
        },
    )
    with urlopen(request, timeout=60) as response:
        return response.read().decode().strip()


def find_request(execution_id):
    query = (
        'resource.type="cloud_function" AND '
        f'resource.labels.function_name="{FUNCTION}" AND '
        f"labels.execution_id={json.dumps(execution_id)}"
    )
    entries = json.loads(
        gcloud("logging", "read", query, f"--project={PROJECT}", "--limit=100", "--format=json")
    )
    ids = {
        req_id
        for entry in entries
        for req_id in re.findall(
            rf"Handler entry: function={FUNCTION} reqID=([0-9a-f]{{32}})\b",
            entry.get("textPayload", ""),
        )
    }
    if len(ids) > 1:
        raise RuntimeError("Ambiguous workflow request ID in GetInput logs")
    return next(iter(ids), None)


def check_completion(req_id):
    """Check for a final image for one workflow."""
    token = gcloud("auth", "print-access-token")
    page = ""
    while True:
        query = urlencode(
            {"prefix": "resized-", "pageToken": page, "fields": "items(name),nextPageToken"}
        )
        url = f"https://storage.googleapis.com/storage/v1/b/{BUCKET}/o?{query}"
        request = Request(url, headers={"Authorization": f"Bearer {token}"})
        with urlopen(request, timeout=30) as response:
            listing = json.load(response)
        if any(req_id in item["name"] for item in listing.get("items", [])):
            return True
        page = listing.get("nextPageToken")
        if not page:
            return False


def wait_for_completion(execution_id, deadline, poll_interval):
    req_id = None
    while time.monotonic() < deadline:
        if req_id is None:
            req_id = find_request(execution_id)
        if req_id:
            try:
                if check_completion(req_id):
                    return "completed", req_id
            except (TimeoutError, URLError) as exc:
                if isinstance(exc, URLError) and not isinstance(exc.reason, TimeoutError):
                    raise
        time.sleep(min(poll_interval, max(0, deadline - time.monotonic())))

    if req_id:
        return "completion deadline reached", req_id
    return "request ID unresolved", execution_id


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--requests", type=int, default=100)
    parser.add_argument("--image", default="test.png")
    parser.add_argument("--experiment-id", default=f"sequential-{uuid.uuid4().hex}")
    parser.add_argument("--timeout", type=float, default=1200, help="Seconds per workflow")
    parser.add_argument("--poll-interval", type=float, default=60, help="Seconds between checks")
    args = parser.parse_args()

    if args.requests < 1 or any(
        not math.isfinite(value) or value <= 0 for value in (args.timeout, args.poll_interval)
    ):
        parser.error("Request count, timeout and poll interval must be finite and positive.")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}", args.experiment_id):
        parser.error(
            "Use an experiment ID of up to 128 letters, digits, dots, underscores or hyphens, "
            "starting with a letter or digit."
        )

    print(f"Experiment ID: {args.experiment_id}", flush=True)
    for index in range(1, args.requests + 1):
        print(f"{index}/{args.requests} sending", flush=True)
        try:
            deadline = time.monotonic() + args.timeout
            execution_id = send_request(args.image, args.experiment_id)
            status, identifier = wait_for_completion(execution_id, deadline, args.poll_interval)
            print(f"{index}/{args.requests} {status}: {identifier}", flush=True)
        except (OSError, subprocess.SubprocessError, ValueError, RuntimeError) as exc:
            print(f"{index}/{args.requests} failed: {exc}", flush=True)


if __name__ == "__main__":
    main()
