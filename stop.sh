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

cd -P -- "$(dirname -- "${BASH_SOURCE[0]}")"
declare -A targets=() launchers=()
pattern='(initialDeploy\.sh|monitoringAgent|vmModule\.py|rpsCIScheduler\.py|rpsMultiHostSolver\.jl|getWorkflowLogs\.py|garbageCollector\.py|cleanup-queue\.py|resetLastDecisions\.py)'

process_start() {
    awk '{ sub(/^.*\) /, ""); if ($1 != "Z") print $20 }' "/proc/$1/stat" 2>/dev/null || true
}

collect_process_tree() {
    local pid=$1 born child
    born=$(process_start "$pid")
    [[ -n "$born" && ! -v targets[$pid] ]] || return 0
    targets[$pid]=$born
    while read -r child; do
        collect_process_tree "$child"
    done < <(pgrep -u "$UID" -P "$pid")
}

while read -r pid; do
    cwd=$(readlink "/proc/$pid/cwd") || continue
    [[ "$cwd" == "$PWD" || "$cwd" == "$PWD/"* ]] || continue
    if ! mapfile -d '' -t args 2>/dev/null < "/proc/$pid/cmdline"; then
        continue
    fi
    program=${args[0]:-}
    script=${args[1]:-}
    case "${program##*/}:${script##*/}" in
        initialDeploy.sh:*|bash:initialDeploy.sh|sh:initialDeploy.sh)
            launchers[$pid]=1 ;;
        monitoringAgent:*|julia:rpsMultiHostSolver.jl|python*:vmModule.py|\
        python*:rpsCIScheduler.py|python*:getWorkflowLogs.py|python*:garbageCollector.py|\
        python*:cleanup-queue.py|python*:resetLastDecisions.py) ;;
        *) continue ;;
    esac
    collect_process_tree "$pid"
done < <(pgrep -u "$UID" -f "$pattern")

signal_process() {
    local signal=$1 pid=$2
    if [[ $(process_start "$pid") == "${targets[$pid]:-}" && -v targets[$pid] ]]; then
        kill "-$signal" "$pid" 2>/dev/null || true
    fi
}

if (( ${#targets[@]} )); then
    # Bypass initialDeploy.sh's shutdown trap, which can block on Julia's FIFO.
    for pid in "${!launchers[@]}"; do signal_process KILL "$pid"; done
    for pid in "${!targets[@]}"; do
        [[ -v launchers[$pid] ]] || signal_process TERM "$pid"
    done
    echo 'Stop signals sent to UnFaaSener processes.'
else
    echo 'No UnFaaSener processes running in this checkout.'
fi

wait_for_targets() {
    local attempt pid
    for attempt in {1..5}; do
        for pid in "${!targets[@]}"; do
            if [[ $(process_start "$pid") != "${targets[$pid]}" ]]; then
                unset 'targets[$pid]'
            fi
        done
        (( ${#targets[@]} == 0 )) && return 0
        sleep 1
    done
    return 1
}

if [[ "$wait_for_exit" == true ]]; then
    if ! wait_for_targets; then
        for pid in "${!targets[@]}"; do signal_process KILL "$pid"; done
        if ! wait_for_targets; then
            echo 'Some UnFaaSener processes are still running.' >&2
            exit 1
        fi
    fi
    echo 'UnFaaSener processes have stopped.'
fi

rm -f -- "$HOME/.unfaasener.pids" scheduler/juliaStdin scheduler/juliaStdout
