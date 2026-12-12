import argparse
import configparser
import copy
import csv
import datetime
import json
import logging
import math
import os
import shlex
import subprocess
import uuid
from datetime import timedelta
from pathlib import Path
from threading import Lock, Thread
from time import perf_counter_ns, sleep
from zipfile import ZipFile

import docker
import numpy as np
import pandas as pd
import psutil
import wget
from google.cloud import datastore, functions_v1, pubsub_v1
from google.cloud.pubsub_v1.subscriber import exceptions as sub_exceptions

parser = argparse.ArgumentParser(description="Run the UnFaaSener execution agent.")
parser.add_argument("subscription_id", help="Pub/Sub subscription to listen on")
parser.add_argument("host_id", help="Host identifier recorded with executions")
parser.add_argument(
    "--no-idle-cleanup",
    dest="idle_cleanup",
    action="store_false",
    help="Keep worker containers running past the 10-minute idle timeout.",
)
agent_args = parser.parse_args()


def setup_logger(name, logFile, level=logging.INFO):
    handler = logging.FileHandler(logFile)
    logger = logging.getLogger(name)
    logger.setLevel(level)
    logger.addHandler(handler)
    return logger


logger = setup_logger(
    "adaptiveConcurrency_logger",
    (
        str(Path(os.path.dirname(os.path.abspath(__file__))))
        + "/logs/adaptiveConcurrency.log"
    ),
)
execLogger = setup_logger(
    "execution_logger",
    (str(Path(os.path.dirname(os.path.abspath(__file__)))) + "/logs/executionLogs.log"),
)


path = (
    str(Path(os.path.dirname(os.path.abspath(__file__))).resolve().parents[1])
    + "/scheduler/rankerConfig.ini"
)
config = configparser.ConfigParser()
config.read(path)
rankerConfig = config["settings"]
muFactor = rankerConfig["muFactor"]
configPath = (
    str(Path(os.path.dirname(os.path.abspath(__file__))).resolve().parents[1])
    + "/project-config.ini"
)
globalConfig = configparser.ConfigParser()
globalConfig.read(configPath)
projectConfig = globalConfig["settings"]
project_id = str(projectConfig["projectid"])
# timeout = 22.0
os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = (
    str(Path(os.path.dirname(os.path.abspath(__file__)))) + "/vmExeModule.json"
)


subscriber = pubsub_v1.SubscriberClient()
subscription_path = subscriber.subscription_path(project_id, agent_args.subscription_id)
datastore_client = datastore.Client()
publisher = pubsub_v1.PublisherClient()
client = docker.from_env()
# reqQueue = []
executionDurations = {}
cacheDurations = {}
memoryLimits = {}
lastexecutiontimestamps = {}
client_api = docker.APIClient(base_url="unix://var/run/docker.sock")
info = client_api.df()

# concurrency configs and locking variables
CONCURRENCY_LIMIT = int((os.cpu_count()) / float(muFactor))
msgQueue = []  # queue of msgIDs used to enforce execution order
activeThreads = []
activeThreadCheckLock = Lock()
contExecRunLock = Lock()
startupMeasurementsLock = Lock()
activeContainerSearchList = {}  # function -> list of container
contsPerFunct = {}

# adaptive_concurrency_variables and configs
deltaLat = {}
allDurationsAvg = {}
adaptiveConcurrency = int(rankerConfig["adaptiveConcurrency"])


# Datastore Backup Counter
DSCounter = 0


def getUtilFile():
    global logger
    util_window_param = 10
    path = (
        str(Path(os.path.dirname(os.path.abspath(__file__))).resolve().parents[0])
        + "/monitoring-agent/utilFile.txt"
    )
    if os.path.exists(path):
        with open(path) as util_file:
            util_array = util_file.readlines()
        util_array = np.array(util_array)
        util_array = util_array.astype(float)
        logger.info(str(datetime.datetime.now()))
        logger.info(
            f"last n utils: = {util_array[-util_window_param:]}, with mean of = {np.mean(util_array[-util_window_param:])}"
        )
        return np.mean(util_array[-util_window_param:])
    else:
        return None


def adjustMU():
    global logger
    global muFactor
    global CONCURRENCY_LIMIT
    global config
    global rankerConfig
    avgUtil = getUtilFile()
    if avgUtil == None:
        return
    global deltaLat
    funcitonParam = 0.03
    sumDeltaLat = sum(deltaLat.values())
    newMU = avgUtil + (funcitonParam * (math.exp(sumDeltaLat) - 1))
    newMU = min(1, newMU)
    quantizationList = [0.33, 0.66, 1]
    quantized_mu = float(min(quantizationList, key=lambda x: abs(x - newMU)))
    logger.info(
        f"Delta Latency = {sumDeltaLat}, Average Util = {avgUtil},  New mu factor = {newMU}, quantized mu: {quantized_mu}"
    )
    logger.info(str(datetime.datetime.now()))
    changedFlag = 0
    if float(muFactor) != quantized_mu:
        changedFlag = 1
        logger.info(
            f"Changing mu factor from {float(muFactor)}, to = {quantized_mu}"
        )
        rankerConfig["muFactor"] = str(quantized_mu)
        muFactor = quantized_mu
        CONCURRENCY_LIMIT = int((os.cpu_count()) / float(quantized_mu))
        with open(path, "w") as configfile:
            config.write(configfile)
        schedulerPath = (
            str(Path(os.path.dirname(os.path.abspath(__file__))).resolve().parents[1])
            + "/scheduler/"
        )
        command = "cd " + schedulerPath + "; python3 rpsCIScheduler.py forced &"
        os.system(command)
        logger.info(str(datetime.datetime.now()))
        logger.info(f"Changed mu factor to = {quantized_mu}")
    logger.info(
        f"mu: {newMU}, quantized_mu: {quantized_mu}, changed: {changedFlag}, timestamp: {datetime.datetime.now()}, average_util: {avgUtil}, parameter: {funcitonParam}, delta_latency: {sumDeltaLat}"
    )


def flushExecutionDurations():
    datastorePushThreshold = 1000
    global executionDurations
    global adaptiveConcurrency
    global DSCounter
    dataDict = {
        "reqID": [],
        "function": [],
        "duration": [],
        "start": [],
        "finish": [],
        "host": [],
        "mergingPoint": [],
    }
    if adaptiveConcurrency == 1:
        adjustMU()
    cachePath = (
        str(Path(os.path.dirname(os.path.abspath(__file__)))) + "/data/cachedVMData.csv"
    )
    try:
        tempexecutionDurations = copy.deepcopy(executionDurations)
    except RuntimeError:
        print("Dictionary changed size during iteration!")
        return
    for key in tempexecutionDurations.keys():
        if len(tempexecutionDurations[key]) == 7:
            DSCounter += 1
            dataDict["reqID"].append(tempexecutionDurations[key]["reqID"])
            removedPart = str(key).replace(
                str(tempexecutionDurations[key]["mergingPoint"]), ""
            )
            dataDict["function"].append(
                str(removedPart).replace(str(tempexecutionDurations[key]["reqID"]), "")
            )
            dataDict["duration"].append(tempexecutionDurations[key]["duration"])
            dataDict["start"].append(tempexecutionDurations[key]["start"])
            dataDict["finish"].append(tempexecutionDurations[key]["finish"])
            dataDict["host"].append(tempexecutionDurations[key]["host"])
            if ":fanout:" in tempexecutionDurations[key]["mergingPoint"]:
                tempexecutionDurations[key]["mergingPoint"] = ""
            dataDict["mergingPoint"].append(tempexecutionDurations[key]["mergingPoint"])
            executionDurations.pop(key)
    newDataDF = pd.DataFrame.from_dict(dataDict)
    newDataDF.to_csv(
        cachePath, mode="a", header=not os.path.exists(cachePath), index=False
    )

    if DSCounter >= datastorePushThreshold:
        prevCounter = DSCounter
        DSCounter = 0
        storinginDSThread = Thread(target=Datastore_function, args=(prevCounter,))
        storinginDSThread.start()


def Datastore_function(recordsCounter):
    print(f"Datastore_function invoked with {recordsCounter}")
    global datastore_client
    # for removing the previous stored logs
    query = datastore_client.query(kind="vmLogs")
    results = list(query.fetch())
    for res in results:
        merge_key = datastore_client.key("vmLogs", res.key.id_or_name)
        datastore_client.delete(merge_key)

    kind = "vmLogs"
    cachePath = (
        str(Path(os.path.dirname(os.path.abspath(__file__)))) + "/data/cachedVMData.csv"
    )
    if os.path.isfile(cachePath):
        vmData = pd.read_csv(cachePath)
        lastObservations = vmData.tail(recordsCounter)
        for index, row in lastObservations.iterrows():
            newHash = uuid.uuid4().hex
            task_key = datastore_client.key(kind, str(newHash))
            task = datastore.Entity(key=task_key)
            task["reqID"] = row["reqID"]
            task["function"] = row["function"]
            task["duration"] = row["duration"]
            task["start"] = row["start"]
            task["finish"] = row["finish"]
            task["host"] = row["host"]
            task["mergingPoint"] = row["mergingPoint"]
            datastore_client.put(task)


def threaded_function(lastexectimestamps, idle_cleanup):
    global executionDurations
    global activeThreadCheckLock
    global activeThreads
    while True:
        if idle_cleanup:
            for container_id in list(lastexectimestamps):
                if lastexectimestamps[container_id] + timedelta(seconds=600) < datetime.datetime.now():
                    containers = client.containers.list(all=True, filters={"id": container_id})
                    for container in containers:
                        container.stop(timeout=2)
        # staticexecutionDurations = executionDurations
        if executionDurations != {}:
            # try:
            flushExecutionDurations()
            # except:
            #     print("Error in flushing the vmLogs")

        # cleaning dead threads from the queue
        activeThreadCheckLock.acquire()
        for thread in activeThreads:
            if thread.is_alive() is False:
                activeThreads.remove(thread)
        activeThreadCheckLock.release()

        # sleep
        sleep(2)


def getFunctionParameters(functionname):
    client = functions_v1.CloudFunctionsServiceClient()
    request = functions_v1.GetFunctionRequest(
        name="projects/"
        + project_id
        + "/locations/northamerica-northeast1/functions/"
        + functionname,
    )
    memoryLimits[functionname] = (
        str(client.get_function(request=request).available_memory_mb) + "m"
    )


def containerize(functionname):
    # Create a client
    client = functions_v1.CloudFunctionsServiceClient()

    # Initialize request arguments
    request = functions_v1.GenerateDownloadUrlRequest(
        name="projects/"
        + project_id
        + "/locations/northamerica-northeast1/functions/"
        + functionname,
    )

    # Make the request
    response = client.generate_download_url(request=request)
    downloadlink = str(response).split(" ")[1].split('"')[1]

    # Download the function
    # print("\nDownloading the function")
    wget.download(downloadlink, functionname + ".zip")
    request = functions_v1.GetFunctionRequest(
        name="projects/"
        + project_id
        + "/locations/northamerica-northeast1/functions/"
        + functionname,
    )

    # Make the request
    response = client.get_function(request=request)
    entrypoint = response.entry_point

    # Unzip the function
    with ZipFile(
        str(Path(os.path.dirname(os.path.abspath(__file__))))
        + "/"
        + functionname
        + ".zip",
        "r",
    ) as zipObj:
        zipObj.extractall(functionname)
    with open(
        str(Path(os.path.dirname(os.path.abspath(__file__)))) + "/output2.log", "a"
    ) as output:
        # Copy the Docker file to the unzipped folder
        subprocess.call(
            "cp "
            + str(Path(os.path.dirname(os.path.abspath(__file__))))
            + "/Dockerfile "
            + str(Path(os.path.dirname(os.path.abspath(__file__))))
            + "/"
            + functionname,
            shell=True,
            stdout=output,
            stderr=output,
        )
        subprocess.call(
            "cp "
            + str(Path(os.path.dirname(os.path.abspath(__file__))))
            + "/init.sh "
            + str(Path(os.path.dirname(os.path.abspath(__file__))))
            + "/"
            + functionname,
            shell=True,
            stdout=output,
            stderr=output,
        )
        file_object = open(
            str(Path(os.path.dirname(os.path.abspath(__file__))))
            + "/"
            + functionname
            + "/main.py",
            "a",
        )
        file_object.write("\nimport sys\n")
        file_object.write("def main():\n")
        file_object.write(
            "    " + entrypoint + "(json.loads(sys.argv[1]),sys.argv[2])\n"
        )

        file_object.write("if __name__ == '__main__':\n")
        file_object.write("    main()\n")
        file_object.close()
        subprocess.call(
            "cp "
            + str(Path(os.path.dirname(os.path.abspath(__file__))))
            + "/vmExeModule.json "
            + str(Path(os.path.dirname(os.path.abspath(__file__))))
            + "/"
            + functionname
            + "/ ",
            shell=True,
            stdout=output,
            stderr=output,
        )
        subprocess.call(
            "sed -i 's/json.loads(base64.b64decode//g' "
            + str(Path(os.path.dirname(os.path.abspath(__file__))))
            + "/"
            + functionname
            + "/main.py ",
            shell=True,
            stdout=output,
            stderr=output,
        )
        subprocess.call(
            "sed -i \"s/.decode('utf-8'))//g\" "
            + str(Path(os.path.dirname(os.path.abspath(__file__))))
            + "/"
            + functionname
            + "/main.py ",
            shell=True,
            stdout=output,
            stderr=output,
        )
        # Create the image from the Dockerfile also copy the function's code
        subprocess.call(
            "cd "
            + str(Path(os.path.dirname(os.path.abspath(__file__))))
            + "/"
            + functionname
            + "; docker build . < Dockerfile --tag name:"
            + functionname,
            shell=True,
            stdout=output,
            stderr=output,
        )
        subprocess.call("ls", stdout=output)
        subprocess.run(
            "rm -rf "
            + str(Path(os.path.dirname(os.path.abspath(__file__))))
            + "/"
            + functionname
            + "*",
            shell=True,
        )


def callback(message: pubsub_v1.subscriber.message.Message) -> None:
    received_ns = perf_counter_ns()  # T0: include acknowledgment and admission waiting.
    before = datetime.datetime.now()
    global activeThreads
    global activeThreadCheckLock
    global CONCURRENCY_LIMIT
    receivedDateObj = datetime.datetime.utcnow()
    decodedMessage = (json.loads(message.data.decode("utf-8"))).get("data")
    print(f"received data:{decodedMessage}")
    print(f"Received Date:{receivedDateObj}")
    ack_future = message.ack_with_response()  # block to prevent race condition
    try:
        # Block on result of acknowledge call.
        # When `timeout` is not set, result() will block indefinitely,
        # unless an exception is encountered first.
        ack_future.result(timeout=10)
        print(f"Ack for message {message.message_id} successful.")
    except sub_exceptions.AcknowledgeError as e:
        print(f"Ack for message {message.message_id} failed with error: {e.error_code}")
    ## We want something like '{"data": {"message": "testing"}}'
    jsonfile = {
        "data": json.loads(message.data.decode("utf-8")),
        "attributes": message.attributes,
    }
    publish_time = message.publish_time
    invocation_args = (
        jsonfile,
        before,
        received_ns,
        message.message_id,
        publish_time.isoformat() if publish_time is not None else "unavailable",
    )
    checkedForAvailableThread = False
    while len(activeThreads) >= CONCURRENCY_LIMIT:
        if (((datetime.datetime.now()) - before).total_seconds()) * 1000 > 2000:
            invokedFun = jsonfile["attributes"].get("invokedFunction")
            reqID = jsonfile["attributes"].get("reqID")
            jsonfile["attributes"]["routing"] = (
                jsonfile["attributes"].get("routing")
            ).replace("A", "0")
            jsonfile["attributes"] = dict(jsonfile["attributes"])
            topic_path = publisher.topic_path(project_id, invokedFun)
            publish_future = publisher.publish(
                topic_path,
                data=(json.dumps(jsonfile["data"])).encode("utf-8"),
                **jsonfile["attributes"],
            )
            publish_future.result()
            print(
                "While waiting for threads, Request of function: ",
                invokedFun,
                " with reqID: ",
                reqID,
                " has forwarded to the serverless equivalent!",
            )
            return
        threadsRemoved = False
        checkedForAvailableThread = True
        activeThreadCheckLock.acquire()
        for thread in activeThreads:
            if thread.is_alive() is False:
                activeThreads.remove(thread)
                threadsRemoved = True
                print("garbage collected the dead thread")
                break
        print("active request processing threads: " + str(len(activeThreads)))
        if threadsRemoved:
            thread2 = Thread(target=processReqs, args=invocation_args)
            activeThreads.append(thread2)
            thread2.start()
            activeThreadCheckLock.release()
            break
        activeThreadCheckLock.release()
        sleep(0.02)

    if checkedForAvailableThread is False:
        thread2 = Thread(target=processReqs, args=invocation_args)
        activeThreads.append(thread2)
        thread2.start()


def read_handler_entry(output, function_name, req_id):
    """Read the entry timestamps for this worker and request from Docker output."""
    prefix = f"Handler entry: function={function_name} reqID={req_id} T2_ns="
    matches = [
        line[len(prefix) :]
        for line in output.decode("utf-8", errors="replace").splitlines()
        if line.startswith(prefix)
    ]
    if len(matches) != 1:
        return None, None
    entered_ns, _, extra_fields = matches[0].partition(" ")
    unix_prefix = "handler_entry_unix_ns="
    unix_ns = next(
        (
            field[len(unix_prefix) :]
            for field in extra_fields.split()
            if field.startswith(unix_prefix)
        ),
        "",
    )
    return (
        int(entered_ns) if entered_ns.isascii() and entered_ns.isdecimal() else None,
        int(unix_ns) if unix_ns.isascii() and unix_ns.isdecimal() else None,
    )


def write_startup_measurement(record):
    """Append a timing record after execution; serialize writes from agent threads."""
    path = Path(__file__).resolve().parent / "data" / "startupMeasurements.csv"
    try:
        with startupMeasurementsLock:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", newline="", encoding="utf-8") as output:
                writer = csv.DictWriter(output, fieldnames=list(record))
                if output.tell() == 0:
                    writer.writeheader()
                writer.writerow(record)
    except OSError:
        execLogger.exception(
            "Could not save startup measurement: function=%s reqID=%s attempt=%s",
            record["function"],
            record["reqID"],
            record["attempt"],
        )


def processReqs(jsonfile, before, received_ns, pubsub_message_id, pubsub_publish_time):
    tot_cont_hash = uuid.uuid4().hex
    global adaptiveConcurrency
    global allDurationsAvg
    global deltaLat
    global executionDurations
    global cacheDurations
    global cpulimit
    global msgQueue
    global activeContainerSearchList
    global contExecRunLock
    global contsPerFunct
    global execLogger
    msgID = jsonfile["attributes"].get("identifier")
    reqID = jsonfile["attributes"].get("reqID")
    invokedFun = jsonfile["attributes"].get("invokedFunction")
    print("FUNCTION: ", invokedFun)
    tmpInvokedFun = jsonfile["attributes"].get("invokedFunction")
    # TODO: try/except error handling

    cpuutil = psutil.cpu_percent()
    locked = False
    if cpuutil > 80:
        msgQueue.append(msgID)
        locked = True
    while locked:
        cpuutil = psutil.cpu_percent()
        if (cpuutil < 80) and (msgQueue.index(msgID) < 3):
            msgQueue.remove(msgID)
            break
        elif (((datetime.datetime.now()) - before).total_seconds()) * 1000 > 2000:
            jsonfile["attributes"]["routing"] = (
                jsonfile["attributes"].get("routing")
            ).replace("A", "0")
            jsonfile["attributes"] = dict(jsonfile["attributes"])
            topic_path = publisher.topic_path(project_id, invokedFun)
            publish_future = publisher.publish(
                topic_path,
                data=(json.dumps(jsonfile["data"])).encode("utf-8"),
                **jsonfile["attributes"],
            )
            publish_future.result()
            msgQueue.remove(msgID)
            print(
                "Waiting for CPU, Request of function: ",
                invokedFun,
                " with reqID: ",
                reqID,
                " has forwarded to the serverless equivalent!",
            )
            return
        print("CPU is " + str(cpuutil) + " and queue length is " + str(len(msgQueue)))
        sleep(0.01)

    try:
        subprocess.check_output(
            shlex.split("docker image inspect name:" + invokedFun)
        ).decode("utf-8")
    except subprocess.CalledProcessError:
        containerize(invokedFun)
    # This part allows reuse of existing containers , but impacts the usability of the system at high RequestPerSecond
    # It is disabled to enable the system to create more containers as more requests arrive
    # These containers are then stopped by the thread
    # TO enable it , just remove the line what sets conts = {}
    # conts = {} #THis line can be removed to allow reusing containers
    handler_output = bytearray()  # Keep chunks together until execution finishes.
    execution_complete = 0
    localcontsPerFunct = contsPerFunct.copy()
    if tmpInvokedFun in localcontsPerFunct.keys():
        conts = localcontsPerFunct[tmpInvokedFun]
    else:
        conts = client.containers.list(
            all=True, filters={"ancestor": "name:" + invokedFun}
        )
        contExecRunLock.acquire()
        contsPerFunct[tmpInvokedFun] = conts
        contExecRunLock.release()
    print(
        f"{tot_cont_hash}:before checking::: {(((datetime.datetime.now()) - before).total_seconds())} seconds.{reqID}"
    )
    if len(conts) != 0:
        for cont in conts:
            contExecRunLock.acquire()
            if tmpInvokedFun in activeContainerSearchList:
                if cont not in activeContainerSearchList[tmpInvokedFun]:
                    activeContainerSearchList[tmpInvokedFun].append(cont)
                    contExecRunLock.release()
                else:
                    contExecRunLock.release()
                    continue
            else:
                activeContainerSearchList[tmpInvokedFun] = [cont]
                contExecRunLock.release()
            if cont.attrs["State"]["Running"]:
                if len(cont.top()["Processes"]) > 1:
                    contExecRunLock.acquire()
                    activeContainerSearchList[tmpInvokedFun].remove(cont)
                    contExecRunLock.release()
                    continue
            else:
                cont.start()
            print(
                f"{tot_cont_hash}:before running::: {(((datetime.datetime.now()) - before).total_seconds())} seconds.{reqID}"
            )
            dispatched_ns = perf_counter_ns()  # T1: immediately before Docker exec.
            _, stream = cont.exec_run(
                "python3 /app/main.py '"
                + str(jsonfile).replace("'", '"')
                + "' "
                + reqID,
                detach=False,
                stream=True,
            )
            for data in stream:
                handler_output.extend(data)
                execLogger.info(str(datetime.datetime.now()))
                execLogger.info(str(invokedFun))
                if isinstance(data, str):
                    execLogger.info(str(data.decode()))
                else:
                    execLogger.info(str(data))
            print(
                f"{tot_cont_hash}:After running::: {(((datetime.datetime.now()) - before).total_seconds())} seconds.{reqID}"
            )
            after = datetime.datetime.now()
            lastexecutiontimestamps[invokedFun] = before
            execution_complete = 1
            contExecRunLock.acquire()
            activeContainerSearchList[tmpInvokedFun].remove(cont)
            contExecRunLock.release()
            print(
                f"{tot_cont_hash}:Total exe time::: {(((datetime.datetime.now()) - before).total_seconds())} seconds.{reqID}"
            )
            break

    if execution_complete == 0:
        if invokedFun not in memoryLimits:
            getFunctionParameters(invokedFun)
        container = client.containers.create(
            "name:" + invokedFun,
            mem_limit=str(memoryLimits[invokedFun]),
            cpu_period=100000,
            cpu_quota=100000,
            command="tail -f /etc/hosts",
            detach=False,
            user="bin",
        )
        lastexecutiontimestamps[container.id] = before
        container.start()
        cmd = "python3 /app/main.py '" + str(jsonfile).replace("'", '"') + "' " + reqID
        dispatched_ns = perf_counter_ns()  # T1: immediately before Docker exec.
        _, stream = container.exec_run(cmd, detach=False)
        handler_output = stream

        for data in stream:
            execLogger.info(str(datetime.datetime.now()))
            execLogger.info(str(invokedFun))
            if isinstance(data, str):
                execLogger.info(str(data.decode()))
            else:
                execLogger.info(str(data))

        print(
            f"{tot_cont_hash}:Exe time after creation::: {(((datetime.datetime.now()) - before).total_seconds())} seconds.{reqID}"
        )
        after = datetime.datetime.now()
        contExecRunLock.acquire()
        contsPerFunct[tmpInvokedFun].append(container)
        contExecRunLock.release()

    entered_ns, entered_unix_ns = read_handler_entry(handler_output, invokedFun, reqID)
    preparation_ms = python_startup_ms = startup_ms = "unavailable"
    if received_ns <= dispatched_ns:
        preparation_ms = f"{(dispatched_ns - received_ns) / 1_000_000:.3f}"
        if entered_ns is not None and dispatched_ns <= entered_ns:
            python_startup_ms = f"{(entered_ns - dispatched_ns) / 1_000_000:.3f}"
            startup_ms = f"{(entered_ns - received_ns) / 1_000_000:.3f}"
    execLogger.info(
        "Startup timing: function=%s reqID=%s attempt=%s "
        "T0_ns=%d T1_ns=%d T2_ns=%s preparation_ms=%s "
        "python_startup_ms=%s startup_ms=%s handler_entry_unix_ns=%s "
        "pubsub_publish_time=%s pubsub_message_id=%s",
        invokedFun,
        reqID,
        tot_cont_hash,
        received_ns,
        dispatched_ns,
        entered_ns if entered_ns is not None else "unavailable",
        preparation_ms,
        python_startup_ms,
        startup_ms,
        entered_unix_ns if entered_unix_ns is not None else "unavailable",
        pubsub_publish_time,
        pubsub_message_id,
    )

    if entered_ns is None:
        measurement_status = "excluded_missing_T2"
    elif not received_ns <= dispatched_ns <= entered_ns:
        measurement_status = "excluded_invalid_order"
    else:
        measurement_status = "valid"
    write_startup_measurement(
        {
            "function": invokedFun,
            "reqID": reqID,
            "attempt": tot_cont_hash,
            "T0_ns": received_ns,
            "T1_ns": dispatched_ns,
            "T2_ns": entered_ns,
            "preparation_ms": preparation_ms
            if preparation_ms != "unavailable"
            else None,
            "python_startup_ms": python_startup_ms
            if python_startup_ms != "unavailable"
            else None,
            "startup_ms": startup_ms if startup_ms != "unavailable" else None,
            "status": measurement_status,
        }
    )

    delta = after - before
    if jsonfile["attributes"].get("branch") != None:
        # Cover the Merging functions
        invokedFun = (
            str(invokedFun) + str(jsonfile["attributes"].get("branch")) + str(reqID)
        )
        executionDurations[invokedFun] = {}

    if (invokedFun + str(reqID)) in executionDurations:
        newHash = uuid.uuid4().hex
        invokedFun = str(invokedFun) + ":fanout:" + str(newHash) + str(reqID)
        executionDurations[invokedFun] = {}
    else:
        invokedFun = invokedFun + str(reqID)
        executionDurations[invokedFun] = {}

    executionDurations[invokedFun]["duration"] = str(((delta).total_seconds()) * 1000)
    if tmpInvokedFun not in cacheDurations:
        cacheDurations[tmpInvokedFun] = []
        cacheDurations[tmpInvokedFun].append(float(((delta).total_seconds()) * 1000))
    else:
        cacheDurations[tmpInvokedFun].append(float(((delta).total_seconds()) * 1000))
    # Added for adaptive concurrency
    if adaptiveConcurrency == 1:
        if tmpInvokedFun not in allDurationsAvg:
            allDurationsAvg[tmpInvokedFun] = float(((delta).total_seconds()) * 1000)
        else:
            latParam = 0.8
            newL = float(((delta).total_seconds()) * 1000)
            prevValue = allDurationsAvg[tmpInvokedFun]
            allDurationsAvg[tmpInvokedFun] = (latParam * prevValue) + (
                (1 - latParam) * newL
            )
        deltaLat[tmpInvokedFun] = float(
            ((float(((delta).total_seconds()) * 1000)) - allDurationsAvg[tmpInvokedFun])
            / 1000
        )

    executionDurations[invokedFun]["reqID"] = reqID
    executionDurations[invokedFun]["start"] = str(before)
    executionDurations[invokedFun]["finish"] = str(after)
    executionDurations[invokedFun]["host"] = agent_args.host_id
    executionDurations[invokedFun]["function"] = str(invokedFun)
    executionDurations[invokedFun]["mergingPoint"] = ""
    if jsonfile["attributes"].get("branch") != None:
        executionDurations[invokedFun]["mergingPoint"] = str(
            jsonfile["attributes"].get("branch")
        )
    elif ":fanout:" in invokedFun:
        executionDurations[invokedFun]["mergingPoint"] = ":fanout:" + str(newHash)


flow_control = pubsub_v1.types.FlowControl(max_messages=20)
streaming_pull_future = subscriber.subscribe(
    subscription_path, callback=callback, flow_control=flow_control
)
print(f"Listening for messages on {subscription_path}..\n")
if not agent_args.idle_cleanup:
    print("Idle container cleanup disabled.")
thread = Thread(target=threaded_function, args=(lastexecutiontimestamps, agent_args.idle_cleanup))
thread.start()


with subscriber:
    try:
        streaming_pull_future.result()
    except Exception as e:
        print(
            f"Listening for messages on {subscription_path} threw an exception: {e.__class__}, {e!r}."
        )
        streaming_pull_future.cancel()
        streaming_pull_future.result()
