#!/usr/bin/env bash
set -euo pipefail

usage="Usage: $0 [--wait]"
if [[ ${1:-} == --help ]]; then echo "$usage"; exit 0; fi
wait_for_exit=false
if [[ $# -eq 1 && $1 == --wait ]]; then
    wait_for_exit=true
elif [[ $# -ne 0 ]]; then
    echo "$usage" >&2
    exit 1
fi

cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
pidfile="$HOME/.unfaasener.pids"
if [[ -f "$pidfile" ]]; then
    while read -r pid born; do
        if [[ -r /proc/$pid/stat && $(awk '{print $22}' "/proc/$pid/stat") == "$born" ]]; then
            kill "$pid" 2>/dev/null || true
        fi
    done < "$pidfile"
    rm -f "$pidfile" scheduler/juliaStdin scheduler/juliaStdout
    echo 'Stop signals sent to the saved agents.'
else
    echo 'No saved agent processes.'
fi

if [[ "$wait_for_exit" == true ]]; then
    # Include scheduler processes spawned by the monitoring agent.
    process_pattern='(^|/|[[:space:]])(monitoringAgent|vmModule\.py|rpsCIScheduler\.py|rpsMultiHostSolver\.jl|getWorkflowLogs\.py|garbageCollector\.py)([[:space:]]|$)'
    for attempt in {1..30}; do
        if pgrep -u "$(id -u)" -f "$process_pattern" >/dev/null; then
            sleep 1
        else
            status=$?
            if [[ "$status" == 1 ]]; then
                echo 'UnFaaSener processes have stopped.'
                exit 0
            fi
            exit "$status"
        fi
    done
    echo 'Old UnFaaSener processes are still running. Stop them before trying again.' >&2
    exit 1
fi
