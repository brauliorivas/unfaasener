# UnFaaSener
[![Build Status](https://github.com/ubc-cirrus-lab/unfaasener/actions/workflows/python-app.yml/badge.svg)](https://github.com/ubc-cirrus-lab/unfaasener/actions/workflows/python-app.yml) [![GitHub license](https://img.shields.io/badge/license-Apache%202-blue.svg)](https://github.com/ubc-cirrus-lab/unfaasener/blob/main/LICENSE)

## Benchmark TODO

- [ ] [Step 8 — Four-state pilot](docs/startup-benchmark-implementation-plan.md#8-compare-the-four-starting-states-in-a-controlled-pilot). Run measured workflows with running containers, stopped containers, images only, and missing images. Compare startup times per worker.
- [ ] [Step 9 — Main comparison](docs/startup-benchmark-implementation-plan.md#9-run-the-main-state-comparison-with-a-justified-sample-size). Use pilot timings to choose the request count for each state. Run the comparison and report confidence intervals per worker and state.

UnFaaSener is a lightweight framework designed to empower serverless developers to decrease their expenses by harnessing non-serverless compute resources.
Whether it's your VMs, on-premise servers, or personal computers, UnFaaSener allows you to make the most of these underutilized resources.

UnFaaSener is not a new serverless platform.
It uses pub/sub services to glue serverless applications and offloading hosts.
UnFaaSener has been thoroughly tested and evaluated on [Google Cloud Functions](https://cloud.google.com/functions).

Our 2023 USENIX ATC paper provides in-depth insights into the design and evaluation of UnFaaSener: 
* [Paper PDF](https://www.usenix.org/system/files/atc23-sadeghian.pdf)
* [Presentation](https://www.youtube.com/watch?v=Yk9N5Ui6oaI)

## VM benchmark checklist

This example uses one Ubuntu 22.04 or 24.04 VM with sudo access and the existing ImageProcessing deployment in `serverless-research-espol`. Before starting, make sure GetInput logs the experiment ID, `test.png` is in the input bucket, and the three service-account key files are in `keys/` in your local checkout. [GCP and offload host setup](#gcp-and-offload-host-setup)

### Setup

1. **Local, from your UnFaaSener checkout.** Set the SSH destination and connect.

   ```bash
   export VM_TARGET=remote@host
   ssh "$VM_TARGET"
   ```

2. **VM.** Clone the `research` branch over HTTPS into your home directory.

   ```bash
   cd ~
   git clone --branch research https://github.com/brauliorivas/unfaasener.git
   cd ~/unfaasener
   ```

3. **Local, in a second terminal.** From your checkout, copy the keys before running setup. 

   ```bash
   ./copy.sh keys
   ```

4. **VM.** Run setup and follow the Google sign-in prompt. Reconnect after setup so Docker group membership takes effect.

   ```bash
   ./short_setup.sh
   ```

### Run an experiment

1. **VM.** Stop any previous run. Build the worker images if they are missing or the deployed worker code changed.

   ```bash
   cd ~/unfaasener
   export PATH="$HOME/.juliaup/bin:$PATH"
   source venv/bin/activate
   ./stop.sh --wait
   ```

   ```bash
   ./host-agents/execution-agent/containerize_image_workflow.sh
   ```

2. **VM.** Set the route if needed. This example sends all five workers to the VM and keeps GetInput on GCP.

   ```bash
   python3 scheduler/resetRoutingDecisions.py ImageProcessingWorkflow 1 --route 0AAAAA
   ```

3. **VM.** Start the agents and leave this terminal open. Wait for the execution agent to say it is listening on `vmSubscriber1`.

   ```bash
   ./initialDeploy.sh ImageProcessingWorkflow 1 cost --no-monitor
   ```

4. **VM, in a second SSH terminal.** For a warm-container experiment, start the containers now. The launcher stops existing containers during startup.

   ```bash
   cd ~/unfaasener
   ./host-agents/execution-agent/wake_image_workflow.sh
   ```

5. **Local.** Use the same terminal for sending traffic and analyzing the run. If this is your first FaaSProfiler run in this checkout, initialize and configure it once. The configure script requires `sponge` from `moreutils`, and the replay command uses `uv`.

   ```bash
   git -c 'url.https://github.com/.insteadOf=git@github.com:' submodule update --init tools/faas-profiler
   (cd tools/faas-profiler && bash configure.sh)
   ```

   Sign in with `gcloud auth login` if needed. Generate a fresh identity token shortly before sending so it is less than an hour old.

   ```bash
   export FAAS_EXPERIMENT_ID="image-$(python3 -c 'import uuid; print(uuid.uuid4().hex)')"
   FAAS_ENDPOINT_URL=$(gcloud functions describe ImageProcessing_GetInput \
       --project serverless-research-espol --region northamerica-northeast1 \
       --format='value(httpsTrigger.url)') && export FAAS_ENDPOINT_URL
   faas_identity_token=$(gcloud auth print-identity-token) &&
       export FAAS_AUTHORIZATION="Bearer $faas_identity_token"
   ```

6. **VM, in the second SSH terminal.** Start CPU sampling just before sending traffic. Move the previous `vm-cpu.csv` aside first if one exists.

   ```bash
   cd ~/unfaasener
   python3 sample_vm_cpu.py
   ```

7. **Local.** Choose one sender. For a sequential run, set the request count.

   ```bash
   python3 sequential.py --requests 100
   ```

   For FaaSProfiler, this command uses the smoke trace. For an Azure replay, substitute the exported `../../trace/replay-PAIR_ID.json`. [Trace replay](#trace-replay)

   ```bash
   (cd tools/faas-profiler && uv run ./WorkloadInvoker -c ../../trace.json)
   ```

8. **Wait for the workflows to finish.** A replay sender can finish submitting requests while downstream workers are still running. Check for the final resized outputs, then press Ctrl+C in the VM terminal running the CPU sampler. [Manual request verification](docs/manual-request-verification.md)

### Analyze

**Local, from your UnFaaSener checkout.** Use the same `VM_TARGET` and `FAAS_EXPERIMENT_ID` as above. Pull the VM measurements and download the GCP logs into the same directory.

```bash
run_dir="runs/$FAAS_EXPERIMENT_ID"
mkdir -p "$run_dir"
./copy.sh pull "$run_dir"
python3 download_experiment_logs.py "$FAAS_EXPERIMENT_ID" --output-dir "$run_dir"
python3 benchmark.py "$run_dir"
```

Open `runs/<experiment-id>/report/summary.md` for the latency and CPU results.

## Script quick reference

Log into the VM, pull the repository in `~/unfaasener`, and run the VM commands from that checkout. Trace replay can run from your computer.

### VM setup and benchmarks

| Script | Command | What it does |
| --- | --- | --- |
| [`short_setup.sh`](short_setup.sh) | `./short_setup.sh` | Calls `full_setup.sh` with the default project and the three key files in `keys/`. |
| [`full_setup.sh`](full_setup.sh) | `./full_setup.sh --host-key /path/host.json --monitor-key /path/monitor.json --scheduler-key /path/scheduler.json --project PROJECT_ID` | Prepares the VM, prompts for Google login, copies missing keys, and builds UnFaaSener. Use for custom keys or a different project. |
| [`resetRoutingDecisions.py`](scheduler/resetRoutingDecisions.py) | `python3 scheduler/resetRoutingDecisions.py ImageProcessingWorkflow 1 [--route 0AAAAA]` | Resets the log cursor and resources. Sets an all-GCP starting route by default, or applies the supplied fixed route. |
| [`initialDeploy.sh`](initialDeploy.sh) | `./initialDeploy.sh ImageProcessingWorkflow 1 cost [--no-monitor]` | Starts the agents in the foreground. `--no-monitor` skips the monitoring agent. |
| [`stop.sh`](stop.sh) | `./stop.sh --wait` | Stops the run launched by `initialDeploy.sh` and waits for it to exit. Omit `--wait` to return after sending the stop signal. |
| [`sequential.py`](sequential.py) | `python3 sequential.py --requests 2` | Sends ImageProcessing requests one at a time, waits for each final image, and prints the experiment ID. |
| [`download_experiment_logs.py`](download_experiment_logs.py) | `python3 download_experiment_logs.py ID` | Downloads the experiment's GCP logs to `getinput.json` and `workers.json`. |
| [`sample_vm_cpu.py`](sample_vm_cpu.py) | `python3 sample_vm_cpu.py` | Records whole-VM CPU usage during an experiment. See [measuring CPU on the offload VM](#measuring-cpu-on-the-offload-vm). |
| [`copy.sh`](copy.sh) | `./copy.sh keys` or `./copy.sh pull runs/ID` | Uses `VM_TARGET` to send local keys to the VM or retrieve VM timing files. |
| [`benchmark.py`](benchmark.py) | `python3 benchmark.py runs/ID` | Reads the experiment files in `runs/ID` and writes results to `runs/ID/report/`. See [all benchmark flags](#benchmarkpy-flags). |
| [`vmContainerizer.py`](host-agents/execution-agent/vmContainerizer.py) | `python vmContainerizer.py ImageProcessing_Flip` from `host-agents/execution-agent` with the VM virtual environment active | Downloads deployed GCP function source and builds the local Docker image. See [build VM worker images](#build-vm-worker-images). |
| [`containerize_image_workflow.sh`](host-agents/execution-agent/containerize_image_workflow.sh) | `./host-agents/execution-agent/containerize_image_workflow.sh` with the VM virtual environment active | Builds local Docker images for all five Image Processing workers. |
| [`wake_image_workflow.sh`](host-agents/execution-agent/wake_image_workflow.sh) | `./host-agents/execution-agent/wake_image_workflow.sh` | Creates and starts one idle container per worker image. |
| [`manageHostTopic.py`](manageHostTopic.py) | `python3 manageHostTopic.py --project_id PROJECT_ID --create` or `python3 manageHostTopic.py --project_id PROJECT_ID --delete --index N` | Creates the next free VM topic and subscription or deletes the pair for index `N`. Uses Google application credentials. |

### Build VM worker images

Run this on the VM after setup. The builder uses the project in `project-config.ini` and the host key `host-agents/execution-agent/vmExeModule.json`.

```bash
cd ~/unfaasener
source venv/bin/activate
./host-agents/execution-agent/containerize_image_workflow.sh
docker image ls name
```

- Run the single-worker command from the table to build one image.
- Watch `tail -n 50 -F ~/unfaasener/host-agents/execution-agent/output2.log` in a second terminal. The terminal’s `100%` shows the source download completed. Docker progress and errors go to the log.
- The batch script downloads fresh sources into a temporary directory on every run. When calling `vmContainerizer.py` directly after a redeploy, move the old worker ZIP and extracted directory aside first.

To get all five worker containers ready after building the images, run `./host-agents/execution-agent/wake_image_workflow.sh` after `initialDeploy.sh` has started the agents and before you send requests. New containers stay idle with `tail -F /etc/hosts` until a VM request arrives.

### Sender environment

Set these variables before running either `sequential.py` or FaaSProfiler. Use a fresh experiment ID for each run you want to analyze separately.

```bash
export FAAS_ENDPOINT_URL="FAAS_ENDPOINT_URL"
export FAAS_EXPERIMENT_ID="ANYNOTREPATEDVALUE"
export FAAS_AUTHORIZATION="Bearer HEREGCLOUDTOKEN"
```

### Trace replay

| Script | Command | What it does |
| --- | --- | --- |
| [`azure_trace.py list`](azure_trace.py) | `python3 azure_trace.py list` | Reads `trace/AzureFunctionsInvocationTraceForTwoWeeksJan2021.txt` and writes `trace/app-functions.csv` with pair IDs and invocation counts. |
| [`azure_trace.py export`](azure_trace.py) | `python3 azure_trace.py export PAIR_ID --limit 100` | Uses [`trace.json`](trace.json) as a template and writes `trace/replay-PAIR_ID.json` with the selected pair's request gaps. Optional `--start` and `--end` select a window in trace seconds. |
| [FaaSProfiler `configure.sh`](tools/faas-profiler/configure.sh) | `(cd tools/faas-profiler && bash configure.sh)` | One-time setup per checkout. Records local paths and creates `logs/` and `data_archive/`. Requires `sponge` from `moreutils`. `wsk` is only needed for OpenWhisk mode. |
| [FaaSProfiler `WorkloadInvoker`](tools/faas-profiler/WorkloadInvoker) | `(cd tools/faas-profiler && uv run ./WorkloadInvoker -c ../../trace.json)` | Sends authenticated HTTP requests on the configured schedule. Writes sender logs to `tools/faas-profiler/logs/SWI.log`. |

With the submodule initialized and the [sender environment](#sender-environment) loaded, run the three-request smoke trace.

```bash
(cd tools/faas-profiler && uv run ./WorkloadInvoker -c ../../trace.json)
```

For an Azure replay, regenerate the config with `azure_trace.py export` to include the experiment header, then use `../../trace/replay-PAIR_ID.json`.

### Fixed-route benchmark order

On the VM, activate the environment and launch UnFaaSener in the foreground.

```bash
source venv/bin/activate
./stop.sh --wait &&
    python3 scheduler/resetRoutingDecisions.py ImageProcessingWorkflow 1 --route 0AAAAA &&
    ./initialDeploy.sh ImageProcessingWorkflow 1 cost --no-monitor
```

`0AAAAA` keeps GetInput on GCP and sends Flip, Rotate, Filter, Greyscale, and Resize to the VM. `0A0000` offloads Flip only. The route reset writes all four routing fields and disables adaptive concurrency for an explicit route. Under load, the VM can still forward work to GCP.

The launcher stops existing containers. Wait until the execution agent is listening on `vmSubscriber1`, then prepare the Docker state for your trial. Load the [sender environment](#sender-environment) in a second terminal, then send traffic using [FaaSProfiler](#trace-replay) or the sequential sender.

```bash
python3 sequential.py --requests 2
```

To return to adaptive routing, stop the agents, run the reset command without `--route`, and launch without `--no-monitor`.

### On the VM or in a development checkout

| Script | Command | What it does |
| --- | --- | --- |
| [`setup.sh`](setup.sh) | `source venv/bin/activate && bash setup.sh` | Installs dependencies and creates data and log directories. Called by `full_setup.sh`. |
| [`setupJulia.jl`](setupJulia.jl) | `julia setupJulia.jl` | Installs Julia solver dependencies. Called by `setup.sh`. |
| [`build.sh`](build.sh) | `./build.sh` | Builds the monitoring agent via `compile.sh`. |
| [`compile.sh`](host-agents/monitoring-agent/compile.sh) | `cd host-agents/monitoring-agent && bash compile.sh` | Compiles the C++ monitoring agent. |
| [`run_tests.sh`](run_tests.sh) | `./run_tests.sh` | Runs the cost and latency solver tests and the C++ monitoring agent predictor test. |
| [`resetLastDecisions.py`](scheduler/resetLastDecisions.py) | `./venv/bin/python scheduler/resetLastDecisions.py ImageProcessingWorkflow 1 latency` | Manually clears local workflow history and saved decisions. |
| [`cleanup-queue.py`](host-agents/execution-agent/cleanup-queue.py) | `./venv/bin/python host-agents/execution-agent/cleanup-queue.py vmSubscriber1` | Manually discards messages received from the subscription during a 15-second window. |
| [`vmModule.py`](host-agents/execution-agent/vmModule.py) | Started by `initialDeploy.sh` | Listens on the VM Pub/Sub subscription, runs workers in Docker, and records startup timings. |
| [`rpsMultiHostSolver.jl`](scheduler/rpsMultiHostSolver.jl) | Started by `initialDeploy.sh` | Runs the Julia routing solver. |
| [`getWorkflowLogs.py`](log-parser/get-workflow-logs/getWorkflowLogs.py) | Started by `initialDeploy.sh` | Collects GCP workflow logs and updates the scheduler's measurements. Mode `1` runs once and mode `0` polls. |
| [`garbageCollector.py`](scheduler/garbageCollector.py) | Started by `initialDeploy.sh` | Periodically removes stale Datastore records used by workflow join stages. |
| [`init.sh`](host-agents/execution-agent/init.sh) | Inside a worker image, `bash /app/init.sh PAYLOAD REQUEST_ID` | Passes the two arguments to the worker’s `main.py`. |

### Benchmark deployment scripts

| Script directory | Command inside that directory | What it does |
| --- | --- | --- |
| [DNAVisualization GetInput](benchmarks/DNAVisualizationWorkflow/DNAVisualization_GetInput), [Visualize](benchmarks/DNAVisualizationWorkflow/DNAVisualization_Visualize), [GCP Workflow variant](benchmarks/gcp_workflows/DNAVisualization) | `./deploy.sh` | Runs the GCP Functions deploy command for that target. |
| [DNAVisualization AWS variant](benchmarks/aws_step_functions/DNAVisualization) | `./deploy.sh IMAGE_NAME` | Builds the image and pushes it to the ECR account and region configured in the script. |

## Setting Up and Building the Tool

**Before running the setup scripts, review the following notes:**

1. UnFaaSener uses [gcloud CLI](https://cloud.google.com/sdk/docs/install) for collecting serverless logs. 
Make sure you have it installed in your leader host.

2. Ensure that you have [Julia](https://julialang.org/downloads/platform/) installed before running the setup script, as the default solver is implemented in Julia (Our solver has been tested with `julia version 1.9.3`). 
Julia's solver offers superior performance, particularly for larger workflows or a higher number of offloading hosts. 
Nonetheless, you retain the flexibility to switch to the Gekko solver by modifying the value of the `solver` field within the [rankerConfig.ini](https://github.com/ubc-cirrus-lab/unfaasener/blob/main/scheduler/rankerConfig.ini) (set `solver = gekko` to use the Gekko solver and `solver = julia` to use the Julia solver).

3. In case of leader failure, the leaderFailure variable in the setup.sh needs to be set to 1 (```leaderFailure=1```) in order to retrieve host logs from the datastore.

Now, you are ready to set up the dependencies for the tool by simply running the following script:

```
./setup.sh 
```
Then, run the following script to build those components that need to be compiled:
```
./build.sh
```

## Deploying the System

To deploy the system, follow these steps:
1. **Giving the required credentials:** To create the necessary credentials for using UnFaaSener, follow the instructions [here](./scheduler/key/).
2. **Adding a new host:** To register a new host to UnFaaSener, you must assign a new Pub/Sub topic to the host and ensure that the host subscribes to this topic. To do this in Google Cloud Functions, follow these steps:
    1. **Create a Pub/Sub Topic:** 
        * Access the Pub/Sub service page on the Google Cloud Console.
        * Navigate to the *Topics* section and click on *CREATE TOPIC*. This topic will serve as the communication channel for the host.
        * The host topics follow the naming pattern `vmTopic+n`, where `n` represents the host number. For example, if you want to add the third host, name the topic as `vmTopic3`.
    2. **Configure the Host Subscription:**
        * To receive messages published to the topic, create a subscription for the host.
        * Go to the *Subscriptions* section and click on *CREATE SUBSCRIPTION*.
        * Provide a unique subscription ID for the host execution agent to use.
        * Select **never expire** for the expiration period if you want the host to be available indefinitely.
            <img src="./scheduler/key/Images/expire.png" alt="expireSubsciption"/>
        * For providing a level of fault tolerance, enable dead lettering while creating the subscription. You need to choose the dead-letter topic for your host subscription, which is assigned to another host. We suggest using a round-robin approach to assign the dead-letter topic for host<sub>i</sub> to the topic of host<sub>(i + 1)%numhosts</sub>.
            <img src="./scheduler/key/Images/deadLetter.png" alt="deadLetterTopic"/>
3. **Deployment Script:**
    * To ensure that all functions initially run as serverless functions by default, run [this](./scheduler/resetRoutingDecisions.py) script before running the system. 
    This script resets the routing decisions.
        ```
        python3 ./scheduler/resetRoutingDecisions.py [benchmark name] [number of offloading hosts]
        ``` 
    * Start the system using the [deployment script](./initialDeploy.sh). 
    This script launches the system, prepares the initial state, and starts the host agents.
    To run the script, simply use the following arguments:
        ```
        ./initialDeploy.sh [benchmark name] [number of offloading hosts] [optimization mode (latency/cost)]
        ``` 

## Acknowledgments

This work was supported by the Natural Sciences and Engineering Research Council of Canada (NSERC) and The University of British Columbia (UBC).
We are also thankful for cloud resources made available to us by the Digital Research Alliance of Canada, the Google Cloud Research Credits program, and the AWS Cloud Credit for Research program.

In addition to authors of our paper (Ghazal Sadeghian, Mohamed Elsakhawy, Mohanna Shahrad, Joe Hattori, and Mohammad Shahrad), we acknowledge Parshan Javanrood who played an important role in optimizing UnFaaSener's solver.

## DiSel Serverless Research code changes

We are researching the **average time UnFaaSener takes to start an offloaded function's Docker container** on a CloudLab host. The agents run natively; GCP runs the serverless baseline.

Changes so far:

- Added `profile.py` to create a configurable CloudLab node.
- Fixed Julia JSON parser compatibility and adjusted the existing CI test launcher.
- Updated Image Processing's bucket names and pinned `Werkzeug==2.3.8` for Flask 2.1 compatibility.
- Raised `ImageProcessing_GetInput` to 256 MiB and matched its workflow memory metadata.
- Added `full_setup.sh` and `stop.sh` for the host lifecycle. `setup.sh` keeps an existing Docker installation.
- Offloaded images use Python 3.12, `setuptools<81` for the old Datastore SDK, and files owned by the original `bin` runtime user.

## GCP and offload host setup

Steps followed for `serverless-research-espol`, using `northamerica-northeast1`:

1. Enabled billing and the Cloud Functions, Cloud Build, Artifact Registry, IAM, Storage, Pub/Sub, Datastore/Firestore, Logging and Monitoring APIs.
2. Created service accounts: `unfaasener-monitoring` (Monitoring Admin/Viewer), `unfaas-scheduler` (Cloud Datastore Owner), and `unfaas-host` (Cloud Functions Admin, Cloud Datastore Owner, Pub/Sub Publisher/Subscriber, Storage Object User, Logs Viewer). Downloaded their JSON keys to the [documented locations](./scheduler/key/).
3. Created the default database in **Datastore mode**, in the same region.
4. Created private Standard buckets `serverless-research-espol-imageprocessingsamples` and `serverless-research-espol-imageprocessingworkflowstorage`, with uniform bucket-level access. Uploaded the repository's `benchmarks/aws_step_functions/powerTuning/ImageProcessingBenchmark/sample_1/test.png` to the input bucket as `test.png`.
5. Created topics `ImageProcessing_Flip`, `ImageProcessing_Rotate`, `ImageProcessing_Filter`, `ImageProcessing_Greyscale`, `ImageProcessing_Resize`, and `vmTopic1`. Created pull subscription `vmSubscriber1` for `vmTopic1`; no dead-letter topic for this single-host setup.
6. Set `projectid` in `project-config.ini` and `PROJECT_ID` in all six Image Processing functions to the project ID. Set the functions' input/output bucket names to the names above.
7. Created Datastore kind `routingDecision`, entity `ImageProcessingWorkflow`: string `active = "50"`; strings `routing_25`, `routing_50`, `routing_75`, `routing_95` all set to `[[0], [0], [0], [0], [0], [0]]` (all stages on serverless).
8. Deployed all six functions as **Gen 1**, **Python 3.12**, **256 MiB**, with runtime service account `unfaas-host@serverless-research-espol.iam.gserviceaccount.com`. GetInput uses an authenticated HTTP trigger; the workers use their matching Pub/Sub topics. Entry points: `get`, `flip`, `rotate`, `filterr`, `greyscale`, `resize`.
9. Called GetInput with `{"message":"test.png"}` and checked all stages, logs and the resized output in Storage.

On an Ubuntu CloudLab VM with passwordless sudo, run from the checkout. Key paths refer to files on the VM.

```bash
# Install dependencies, configure credentials/project, and build. Does not start agents.
./full_setup.sh \
  --host-key /path/to/vmExeModule.json \
  --monitor-key /path/to/monitoringKey.json \
  --scheduler-key /path/to/schedulerKey.json \
  --project serverless-research-espol

```

Setup installs dependencies, copies missing keys from paths on the VM, configures the project, and builds the agents. To set an all-GCP starting route and launch the normal scheduler, run:

```bash
source venv/bin/activate
python3 scheduler/resetRoutingDecisions.py ImageProcessingWorkflow 1 &&
    ./initialDeploy.sh ImageProcessingWorkflow 1 latency
```

The third argument selects the scheduler objective (`latency` or `cost`). Stop the agents from a second terminal with `./stop.sh --wait`.

### Watching logs on the remote host

After SSH'ing into the host, run any of these commands directly there. Each shows the last 100 lines and follows new output. Press `Ctrl+C` to stop watching; the agents keep running.

Agent startup messages and Julia output appear in the terminal running `initialDeploy.sh`. Follow the scheduler’s decisions separately:

```bash
tail -n 100 -F ~/unfaasener/scheduler/logs/scheduler.log
```

Watch function output and startup timing records:

```bash
tail -n 100 -F ~/unfaasener/host-agents/execution-agent/logs/executionLogs.log
```

Watch only the combined T0/T1/T2 timing records:

```bash
tail -n 100 -F ~/unfaasener/host-agents/execution-agent/logs/executionLogs.log | grep --line-buffered 'Startup timing:'
```

`tail -F` keeps waiting if the log file has not been created yet and follows it if it is recreated.

For request verification, see [Manual request verification](docs/manual-request-verification.md).

### Where timing measurements are stored

| Source | Location | What it records |
| --- | --- | --- |
| VM timing CSV | `~/unfaasener/host-agents/execution-agent/data/startupMeasurements.csv` | Raw worker timestamps in nanoseconds. T0 is entry into the VM's Pub/Sub callback, T1 is immediately before Docker exec, and T2 is entry into the Python handler. |
| VM execution log | `~/unfaasener/host-agents/execution-agent/logs/executionLogs.log` | `Startup timing:` lines include T0/T1/T2, the broker's Pub/Sub publish time, and the handler entry Unix timestamp. |
| GCP Cloud Logging | `Handler entry:` lines for the ImageProcessing functions, exported to JSON for analysis | T2 and the handler entry Unix timestamp. Worker lines include the Pub/Sub publish time. GetInput also records the experiment ID when the sender provides it. |

T0 and T1 are VM measurements. To compare VM and GCP worker startup, subtract the Pub/Sub publish time from the handler entry Unix timestamp on each platform.

### Sending sequential requests

Load the [sender environment](#sender-environment) first. The sender also uses your `gcloud` login to read Cloud Logging and check the output bucket. The input image must already be in Storage.

```bash
python3 sequential.py --requests 100
```

- Defaults are `test.png`, a 60-second poll interval, and a 1,200-second per-workflow deadline.
- The sender prints `FAAS_EXPERIMENT_ID` at the start. Use that ID for log export and analysis.
- It waits for each final image, then advances. It also advances after failures or timeouts. Timed-out workflows may finish later.

### Measuring CPU on the offload VM

On the VM, start the sampler from `~/unfaasener` just before sending the experiment's first request.

```bash
python3 sample_vm_cpu.py
```

Press Ctrl+C after the last workflow finishes. The sampler writes the VM's aggregate CPU counters about once per second. Copy `vm-cpu.csv` alongside the experiment's GetInput JSON export if you analyze the run on another machine.

The report uses the full CPU capture window. The timing CSVs show the CPU usage in the sampled interval containing each VM handler's T2. GCP entries and VM entries outside the capture window have an empty CPU value.

### Copying keys and VM timing files

On your computer, set `VM_TARGET` to the VM's SSH destination, such as `remote@host` or an SSH alias. Run the command you need.

```bash
export VM_TARGET=remote@host
./copy.sh keys
mkdir -p runs/trace-123
./copy.sh pull runs/trace-123
```

`keys` copies the contents of local `keys/*` to `~/unfaasener/keys/` on the VM. `pull` copies `startupMeasurements.csv`, `executionLogs.log`, and `~/unfaasener/vm-cpu.csv` from the VM into the existing local directory.

### Analyzing an experiment

GetInput must be deployed with experiment logging enabled before collecting data. Both senders pass `X-Experiment-ID`. GetInput logs it alongside `reqID`, which joins the workflow's GCP and VM records.

With `gcloud` logged in, export both GCP log files for the experiment. Replace `trace-123` with your experiment ID.

```bash
python3 download_experiment_logs.py trace-123 --output-dir runs/trace-123
```

- `getinput.json` identifies the workflow requests in the experiment.
- `workers.json` contains their GCP worker timings. For an all-VM run, it contains `[]`.
- The default lookback is one day. Use `--freshness 7d` if needed to cover the run. Omit `--output-dir` to write both files in your current directory.

Put the experiment files in one directory. The analyzer looks for these names.

| File | Purpose |
| --- | --- |
| `getinput.json` | Required. Identifies the experiment and its requests. |
| `workers.json` | Optional. GCP worker timing export. |
| `startupMeasurements.csv` | Optional. VM T0/T1/T2 measurements. |
| `executionLogs.log` | Optional. VM Pub/Sub-to-handler timings. |
| `vm-cpu.csv` | Optional. CPU samples from the offloaded VM. |

```bash
python3 benchmark.py runs/trace-123
```

The analyzer infers the experiment ID and writes results to `runs/trace-123/report/`. If the logs contain several experiment IDs, pass `--experiment-id ID` to select one. Use `--run DIR` to write a rerun to a different directory if `report/` already exists. Use `--no-cpu` to skip CPU analysis.

#### `benchmark.py` flags

| Flag | Purpose |
| --- | --- |
| `-h`, `--help` | Print the command-line usage and exit. |
| `--experiment-id ID` | Select an experiment. Required when the logs contain more than one ID or when calling the script without a directory. |
| `--gcp-logs FILE` | Supply a Cloud Logging JSON export directly. Repeat for multiple exports. Required when calling the script without a directory. |
| `--vm-timings FILE` | Supply the VM startup timings from a custom path. |
| `--vm-log FILE` | Supply the VM execution log from a custom path. |
| `--no-cpu` | Skip CPU analysis. By default, the analyzer reads `vm-cpu.csv` alongside the first `--gcp-logs` file when present. |
| `--outputs FILE` | Optional list of final Storage object names, one per line, to confirm completion in addition to Resize timing records. |
| `--run DIR` | Write reports to a new directory. Defaults to `report/` inside the experiment directory. Required when calling the script without a directory. |
| `--confidence FLOAT` | Confidence level for the sample-size estimate. The default is `0.95`. |
| `--relative-margin FLOAT` | Relative margin around the mean for the sample-size estimate. The default is `0.05` (±5%). |

- `summary.md` reports completion, mean and median latencies, VM sample-size estimates, and average and peak VM CPU usage when sampled.
- `requests.json` lists workflows observed in the experiment's GetInput logs and their completion status.
- `measurements.csv` contains VM T0/T1/T2 rows. `publish-to-entry.csv` contains GCP and VM publish-to-handler measurements.
- `config.json` records the analysis inputs and options.

The estimate uses `ceil((z × SD / (relative_margin × mean))²)`. The largest worker estimate gives the total for a comparable new run with one valid VM observation per worker per workflow.
