#!/usr/bin/env bash
set -euo pipefail

if [[ ${1:-} == --help ]]; then
    echo "Usage: $0 [--mode latency|cost] [--initialize] [--no-idle-cleanup]"
    echo "       $0 --fixed-route [--initialize] [--no-idle-cleanup]"
    echo '  --mode             Select the scheduler objective.'
    echo '  --initialize       Clear local agent and Docker build logs before starting.'
    echo '  --fixed-route      Start only the execution agent.'
    echo '  --no-idle-cleanup  Disable automatic idle-container stops.'
    exit 0
fi
mode=; initialize=false; fixed_route=false; disable_idle_cleanup=false
while [[ $# -gt 0 ]]; do
    case "$1" in
        --mode) mode=${2:?Missing mode}; shift 2 ;;
        --initialize) initialize=true; shift ;;
        --fixed-route) fixed_route=true; shift ;;
        --no-idle-cleanup) disable_idle_cleanup=true; shift ;;
        *) echo "Unknown option: $1" >&2; exit 1 ;;
    esac
done
case "$mode" in ''|latency|cost) ;; *) echo 'Invalid mode. Expected latency or cost.' >&2; exit 1 ;; esac
if [[ "$fixed_route" == true && -n "$mode" ]]; then
    echo '--mode requires the scheduler. Omit --fixed-route.' >&2
    exit 1
fi

export PATH="$HOME/.juliaup/bin:$HOME/google-cloud-sdk/bin:$PATH"
export TZ=UTC PYTHONUNBUFFERED=1
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
pidfile="$HOME/.unfaasener.pids"
[[ ! -f "$pidfile" ]] || { echo 'Run stop.sh before starting again.' >&2; exit 1; }
log="$PWD/scheduler/logs/initialDeploy.log"
if [[ "$initialize" == true ]]; then
    rm -f -- "$log" \
        scheduler/logs/scheduler.log \
        scheduler/logs/GC.log \
        log-parser/get-workflow-logs/logs/logParser.log \
        host-agents/execution-agent/logs/executionLogs.log \
        host-agents/execution-agent/logs/adaptiveConcurrency.log \
        host-agents/execution-agent/output2.log
fi

execution_args=(vmModule.py vmSubscriber1 vm0)
if [[ "$disable_idle_cleanup" == true ]]; then
    execution_args+=(--no-idle-cleanup)
fi

# Save the PID and start time so stop.sh can recognize these processes.
save_pid() { printf '%s %s\n' "$!" "$(awk '{print $22}' "/proc/$!/stat")" >> "$pidfile"; }

if [[ "$fixed_route" == true ]]; then
    cd host-agents/execution-agent
    nohup ../../venv/bin/python "${execution_args[@]}" >> "$log" 2>&1 < /dev/null &
    agent_pid=$!
    save_pid
    sleep 2
    if ! kill -0 "$agent_pid" 2>/dev/null; then
        rm -f -- "$pidfile"
        echo "Execution agent exited during startup. See $log." >&2
        exit 1
    fi
    echo "Execution agent launched in fixed-route mode. Log: $log"
    exit 0
fi

source venv/bin/activate
workflow=ImageProcessingWorkflow
if [[ -n "$mode" ]]; then
    sed -i "s/^mode[[:space:]]*=.*/mode = $mode/" scheduler/rankerConfig.ini
fi

: > "$pidfile"
rm -f scheduler/juliaStdin scheduler/juliaStdout
mkfifo scheduler/juliaStdin scheduler/juliaStdout
nohup julia scheduler/rpsMultiHostSolver.jl >> "$log" 2>&1 < /dev/null &
save_pid
python3 log-parser/get-workflow-logs/getWorkflowLogs.py "$workflow" 1 >> "$log" 2>&1
cd host-agents/monitoring-agent
nohup ./monitoringAgent >> "$log" 2>&1 < /dev/null &
save_pid
sleep 10
cd ../execution-agent
nohup python3 "${execution_args[@]}" >> "$log" 2>&1 < /dev/null &
save_pid
cd ../..
nohup python3 log-parser/get-workflow-logs/getWorkflowLogs.py "$workflow" 0 >> "$log" 2>&1 < /dev/null &
save_pid
nohup python3 scheduler/garbageCollector.py >> "$log" 2>&1 < /dev/null &
save_pid
echo "Agents launched. Log: $log"
