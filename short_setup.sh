#!/usr/bin/env bash
set -euo pipefail

if [[ ${1:-} == --help ]]; then
    echo "Usage: $0"
    exit 0
elif [[ $# -ne 0 ]]; then
    echo "Usage: $0" >&2
    exit 1
fi

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"

exec bash "$script_dir/full_setup.sh" \
    --host-key "$script_dir/keys/serverless-research-espol-host-key.json" \
    --monitor-key "$script_dir/keys/serverless-research-espol-monitor-key.json" \
    --scheduler-key "$script_dir/keys/serverless-research-espol-scheduler-key.json"
