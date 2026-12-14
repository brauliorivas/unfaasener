import argparse
import configparser
import datetime
import json
import os
from pathlib import Path
from string import ascii_uppercase


class resetDecision:
    def __init__(self, workflow, vmNum, route=None):
        from google.cloud import datastore

        self.jsonPath = (
            str(Path(os.path.dirname(os.path.abspath(__file__))).resolve().parents[0])
            + "/log-parser/get-workflow-logs/data/"
            + workflow
            + ".json"
        )
        with open(self.jsonPath, "r") as json_file:
            self.workflow_json = json.load(json_file)
        self.functionNum = len(self.workflow_json["workflowFunctions"])
        self.workflow = workflow
        self.vmNum = int(vmNum)
        if self.vmNum < 0:
            raise ValueError("Host count must be nonnegative.")
        if route is not None:
            vm_letters = ascii_uppercase[:self.vmNum]
            if (
                len(route) != self.functionNum
                or not route.startswith("0")
                or set(route) - set("0" + vm_letters)
            ):
                raise ValueError(
                    f"Expected a {self.functionNum}-character route starting with 0. "
                    f"Use 0 for GCP and the configured host letters ({vm_letters or 'none'})."
                )
        os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = (
            str(Path(os.path.dirname(os.path.abspath(__file__))))
            + "/key/schedulerKey.json"
        )
        configPath = (
            str(Path(os.path.dirname(os.path.abspath(__file__))).resolve().parents[0])
            + "/project-config.ini"
        )
        globalConfig = configparser.ConfigParser()
        globalConfig.read(configPath)
        self.projectConfig = globalConfig["settings"]
        project = str(self.projectConfig["projectid"])
        self.datastore_client = datastore.Client(project=project)
        kind = "routingDecision"
        name = self.workflow
        routing_key = self.datastore_client.key(kind, name)
        self.routing = self.datastore_client.get(key=routing_key)
        if self.routing is None:
            raise ValueError(f"Routing entity for {workflow} does not exist.")
        self.resetRouting(route)
        self.resetSavedTimestamps()
        self.resetResources()
        self.resetConcurrency(adaptive=route is None)

    def resetResources(self):
        lines = [0, 0]
        with open(
            str(Path(os.path.dirname(os.path.abspath(__file__)))) + "/resources.txt",
            "w",
        ) as f:
            for line in lines:
                f.write(str(line))
                f.write("\n")

    def resetSavedTimestamps(self):
        now = datetime.datetime.now(datetime.timezone.utc).strftime(
            "%Y-%m-%d %H:%M:%S.%f"
        )
        folder = Path(self.jsonPath).with_suffix("")
        folder.mkdir(parents=True, exist_ok=True)
        newData = {}
        for func in self.workflow_json["workflowFunctions"]:
            newData[func] = now
        with (folder / "data.json").open("w") as outfile:
            json.dump(newData, outfile)

    def resetConcurrency(self, *, adaptive):
        path = Path(__file__).resolve().with_name("rankerConfig.ini")
        config = configparser.ConfigParser()
        config.read(path)
        config["settings"].update(mufactor="1", adaptiveconcurrency=str(int(adaptive)))
        with path.open("w") as stream:
            config.write(stream)

    def resetRouting(self, route=None):
        if route is None:
            route = "0" * self.functionNum
        decision = [
            [int(ord(stage) == ord("A") + vm) for vm in range(self.vmNum)]
            for stage in route
        ]
        for percentile in (25, 50, 75, 95):
            self.routing[f"routing_{percentile}"] = str(decision)
        self.routing["active"] = "50"
        self.datastore_client.put(self.routing)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Reset workflow routing and the VM's log cursor and resources."
    )
    parser.add_argument("workflow", help="Workflow name")
    parser.add_argument("host_count", type=int, help="Number of offload hosts")
    parser.add_argument(
        "--route", metavar="0AAAAA", help="Fixed route using 0 for GCP and A, B, etc. for VMs"
    )
    args = parser.parse_args()
    try:
        resetDecision(args.workflow, args.host_count, args.route)
    except ValueError as error:
        parser.error(str(error))
