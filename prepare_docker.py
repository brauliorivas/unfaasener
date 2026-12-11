"""Prepare and verify ImageProcessing Docker states on the offload host."""

import argparse
import json
import subprocess
from pathlib import Path

WORKER_IMAGES = [
    f"name:ImageProcessing_{worker}"
    for worker in ("Flip", "Rotate", "Filter", "Greyscale", "Resize")
]
BASE_IMAGE = "python:3.12-slim"
WORKER_MEMORY = "256m"  # Matches the documented ImageProcessing deployment.
CONTAINER_STATES = {
    "running": "running",
    "stopped": "exited",
    "image_only": None,
    "missing_image": None,
}


def docker(*args):
    result = subprocess.run(
        ["docker", *args], check=True, capture_output=True, text=True
    )
    return result.stdout.strip()


def image_ids():
    output = docker(
        "image", "ls", "--no-trunc", "--format", "{{.Repository}}:{{.Tag}} {{.ID}}"
    )
    return dict(line.split() for line in output.splitlines())


def worker_containers(images):
    groups = {image: [] for image in WORKER_IMAGES}
    ids = docker("container", "ls", "--all", "--quiet", "--no-trunc").splitlines()
    if not ids:
        return groups

    references = {images[image]: image for image in WORKER_IMAGES if image in images}
    for container in json.loads(docker("container", "inspect", *ids)):
        image = container["Config"]["Image"]
        if image not in groups:
            image = references.get(container["Image"])
        if image in groups:
            groups[image].append(
                {
                    "id": container["Id"],
                    "image_id": container["Image"],
                    "state": container["State"]["Status"],
                }
            )
    return groups


def require_idle(container):
    if container["state"] == "running":
        processes = docker("container", "top", container["id"], "-eo", "pid")
        if len(processes.splitlines()) != 2:
            raise ValueError(f"Worker container {container['id']} is not idle.")


def stop_worker_containers(containers):
    for container in containers:
        require_idle(container)
    running = [
        container["id"] for container in containers if container["state"] == "running"
    ]
    if running:
        docker("container", "stop", *running)


def verify_docker_state(state, *, before_stop=False):
    expected_status = CONTAINER_STATES[state]
    allowed_statuses = (
        {expected_status, "running"} if before_stop else {expected_status}
    )
    images = image_ids()
    groups = worker_containers(images)
    for image, containers in groups.items():
        if (image in images) != (state != "missing_image"):
            raise ValueError(f"Unexpected image presence for {image} in state {state}.")

        if image in images:
            # Match the agent's lookup, including any unexpected descendant images.
            candidates = docker(
                "container",
                "ls",
                "--all",
                "--quiet",
                "--no-trunc",
                "--filter",
                f"ancestor={image}",
            ).splitlines()
            if set(candidates) != {container["id"] for container in containers}:
                raise ValueError(f"Unexpected container candidates for {image}.")

        if expected_status is None and containers:
            raise ValueError(f"Expected no containers for {image} in state {state}.")
        if expected_status is not None:
            if len(containers) != 1 or containers[0]["state"] not in allowed_statuses:
                states = " or ".join(sorted(allowed_statuses))
                raise ValueError(f"Expected one {states} container for {image}.")
            if containers[0]["image_id"] != images[image]:
                raise ValueError(f"Container for {image} uses a different image ID.")
            require_idle(containers[0])

    if state == "missing_image" and BASE_IMAGE not in images:
        raise ValueError(f"Expected the base image {BASE_IMAGE} to be present.")
    return {
        "state": state,
        "base_image_id": images.get(BASE_IMAGE),
        "workers": {
            image: {"image_id": images.get(image), "containers": containers}
            for image, containers in groups.items()
        },
    }


def prepare_docker(state, *, images_archive=None, prune_build_cache=False):
    if state not in CONTAINER_STATES:
        raise ValueError(f"Unknown Docker state: {state}.")
    images = image_ids()
    base_id = images.get(BASE_IMAGE)
    if state == "missing_image":
        if not prune_build_cache:
            raise ValueError(
                "Missing-image preparation requires --prune-build-cache on a dedicated VM."
            )
        if base_id is None:
            raise ValueError(
                f"Preload the base image {BASE_IMAGE} before preparing the missing-image state."
            )
    else:
        if images_archive and any(image not in images for image in WORKER_IMAGES):
            docker("image", "load", "--input", images_archive)
            images = image_ids()
        missing = [image for image in WORKER_IMAGES if image not in images]
        if missing:
            raise ValueError(
                f"Load these worker images or supply --images-archive: {', '.join(missing)}."
            )

    containers = [
        container for group in worker_containers(images).values() for container in group
    ]
    if containers:
        stop_worker_containers(containers)
        docker("container", "rm", *(container["id"] for container in containers))

    if state == "missing_image":
        present = [image for image in WORKER_IMAGES if image in images]
        if present:
            docker("image", "rm", *present)
        docker("builder", "prune", "--all", "--force")
    elif state in {"running", "stopped"}:
        for image in WORKER_IMAGES:
            docker(
                "run",
                "--detach",
                "--user",
                "bin",
                "--memory",
                WORKER_MEMORY,
                "--cpu-period",
                "100000",
                "--cpu-quota",
                "100000",
                image,
                "tail",
                "-f",
                "/etc/hosts",
            )

    snapshot = verify_docker_state("running" if state == "stopped" else state)
    if state == "missing_image" and snapshot["base_image_id"] != base_id:
        raise ValueError(
            f"The base image ID changed during preparation for {BASE_IMAGE}."
        )
    return snapshot


def finalize_docker_state(state):
    if state == "stopped":
        snapshot = verify_docker_state(state, before_stop=True)
        stop_worker_containers(
            [worker["containers"][0] for worker in snapshot["workers"].values()]
        )
    return verify_docker_state(state)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    prepare = actions.add_parser(
        "prepare", help="Create the Docker state before any warm-up"
    )
    prepare.add_argument("state", choices=CONTAINER_STATES)
    prepare.add_argument(
        "--images-archive",
        type=Path,
        help="Load saved worker images when a tag is missing",
    )
    prepare.add_argument(
        "--prune-build-cache",
        action="store_true",
        help="Allow missing-image preparation to clear all unused build cache on a dedicated VM",
    )
    finalize = actions.add_parser(
        "finalize", help="Stop containers for the stopped trial and verify the state"
    )
    finalize.add_argument("state", choices=CONTAINER_STATES)
    args = parser.parse_args()
    try:
        if args.action == "prepare":
            snapshot = prepare_docker(
                args.state,
                images_archive=args.images_archive,
                prune_build_cache=args.prune_build_cache,
            )
        else:
            snapshot = finalize_docker_state(args.state)
    except subprocess.CalledProcessError as error:
        parser.exit(1, f"Docker command failed: {error.stderr.strip() or error}\n")
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps(snapshot, indent=2))


if __name__ == "__main__":
    main()
