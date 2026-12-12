import argparse
import configparser
import os
import re
import sys
from pathlib import Path

WORKFLOW = "ImageProcessingWorkflow"
ROOT = Path(__file__).resolve().parent
RANKER_CONFIG = ROOT / "scheduler/rankerConfig.ini"


def configure(route):
    from google.cloud import datastore

    config = configparser.ConfigParser()
    config.read(RANKER_CONFIG)
    settings = config["settings"]
    settings.update(mufactor="1", workflow=WORKFLOW)
    if route is None:
        settings.update(mode="latency", adaptiveconcurrency="1")
        route = "000000"
    else:
        settings["adaptiveconcurrency"] = "0"

    project_config = configparser.ConfigParser()
    project_config.read(ROOT / "project-config.ini")
    project = project_config["settings"]["projectid"]
    os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = str(
        ROOT / "scheduler/key/schedulerKey.json"
    )
    client = datastore.Client(project=project)
    entity = client.get(client.key("routingDecision", WORKFLOW))
    if entity is None:
        raise SystemExit(f"{WORKFLOW} routing entity does not exist.")

    routing = str([[int(worker == "A")] for worker in route])
    for percentile in (25, 50, 75, 95):
        entity[f"routing_{percentile}"] = routing
    entity["active"] = "50"
    client.put(entity)
    with RANKER_CONFIG.open("w") as stream:
        config.write(stream)
    print(f"Applied ImageProcessing route {route} with adaptive concurrency {settings['adaptiveconcurrency']}.")


def main():
    parser = argparse.ArgumentParser(
        description="Set a fixed ImageProcessing route or apply the default settings."
    )
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--route", metavar="0AAAAA", help="0 = GCP, A = offload host")
    action.add_argument("--defaults", action="store_true", help="Apply the default settings and route 000000")
    if len(sys.argv) == 1:
        parser.print_help()
        return 0
    args = parser.parse_args()
    if args.route is not None and not re.fullmatch(r"0[0A]{5}", args.route):
        parser.error("Expected six characters: GetInput=0, then five workers using 0 or A.")

    try:
        configure(args.route)
    except OSError as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
