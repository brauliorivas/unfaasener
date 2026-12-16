#!/usr/bin/env bash

case "$1" in
    keys)
        scp keys/* "$VM_TARGET:unfaasener/keys/"
        ;;
    pull)
        scp "$VM_TARGET:unfaasener/host-agents/execution-agent/data/startupMeasurements.csv" \
            "$VM_TARGET:unfaasener/host-agents/execution-agent/logs/executionLogs.log" \
            "$VM_TARGET:unfaasener/vm-cpu.csv" "$2/"
        ;;
esac
