"""Download the GetInput and GCP worker timing logs for one experiment."""

import argparse
import json
import re
import subprocess
from pathlib import Path

GET_INPUT = "ImageProcessing_GetInput"
CLOUD_FUNCTION = 'resource.type="cloud_function"'
REQUEST_ID = r"[0-9a-f]{32}"
# Keep worker filters below Cloud Logging's 20,000-character limit.
REQUESTS_PER_QUERY = 500


def read_logs(query, project, freshness):
    result = subprocess.run(
        [
            "gcloud", "logging", "read", query,
            f"--project={project}", f"--freshness={freshness}", "--format=json",
        ],
        check=True,
        stdout=subprocess.PIPE,
        text=True,
    )
    return json.loads(result.stdout.strip() or "[]")


def download(experiment_id, project, freshness, output_dir):
    experiment_pattern = experiment_id.replace(".", "[.]")
    getinput_pattern = (
        rf"^Handler entry: function={GET_INPUT} reqID={REQUEST_ID} "
        rf".* experiment_id={experiment_pattern}([[:space:]]|$)"
    )
    getinput = read_logs(
        f'{CLOUD_FUNCTION} AND resource.labels.function_name="{GET_INPUT}" '
        f'AND textPayload=~"{getinput_pattern}"',
        project,
        freshness,
    )
    request_ids = sorted({
        request_id
        for entry in getinput
        for request_id in re.findall(
            rf"^Handler entry: function={GET_INPUT} reqID=({REQUEST_ID}) ",
            entry["textPayload"],
        )
    })

    workers = []
    for start in range(0, len(request_ids), REQUESTS_PER_QUERY):
        batch = "|".join(request_ids[start:start + REQUESTS_PER_QUERY])
        worker_pattern = rf"^Handler entry: function=ImageProcessing_[A-Za-z]+ reqID=({batch}) "
        workers.extend(read_logs(
            f'{CLOUD_FUNCTION} AND resource.labels.function_name!="{GET_INPUT}" '
            f'AND textPayload=~"{worker_pattern}"',
            project,
            freshness,
        ))

    output_dir.mkdir(parents=True, exist_ok=True)
    for filename, entries in (("getinput.json", getinput), ("workers.json", workers)):
        path = output_dir / filename
        path.write_text(json.dumps(entries, indent=2) + "\n", encoding="utf-8")
        print(f"{path}: {len(entries)} log entries")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("experiment_id", help="Experiment ID from sequential.py or trace replay")
    parser.add_argument("--project", default="serverless-research-espol")
    parser.add_argument("--freshness", default="1d", help="Cloud Logging lookback (default: 1d)")
    parser.add_argument("--output-dir", type=Path, default=Path("."),
                        help="Directory for both JSON files (default: current directory)")
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}", args.experiment_id):
        parser.error("Expected the experiment ID logged by GetInput.")

    try:
        download(args.experiment_id, args.project, args.freshness, args.output_dir)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"{exc}\n")
    except subprocess.CalledProcessError as exc:
        parser.exit(1, f"Cloud Logging read failed with exit code {exc.returncode}.\n")


if __name__ == "__main__":
    main()
