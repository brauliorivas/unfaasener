# Startup benchmark implementation plan

Implement **one task at a time**, demonstrate it, and stop for code review. The [original plan](startup-benchmark-plan.md) remains the experiment specification.

The order is: **measure one worker → check the measurement → save real results → automate requests → run experiments**. Start with the existing manual request procedure; build a runner only after measurements work.

All examples below are **illustrative inputs and expected outputs**, not collected results, chosen experiment budgets, or commands that already exist. Times and counts are made up to explain behavior. Each task's example becomes a demonstration to perform when implementing it.

## Get a real measurement first

### 1. Measure from message receipt to Python dispatch

**Change:** in `host-agents/execution-agent/vmModule.py`, record T0 as the first operation in `callback()` and T1 immediately before Docker executes Python. Use `perf_counter_ns()` on both execution paths: existing container and new container.

Carry T0 through waiting and preparation. After execution, show T0, T1 and their difference in the existing logs, identified by request, worker and attempt. Keep the timestamps in memory until then. No settings file or new results system yet.

**Example input:** manually send `test.png` through GetInput with Flip routed to the host, using the existing [request guide](manual-request-verification.md).

**Example output:** `Flip, request=r1, attempt=a1: T0=1000000000 ns, T1=1200000000 ns, preparation=200 ms`.

**Review:** show one real log entry from each execution path. Time waiting before Python dispatch must be included. This is only preparation time; total startup is not measurable yet.

### 2. Capture T2 directly in each workflow handler

**Change:** add `perf_counter_ns()` as the first executable statement in every UnFaaSener workflow handler. Print the captured T2 with the function name and request ID at normal completion, keeping existing logic intact. No AST rewriting or separate launcher.

**Example input:** one Flip invocation.

**Example output:** `Handler entry: function=ImageProcessing_Flip reqID=r1 T2_ns=1250000000`.

**Review:** inspect the added lines. A handler that raises before normal completion does not emit T2 in this version. Redeploy changed functions and rebuild their cached host images/containers before host verification.

### 3. Collect T0, T1 and T2 in the host agent

**Change:** read T2 from Docker output on both execution paths, including output split across chunks. Combine it with the agent's T0/T1 for the same worker/request/attempt, and log all three timestamps together.

Calculate preparation = T1 − T0, Python startup = T2 − T1, and total startup = T2 − T0. Missing or invalid timing stays unavailable, never zero. Only combine timestamps from the same host execution, not GCP execution.

**Example input:** T0 = `1000000000`, T1 = `1200000000`, T2 = `1250000000` ns.

**Example output:** `request=r1, attempt=a1, worker=Flip: preparation=200 ms, Python startup=50 ms, total startup=250 ms`, alongside T0/T1/T2.

**Review:** verify combined logs for existing and new containers, plus a missing-T2 case. Use rebuilt worker images containing task 2's code. Clock compatibility and overhead are validated in task 5.

### 4. Flag failed or incomplete attempts from existing logs

**Work:** after a run, inspect the agent logs, worker output, build output and GCP logs. Match evidence to request, worker and attempt where possible. Record observed failures, missing timing, the last observed stage and the error text. Preserve raw logs for later analysis.

Start with manual log review; an offline parser can automate it later. Keep UnFaaSener's execution behavior unchanged: no retries, scheduling changes, busy-state cleanup fixes or container-management changes in this task.

Use `failure_observed` when logs establish a failure, and `incomplete_unknown` when evidence is missing or cannot be linked confidently. Record workflow completion separately using the final output. A missing T2 is not proof of failure, and a final image does not identify every attempt's outcome. Retry analysis is outside the current scope.

**Example input → output:** a traceback linked to Flip/request r1 → flag `failure_observed`, save the error and log location, and retain any available timing.

**Example input → output:** request r2 lacks timing and final output at timeout, with no identifiable error → flag `incomplete_unknown`; do not invent a failure cause.

**Review:** demonstrate what the current logs can establish and explicitly mark gaps. Thread errors may lack request IDs, concurrent output can interleave, and the new-container path currently logs individual byte values. Existing logs support a first pass, but do not guarantee complete per-attempt diagnosis. Any extra runtime logging requires a separately reviewed change.

### 5. Verify that the measured times mean what we claim

**Change:** add focused validation using Flip and a temporary test handler. Verify that host/container monotonic clocks can be compared. Check timing boundaries with deliberate delays and compare execution with and without measurement code to assess overhead.

**Example input → output:** add a 100 ms delay during imports → Python startup and total startup increase by approximately 100 ms.

**Example input → output:** add a 100 ms delay inside the handler after T2 → completion takes longer, but the measured startup should not increase by that delay.

**Review:** show the clock check, delay checks and overhead comparison. Reject invalid timestamp ordering. Resolve measurement problems before collecting experimental results.

## Save and automate what now works

### 6. Save the real measurements to a results file

**Build:** a writer for the measurements already produced by tasks 1–5. Write after execution, outside the startup interval. Use one record per worker attempt, so retries remain distinct.

Save run/request/attempt IDs, worker, actual placement and starting state, image/container IDs, T0/T1/T2 and outcome. Record observed state before preparation changes it. Preserve incomplete records. Alongside results, save code/dependency versions, input, host limits and cache policy.

**Example input:** a completed Flip attempt from the existing logs.

**Example output:** a results-file entry containing `request=r1, worker=Flip, state=running, placement=host, startup_ms=250, outcome=success`, plus the raw timestamps and identifiers.

**Example input → output:** two attempts for request `r1` → two records with different attempt IDs, not one overwritten result.

**Review:** run one request, open its saved record and compare it with the logs. This is the first new results file, and it contains actual measurements.

## Goal-based experiments (from task 7 onward)

From here, each numbered task is a complete experiment with a useful result to review. The subtasks are suggestions for implementing that experiment, not separate deliverables or a fixed function-by-function checklist. Design the pieces together around the experiment before coding them.

Keep UnFaaSener's execution behavior intact. Do not add retries, build locks, scheduling fixes or container-management fixes. Use external preparation and existing configuration to establish experimental conditions. Preserve existing results and record any experiment setup changes.

The sequential runner and reusable request/completion/collection functions live together in `benchmark.py`. The earlier `workflow_requests.py` CLI has been replaced. Reuse these functions where they fit future experiments; do not treat each function as its own task.

For all goals:

- Group requests using the run ID and the recorded workflow `reqID`; never guess membership from nearby timestamps. Preserve submissions whose workflow ID could not be resolved.
- Use timing rows with `T0 ≤ T1 ≤ T2` for duration statistics. Preserve and count excluded rows. Keep attempt IDs, and report workers without a host measurement separately. A missing row alone does not establish whether a worker ran in GCP, failed on the host or was never reached.
- Check workflow completion separately: a matching final image means completion was observed. Record the check time. An absent image means `output_not_found` at that check; after the configured deadline, report `not_completed_within_deadline`, not a proven execution failure.
- Keep the completion checker reusable: give it a list of request IDs and get their current output status without an internal waiting loop. The experiment runner decides whether and when to check again.
- Save the settings, input, code/dependency versions, host limits and relevant raw records/logs with the run. Do not silently replace failed or excluded requests with additional requests.

### 7. Run a first 100-request ImageProcessing benchmark

**Goal:** send 100 whole-workflow requests, one at a time, and produce a report showing their completion and each worker's startup measurements. This is the first complete use of our measurement tools.

Use full offload (`0AAAAA`): GetInput runs in GCP and the five workers run on the host. Keep routing and admission settings fixed, with scheduler routing updates disabled through experiment setup. There is no latency/cost comparison in this run.

Record the initial Docker state, then let images and containers evolve naturally across the 100 requests. Do not reset before each request. This run checks the end-to-end benchmark process and describes that sequence; it is not a comparison of the four starting states and does not establish the final scientific sample size.

**Suggested subtasks:**

- Define one run configuration: host, endpoint, input, output bucket, worker list, `requests=100`, polling interval and completion timeout. Save it before sending. Treat 100 as the total number of measured workflow submissions, not 100 per state or 100 worker invocations. Record any warm-up separately and exclude it from this count.
- Implement a sequential runner using the existing request API. Record each submission under the run, resolve its workflow ID, and check its final output before sending the next request. Polling belongs in this runner, not in the completion-check function.
- Implement the completion checker for a list of request IDs, matching each ID to its `resized-...` object in GCP Storage. Return current status, object location and check time. Reuse the same checker later for trace runs.
- On an unresolved submission or completion timeout, save progress and stop the sequential run with the outstanding request identified. Do not silently send the next workflow or reset resources while the earlier one may still be running.
- Copy the host timing CSV and relevant logs, then select rows using this run's request IDs. Keep raw rows; summarize valid/excluded measurements, missing worker measurements and workflow completion. A successful fully offloaded run should have measurements for five workers per workflow, but do not assume one row per worker when counting actual attempts.
- Produce a short report with submitted/completed counts and per-worker preparation, Python startup and total startup counts, means and spread. Mark an interrupted run as partial. Validate the runner with a few requests before executing the configured 100-request run.

**Example input → output:** `requests=100, input=test.png, route=0AAAAA` → one run folder containing 100 submission records, their completion checks, matched timing rows and a per-worker report. If every worker has exactly one valid attempt, that is 500 valid timing rows.

**Example input → output:** request 18 has no final image by its deadline → save a partial run with 18 submissions, 17 observed completions and one outstanding request; no request 19 is sent automatically.

**Done when:** one command can run this experiment and leave a result we can review without manually joining request IDs, checking images or copying individual CSV rows. Review the report and trace a few rows back to their requests. No new worker instrumentation is required.

### 8. Compare the four starting states in a controlled pilot

**Goal:** answer how startup differs when a worker container is running, stopped, absent, or its image is absent. Extend the working benchmark from goal 7 rather than building another runner.

| State | What must exist before each measured workflow | Function warm-up |
|---|---|---|
| Running reuse | Function images and idle running containers | Yes, then leave running |
| Stopped restart | Function images and stopped containers | Yes, then stop |
| New container | Function images, no worker containers | No |
| Missing image | No function images or worker containers | No |

**Suggested subtasks:**

- Choose explicit `pilot_requests_per_state`, `warmup_requests`, `confidence_level` and `relative_margin` before collection. The 100-request run from goal 7 does not automatically become a pilot for every state.
- Add scoped preparation and verification for all five workers. For running/stopped trials, warm up freshly prepared containers with at least one successful execution per worker. For missing-image trials, retain the pinned base image and clear function build caches; deleting the function image alone is insufficient. Allow caches to develop between stages of that workflow.
- Keep the agent ready before measurement. Reset Docker and agent bookkeeping together using a consistent restart/readiness procedure outside the timing interval. Record the metadata-cache policy; do not patch upstream tracking behavior.
- Run `prepare → verify → send → observe completion → collect`, one workflow at a time, with fixed full-offload routing and admission settings. Finish outstanding work before resetting. If that cannot be established, stop and preserve the partial run.
- Label records with the verified preparation state and distinguish warm-up from measured requests. Produce the same report as goal 7, now grouped by worker and state.

**Example input → output:** a small demonstration with `pilot_requests_per_state=2` → 8 measured workflows across four verified states, plus separately recorded warm-ups, and a comparison table for each worker. Choose the actual pilot count explicitly.

**Done when:** the pilot report compares all four states, with preparation evidence and valid/excluded/missing counts. We can explain the conditions behind each result instead of relying on state labels alone.

### 9. Run the main state comparison with a justified sample size

**Goal:** turn the pilot into the main controlled experiment and report the precision actually achieved.

**Suggested subtasks:**

- Calculate the pilot mean and standard deviation for each worker/state using valid measurements. Estimate `N = ceil((z × stddev / (relative_margin × mean))²)` using the chosen confidence level. Flag insufficient data or a nonpositive mean instead of inventing a count.
- Use the largest worker estimate for each state as the basis for its request budget. The formula estimates valid observations, not guaranteed successful submissions; review exclusions and dependence between samples before fixing `main_requests_per_state`.
- Save the chosen counts, sessions and state order before collecting. Spread requests across sessions and vary state order. Keep main, pilot and warm-up results separate, using the same state preparation procedure.
- Run the experiment on a quiet host with consistent inputs, initial bucket contents and environment. Reuse the runner, completion checks and collection from the earlier goals.
- Report startup and its two parts per worker/state, counts and achieved confidence intervals. Account for shared workflows/sessions when assessing uncertainty. Keep full-offload routing; there is no latency/cost split.

**Example input → output:** one state's worker estimates are `[97, 120, 80, 105, 90]` → review a budget based on at least 120 valid observations per worker, then fix the submission count and session schedule before collection.

**Done when:** the main report answers the four-state comparison with traceable raw data and achieved uncertainty, not just a chosen number of requests.

### 10. Replay a real arrival trace and compare latency/cost modes

**Goal:** measure startup and completion under a real traffic schedule, allowing workflows to overlap and UnFaaSener to make its normal routing decisions.

**Suggested subtasks:**

- Select Azure 2021 trace segments and derive offsets from `end_timestamp − duration`. These are reconstructed execution starts, not original arrival timestamps. Preserve spacing and idle gaps; choose segments before inspecting experiment outcomes.
- Extend the sender to dispatch whole workflows at their planned offsets without waiting for HTTP responses, ID lookup or workflow completion to schedule later requests. Reuse the request API with concurrent dispatch; record planned/actual sends and lateness. Run the sender on a separate machine from the offload host.
- Configure segments, `trace_preroll_seconds`, `trace_repetitions`, `max_sender_lateness_seconds` and `completion_timeout_seconds`. Prepare matched initial images, absent containers and scheduler history for latency/cost runs. Replay preceding trace as unmeasured preparation, then continue without resetting.
- Use the list-based completion checker during or after replay, followed by a bounded completion observation period. Preserve requests that remain unresolved or outstanding. Do not wait for each workflow before sending the next scheduled request.
- Collect run-scoped measurements and compare modes using the same schedule. Report per-worker timings, completion counts, offered/completed throughput, offload fraction and observed state frequencies where evidence supports them. Mark unavailable placement/state as unknown.

**Example input → output:** offsets `[0, 2, 12]` seconds → dispatch all three on schedule even if the first workflow takes 5 seconds. Check their outputs together afterward and join their timing rows by request ID.

**Done when:** a validated trace replay produces comparable latency/cost reports and shows how closely actual sends followed the intended schedule.

### 11. Measure what changes under higher load

**Goal:** extend the working experiment tools to show how startup and completion change as workflows overlap more heavily. Treat each variant as a separate experiment with its own configuration and report.

**Suggested subtasks:**

- **Fixed-rate full offload:** use a capacity pilot to choose `load_rates_rps`, then fix preparation time, measurement duration and repetitions. Keep `0AAAAA`, start comparable runs from the same state, and send independently of completion. Rates count whole workflows per second; no latency/cost split.
- **Overlapping batches from four states:** prepare a state once, send `batch_requests` using `batch_arrival_schedule`, drain the batch, and repeat for `batch_repetitions`. Reset only between batches. Later requests may see a different state from the batch's initial state; record observed state where available.
- **Faster trace replay:** divide all arrival gaps, including pre-roll gaps, by each configured `trace_time_scales` value. Repeat each segment/scale under both modes using matched schedules. Keep native timing as the baseline and leave the idle timeout unchanged.
- Reuse dispatch, run IDs, list-based completion checking, collection and reporting. Record lateness, completed/outstanding requests and missing/excluded measurements. Do not add build locks or alter allocation/concurrency to make the workload behave differently.

**Example input → output:** 2 workflows/second over a 3-second measured interval → planned offsets `[0, 0.5, 1, 1.5, 2, 2.5]`, then a report of their actual timings and completions.

**Example input → output:** trace offsets `[0, 2, 12]` at scale 2 → `[0, 1, 6]`. Scaling changes both load and idle/reuse opportunities; preserve that distinction in the report.

**Done when:** the reports show how increasing load affects the measured startup distributions and completed throughput, with the offered schedule and experimental conditions recorded.

### 12. Repeat the experiments on other workflows

**Goal:** determine whether the findings extend beyond ImageProcessing using the same experiment tools.

**Suggested subtasks:**

- Add each workflow's endpoint, payload, worker list and final-output check as configuration or a small workflow-specific adapter. Do not assume five workers, a `message` payload or a resized image.
- Deploy the T2 handler changes already added to those workflow sources and refresh the host's cached images. Verify that request-ID lookup works with each entry point's response and logs.
- Validate one complete workflow, then reuse the relevant sequential, controlled-state and replay experiments with explicit settings. Keep results separate by workflow.

**Example input → output:** configure the video workflow's input and completion artifact → a run folder and report with video stages, using the same grouping and collection process as ImageProcessing.

**Done when:** another workflow produces a complete, comparable experiment report without a duplicate benchmark framework.

## Next implementation request

“Implement goal 7: a complete 100-request sequential ImageProcessing benchmark, reusing the existing request API. Include configuration, completion checks, collection and a readable report. Explain the proposed host/routing changes before applying them, validate with a short run, then carry out the 100-request run. Keep the implementation focused on this experiment and stop for review when its results are ready.”
