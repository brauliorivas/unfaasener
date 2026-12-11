#!/usr/bin/env bash
set -euo pipefail

if [[ $# -eq 0 || $1 == --help ]]; then
    echo "Usage: $0 user@host [--mode latency|cost] [--initialize] [--no-idle-cleanup]"
    echo "       $0 user@host --fixed-route [--no-idle-cleanup]"
    exit 0
fi
host=$1; shift
mode=; initialize=false; fixed_route=false; disable_idle_cleanup=false
while [[ $# -gt 0 ]]; do
    case "$1" in
        --initialize) initialize=true; shift ;;
        --mode) mode=${2:?Missing mode}; shift 2 ;;
        --fixed-route) fixed_route=true; shift ;;
        --no-idle-cleanup) disable_idle_cleanup=true; shift ;;
        *) echo "Unknown option: $1" >&2; exit 1 ;;
    esac
done
[[ "$host" != -* ]] || exit 1
case "$mode" in ''|latency|cost) ;; *) echo 'Invalid mode.' >&2; exit 1 ;; esac
if [[ "$fixed_route" == true && ( -n "$mode" || "$initialize" == true ) ]]; then
    echo '--fixed-route starts only the execution agent. Omit --mode and --initialize.' >&2
    exit 1
fi

ssh "$host" "bash -se -- '$mode' '$initialize' '$fixed_route' '$disable_idle_cleanup'" <<'REMOTE'
set -o pipefail
export PATH="$HOME/.juliaup/bin:$HOME/google-cloud-sdk/bin:$PATH"
export TZ=UTC PYTHONUNBUFFERED=1
cd "$HOME/unfaasener"
pidfile="$HOME/.unfaasener.pids"
[[ ! -f "$pidfile" ]] || { echo 'Run stop.sh before starting again.' >&2; exit 1; }
log="$PWD/scheduler/logs/initialDeploy.log"
execution_args=(vmModule.py vmSubscriber1 vm0)
if [[ "$4" == true ]]; then
    execution_args+=(--no-idle-cleanup)
fi

# Save the PID and start time so stop.sh can recognize these processes.
save_pid() { printf '%s %s\n' "$!" "$(awk '{print $22}' "/proc/$!/stat")" >> "$pidfile"; }

if [[ "$3" == true ]]; then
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
mode=${1:-$(sed -n 's/^mode[[:space:]]*=[[:space:]]*//p' scheduler/rankerConfig.ini)}
case "$mode" in latency|cost) ;; *) echo 'Invalid configured mode.' >&2; exit 1 ;; esac

if [[ "$2" == true ]]; then
    docker ps --format '{{.ID}} {{.Image}}' |
        awk '$2 ~ /^name:ImageProcessing_/ {print $1}' | xargs -r docker stop
    python3 scheduler/resetLastDecisions.py "$workflow" 1 "$mode"
    python3 host-agents/execution-agent/cleanup-queue.py vmSubscriber1 vm0
else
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
REMOTE
