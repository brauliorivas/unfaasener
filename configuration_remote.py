"""Remote helper sent over SSH by configuration.py."""

import configparser
import json
import os
import sys
from pathlib import Path

WORKFLOW = "ImageProcessingWorkflow"
BACKUP = Path.home() / ".unfaasener-benchmark-backup.json"
RANKER_CONFIG = Path("scheduler/rankerConfig.ini")


def configure(action, route):
    from google.cloud import datastore

    config = configparser.ConfigParser()
    config.read(RANKER_CONFIG)
    project_config = configparser.ConfigParser()
    project_config.read("project-config.ini")
    project = project_config["settings"]["projectid"]
    os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = "scheduler/key/schedulerKey.json"
    client = datastore.Client(project=project)
    entity = client.get(client.key("routingDecision", WORKFLOW))
    if entity is None:
        raise SystemExit(f"{WORKFLOW} routing entity does not exist.")

    saved = json.loads(BACKUP.read_text()) if BACKUP.exists() else None
    if action == "reset" and saved is None:
        raise SystemExit("No saved settings to restore; nothing changed.")
    if saved is not None:
        # Older backups from the manual setup may omit the project.
        if saved.get("project", project) != project:
            raise SystemExit("Backup belongs to a different project; nothing changed.")
        if not isinstance(saved.get("config"), str) or not isinstance(saved.get("routing"), dict):
            raise SystemExit("Backup is missing valid scheduler or routing settings.")
    if action == "reset":
        entity.clear()
        entity.update(saved["routing"])
        client.put(entity)
        RANKER_CONFIG.write_text(saved["config"])
        BACKUP.unlink()
        print("Restored saved routing and scheduler settings.")
        return

    if saved is None:
        with BACKUP.open("x") as stream:
            json.dump(
                {"project": project, "config": RANKER_CONFIG.read_text(), "routing": dict(entity)},
                stream,
            )
    config["settings"].update(adaptiveconcurrency="0", mufactor="1", workflow=WORKFLOW)
    routing = str([[int(worker == "A")] for worker in route])
    for percentile in (25, 50, 75, 95):
        entity[f"routing_{percentile}"] = routing
    entity["active"] = "50"
    client.put(entity)
    with RANKER_CONFIG.open("w") as stream:
        config.write(stream)
    print(f"Fixed route: {route}. Original settings kept in {BACKUP}.")


if __name__ == "__main__":
    action, route = sys.argv[1:]
    if action not in {"route", "reset"}:
        raise SystemExit("Invalid configuration command.")
    configure(action, route)
