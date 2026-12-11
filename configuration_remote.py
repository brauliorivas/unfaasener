"""Remote helper sent over SSH by configuration.py."""

import configparser
import os
import sys
from pathlib import Path

WORKFLOW = "ImageProcessingWorkflow"
RANKER_CONFIG = Path("scheduler/rankerConfig.ini")


def configure(action, route):
    from google.cloud import datastore

    config = configparser.ConfigParser()
    config.read(RANKER_CONFIG)
    settings = config["settings"]
    settings.update(mufactor="1", workflow=WORKFLOW)
    if action == "defaults":
        settings.update(mode="latency", adaptiveconcurrency="1")
        route = "000000"
    else:
        settings["adaptiveconcurrency"] = "0"

    project_config = configparser.ConfigParser()
    project_config.read("project-config.ini")
    project = project_config["settings"]["projectid"]
    os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = "scheduler/key/schedulerKey.json"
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


if __name__ == "__main__":
    action, route = sys.argv[1:]
    if action not in {"route", "defaults"}:
        raise SystemExit("Invalid configuration command.")
    configure(action, route)
