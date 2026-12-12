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

## Script quick reference

Log into the VM, pull the repository in `~/unfaasener`, and run the VM commands from that checkout. Trace replay can run from your computer.

### VM setup and benchmarks

| Script | Command | What it does |
| --- | --- | --- |
| [`profile.py`](profile.py) | Select this file as the CloudLab experiment profile | Creates one configurable VM or bare-metal node. |
| [`short_setup.sh`](short_setup.sh) | `./short_setup.sh` | Calls `full_setup.sh` with the default project and the three key files in `keys/`. |
| [`full_setup.sh`](full_setup.sh) | `./full_setup.sh --host-key /path/host.json --monitor-key /path/monitor.json --scheduler-key /path/scheduler.json --project PROJECT_ID` | Prepares the VM, prompts for Google login, copies missing keys, and builds UnFaaSener. Use for custom keys or a different project. |
| [`configuration.py`](configuration.py) | `./venv/bin/python configuration.py --route 0AAAAA` or `./venv/bin/python configuration.py --defaults` | Updates the Datastore route and the VM’s scheduler settings. `0AAAAA` offloads all five workers, `0A0000` offloads Flip only, and `--defaults` applies all-GCP routing (`000000`) and scheduler defaults. |
| [`start.sh`](start.sh) | `./start.sh` | Starts the normal agents and scheduler. `--mode latency` or `--mode cost` selects the objective. `--initialize` also resets workflow history, stops worker containers, and drains the host subscription. |
| [`start.sh --fixed-route`](start.sh) | `./start.sh --fixed-route` | Starts just the execution agent for a route already set by `configuration.py`. |
| [`start.sh --no-idle-cleanup`](start.sh) | `./start.sh --fixed-route --no-idle-cleanup` | Disables the agent’s 10-minute idle stop. Works with normal startup too. |
| [`stop.sh`](stop.sh) | `./stop.sh --wait` | Stops the saved agents and waits for them and the scheduler to exit. Omit `--wait` to send the stop signals and return immediately. |
| [`benchmark.py`](benchmark.py) | `./venv/bin/python benchmark.py --run runs/check-2 --requests 2` | Sends workflows sequentially, checks completion, and writes `summary.md` and `measurements.csv` to a new run folder. Default count is 100. |
| [`prepare_docker.py`](prepare_docker.py) | `./venv/bin/python prepare_docker.py prepare stopped` then `./venv/bin/python prepare_docker.py finalize stopped` | Prepares and verifies `running`, `stopped`, `image_only`, or `missing_image`. `--images-archive` loads saved worker images if needed. For `missing_image`, preload `python:3.12-slim` and pass `--prune-build-cache` on the dedicated VM. |
| [`manageHostTopic.py`](manageHostTopic.py) | `python3 manageHostTopic.py --project_id PROJECT_ID --create` or `python3 manageHostTopic.py --project_id PROJECT_ID --delete --index N` | Creates the next free VM topic and subscription or deletes the pair for index `N`. Uses Google application credentials. |

### Trace replay

| Script | Command | What it does |
| --- | --- | --- |
| [`azure_trace.py list`](azure_trace.py) | `python3 azure_trace.py list` | Reads `trace/AzureFunctionsInvocationTraceForTwoWeeksJan2021.txt` and writes `trace/app-functions.csv` with pair IDs and invocation counts. |
| [`azure_trace.py export`](azure_trace.py) | `python3 azure_trace.py export PAIR_ID --limit 100` | Uses [`trace.json`](trace.json) as a template and writes `trace/replay-PAIR_ID.json` with the selected pair's request gaps. Optional `--start` and `--end` select a window in trace seconds. |
| [FaaSProfiler `configure.sh`](tools/faas-profiler/configure.sh) | `(cd tools/faas-profiler && bash configure.sh)` | One-time setup per checkout. Records local paths and creates `logs/` and `data_archive/`. Requires `sponge` from `moreutils`. `wsk` is only needed for OpenWhisk mode. |
| [FaaSProfiler `WorkloadInvoker`](tools/faas-profiler/WorkloadInvoker) | `(cd tools/faas-profiler && uv run ./WorkloadInvoker -c ../../trace.json)` | Sends authenticated HTTP requests on the configured schedule. Writes sender logs to `tools/faas-profiler/logs/SWI.log`. |

With the FaaSProfiler submodule initialized and configured, run the three-request smoke trace.

```bash
export FAAS_ENDPOINT_URL="https://northamerica-northeast1-serverless-research-espol.cloudfunctions.net/ImageProcessing_GetInput"
token=$(gcloud auth print-identity-token) &&
    export FAAS_AUTHORIZATION="Bearer $token" &&
    (cd tools/faas-profiler && uv run ./WorkloadInvoker -c ../../trace.json)
```

For an Azure replay, replace `../../trace.json` with `../../trace/replay-PAIR_ID.json`. Read worker timings from Cloud Logging or the VM's [execution log](#watching-logs-on-the-remote-host).

### Fixed-route benchmark order

```bash
./short_setup.sh   # Fresh Ubuntu 22.04 or 24.04 VM. Passwordless sudo required.
gcloud auth login --no-launch-browser  # VM login, if needed.
run="runs/check-$(date +%Y%m%d-%H%M%S)"

./stop.sh --wait &&
    ./venv/bin/python configuration.py --route 0AAAAA &&
    ./start.sh --fixed-route &&
    ./venv/bin/python benchmark.py --run "$run" --requests 2
```

- **Sender** — the VM’s Python virtual environment and an authenticated `gcloud` session.
- **Docker trial** — stop agents → prepare → separate warm-up if required → finalize → start fixed-route agent → send one measured workflow.
- **Workflow warm-up** — start fixed-route agent → send one unmeasured workflow → wait for completion and idle workers → stop agents before `finalize`.
- **Return to normal operation** — wait for workflows to finish → stop agents → apply `--defaults` → start normally.
- **Check progress** — [agent and worker logs](#watching-logs-on-the-remote-host). Docker builds append to `~/unfaasener/host-agents/execution-agent/output2.log` on the VM.

### On the VM or in a development checkout

| Script | Command | What it does |
| --- | --- | --- |
| [`setup.sh`](setup.sh) | `source venv/bin/activate && bash setup.sh` | Installs dependencies and creates data and log directories. Called by `full_setup.sh`. |
| [`setupJulia.jl`](setupJulia.jl) | `julia setupJulia.jl` | Installs Julia solver dependencies. Called by `setup.sh`. |
| [`build.sh`](build.sh) | `./build.sh` | Builds the monitoring agent via `compile.sh`. |
| [`compile.sh`](host-agents/monitoring-agent/compile.sh) | `cd host-agents/monitoring-agent && bash compile.sh` | Compiles the C++ monitoring agent. |
| [`initialDeploy.sh`](initialDeploy.sh) | `./initialDeploy.sh ImageProcessingWorkflow 1 latency` | Original foreground deployment. Stops every Docker container, resets workflow history, drains the subscription, and starts the scheduler and agents. |
| [`run_tests.sh`](run_tests.sh) | `./run_tests.sh` | Runs the cost and latency solver tests and the C++ monitoring agent predictor test. |
| [`resetRoutingDecisions.py`](scheduler/resetRoutingDecisions.py) | `python3 scheduler/resetRoutingDecisions.py ImageProcessingWorkflow 1` | Sets workflow routing to GCP and resets saved timestamps and resource counters. |
| [`resetLastDecisions.py`](scheduler/resetLastDecisions.py) | `python3 scheduler/resetLastDecisions.py ImageProcessingWorkflow 1 latency` | Clears workflow history and saved decisions. Called by `start.sh --initialize`. |
| [`cleanup-queue.py`](host-agents/execution-agent/cleanup-queue.py) | `python3 host-agents/execution-agent/cleanup-queue.py vmSubscriber1` | Drains the host subscription. Called by `start.sh --initialize`. |
| [`vmModule.py`](host-agents/execution-agent/vmModule.py) | Started by `start.sh` | Listens on the VM Pub/Sub subscription, runs workers in Docker, and records startup timings. |
| [`rpsMultiHostSolver.jl`](scheduler/rpsMultiHostSolver.jl) | Started by normal `start.sh` | Runs the Julia routing solver. |
| [`getWorkflowLogs.py`](log-parser/get-workflow-logs/getWorkflowLogs.py) | Started by normal `start.sh` | Collects GCP workflow logs and updates the scheduler's measurements. Mode `1` runs once and mode `0` polls. |
| [`garbageCollector.py`](scheduler/garbageCollector.py) | Started by normal `start.sh` | Periodically removes stale Datastore records used by workflow join stages. |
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
- Added `full_setup.sh`, `start.sh` and `stop.sh` for the host lifecycle. `setup.sh` keeps an existing Docker installation.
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

# Start without resetting state.
./start.sh --mode latency

# Stop the processes started by start.sh.
./stop.sh

# Explicitly reset workflow history, stop its containers and drain the subscription.
./start.sh --initialize --mode cost
```

Setup installs dependencies, copies missing keys from paths on the VM, configures the project, and builds the agents.

`start.sh` mirrors the startup commands in `initialDeploy.sh`, adding `nohup` and saving agent PIDs in `~/.unfaasener.pids` for `stop.sh`. `--mode` is optional; omission keeps the configured mode. `initialDeploy.sh` is unchanged.

Only `--initialize` runs the reset steps copied from `initialDeploy.sh`. No automatic warm-up requests are sent. The original log collector still needs completed cloud executions as input; prepare those before starting a fresh experiment. Normal scheduling can update routing after startup.

Wait for workflow requests and scheduling work to finish before stopping. Stop sends termination signals to the saved agents and retains containers, images and experiment data. Logs append to `~/unfaasener/scheduler/logs/initialDeploy.log`.

### Watching logs on the remote host

After SSH'ing into the host, run any of these commands directly there. Each shows the last 100 lines and follows new output. Press `Ctrl+C` to stop watching; the agents keep running.

Watch the combined agent output, including Julia solver output and errors:

```bash
tail -n 100 -F ~/unfaasener/scheduler/logs/initialDeploy.log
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


### Running the 100-request benchmark

Run the sender on the prepared VM with `gcloud` logged in. The account needs
function invocation, log reading, and bucket listing access. The image must
already exist in the input bucket.

```bash
./venv/bin/python benchmark.py --run runs/image-100
```

Defaults: 100 sequential ImageProcessing requests, `test.png`, checks every
60 seconds, and a 1,200-second completion deadline per request. For a short check:

```bash
./venv/bin/python benchmark.py --run runs/image-check --requests 2
```

The run folder must be new. It contains:

- `config.json`: benchmark settings and sender versions.
- `requests.json`: every submission, its workflow ID, route, final image and check time.
- `measurements.csv`: all this run's timing rows, including failed workflows and excluded rows.
- `summary.md`: completion/failure counts; statistics and sample-size estimates use only completed workflows.
- `result.json`: whether the run finished or stopped early, and any error.

The summary also estimates the valid startup measurements needed per worker for
**95% confidence (5% significance level)** and a **±5% relative margin around the
mean**. These are separate targets, configurable with `--confidence 0.95` and
`--relative-margin 0.05`, and are printed in the report and saved in `config.json`.
It uses `ceil((z × SD / (relative_margin × mean))²)` and takes the largest worker
estimate as the target for a new run, assuming one valid observation per worker
per workflow. This is a new run's total, not an additional count. Missing or
excluded measurements may require more submissions. Insufficient or zero-variance
pilot data is marked `N/A`, without an overall recommendation.

The estimate assumes independent observations and comparable, stable conditions;
it is approximate, not an exact guarantee or a power calculation for comparing
systems. For the later four-state experiment, estimate each state separately.

The loop sends one request, resolves its workflow ID, and checks for its final
image. On a submission/check error, unresolved ID or completion deadline, it
records that request's outcome and continues to the next. The configured count
includes failed requests; the script never resends or replaces them. Network
read timeouts during image checks still retry after the polling interval within
the same deadline. Other request errors (including permission errors) are recorded
as failed and advance the loop.

`requests.json` preserves every request, status and error. The CSV retains all
matching measurements, but the Markdown analysis excludes every row belonging
to a workflow not marked `completed`. Failed/completion counts remain visible.
A request marked failed or timed out may still finish later; moving on can
therefore overlap with its remaining work. Outcomes are not rechecked afterward.
`result.json` reports `completed` when the request loop and collection finish,
even if individual requests failed. Interruptions and run-level errors such as
failure to save/collect results still leave a partial run.

Prepare the host before running the benchmark. At the end, it reads the VM’s
`host-agents/execution-agent/data/startupMeasurements.csv` and saves rows that
match this run’s request IDs.
Images and containers are retained throughout the run. This is not yet the
four-state comparison. Review `result.json` alongside the summary after a partial run.

Reusable functions remain in `benchmark.py`: `send_request(config, payload)`,
`check_completion(config, request_ids)` and `collect(config, folder, requests)`.
The completion checker accepts a list and does not wait internally. For
scheduled arrivals, use [FaaSProfiler](#trace-replay).

#### Setting a fixed route or applying defaults

Run these commands on the VM after the benchmark and any outstanding
workflows have finished. `stop.sh --wait` signals the saved agents and waits
for them and any outstanding scheduler processes to exit. A successful stop
comes before changing settings so the scheduler cannot overwrite a fixed route.

```bash
# GetInput in GCP, all five workers on the host.
./stop.sh --wait &&
    ./venv/bin/python configuration.py --route 0AAAAA &&
    ./start.sh --fixed-route

# After the run, apply the defaults and start normal operation.
./stop.sh --wait &&
    ./venv/bin/python configuration.py --defaults &&
    ./start.sh
```

Route positions are GetInput, Flip, Rotate, Filter, Greyscale and Resize. The
first character must be `0`; the others may be `0` (GCP) or `A` (this host).
Use `0A0000` to offload Flip alone in this single-host ImageProcessing setup.

`configuration.py --route` writes the route to all four Datastore routing fields,
disables adaptive concurrency, and fixes `mufactor=1`. `start.sh --fixed-route`
starts only the execution agent. UnFaaSener's existing CPU-overload fallback can
still forward a worker to GCP.

`configuration.py --defaults` sets the Datastore route to `000000` (all stages
in GCP), selects `ImageProcessingWorkflow` in latency mode, enables adaptive
concurrency, and sets `mufactor=1`. Both configuration commands can run on a
freshly prepared host. Running `start.sh` afterward starts the normal agents,
so the scheduler can update routing again.

`configuration.py` uses the checkout’s project configuration and scheduler
service-account key. Agent startup output goes to
`~/unfaasener/scheduler/logs/initialDeploy.log`.
